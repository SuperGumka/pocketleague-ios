#include "gap_probe.h"
#include <stddef.h>

_Static_assert(offsetof(GapInput, guest_hits) == 8, "fixture ABI counter offset");

#if POCKET_GAP_APPLE_WALK
#include <libunwind.h>
#endif
#if POCKET_GAP_NATIVE
#include <windows.h>
double gap_fp_original(uint64_t, double, GapInput *, double);
int64_t gap_callback_original(uint64_t, GapInput *);
int64_t gap_guest_original(uint64_t, GapInput *);
unsigned gap_unwind_original(PocketGapResult *, uint64_t);
#endif

#define NOINLINE __attribute__((noinline))

double pocket_gap_fp_bridge(uint64_t a, double b, GapInput *p, double d) {
    PocketGapResult *r = p->report;
    ++r->fp_calls;
    r->fp_a = a;
    r->fp_pointer_value = p->value;
    r->fp_b = b;
    r->fp_d = d;
    return (b + 2.0 * d) * 0x1p52 + (3 * a + p->value) * 0.125;
}

int64_t pocket_gap_callback_bridge(uint64_t seed, GapInput *p) {
    PocketGapResult *r = p->report;
    unsigned index = r->callback_bridge_calls++;
    if (index >= 2) return -82;
    r->callback_seed[index] = seed;
    r->callback_pointer_value[index] = p->value;
#if POCKET_GAP_NATIVE
    if (p->native) return gap_guest_original(seed, p);
#endif
    return pocket_gap_guest_entry(seed, p);
}

static NOINLINE unsigned unwind_driver(PocketGapResult *result) {
    unsigned code = pocket_gap_unwind_entry(result, POCKET_GAP_CALLER_RIP);
    return code || result->guest_rip != POCKET_GAP_CALLER_RIP;
}

#if POCKET_GAP_APPLE_WALK
static void walk_native_frame(PocketGapResult *result, uintptr_t entry_ip, uintptr_t caller_ip) {
    unw_context_t context;
    unw_cursor_t cursor;
    if (unw_getcontext(&context) || unw_init_local(&cursor, &context)) return;
    for (unsigned i = 0; i < 8 && unw_step(&cursor) > 0; ++i) {
        unw_word_t ip;
        if (unw_get_reg(&cursor, UNW_REG_IP, &ip) || ip != entry_ip) continue;
        result->native_entry_seen = 1;
        unw_word_t before, after;
        if (unw_get_reg(&cursor, UNW_REG_SP, &before) || unw_step(&cursor) <= 0
                || unw_get_reg(&cursor, UNW_REG_SP, &after)
                || unw_get_reg(&cursor, UNW_REG_IP, &ip)) return;
        result->native_caller_seen = ip == caller_ip;
        if (after > before && after - before <= UINT32_MAX) {
            result->native_step_bytes = (unsigned)(after - before);
        }
        return;
    }
}
#endif

NOINLINE unsigned pocket_gap_unwind_bridge(PocketGapResult *result, const uint64_t *stack,
                                          unsigned size, unsigned rsp, unsigned allocation, uintptr_t caller_ip) {
    ++result->unwind_calls;
    if (allocation != 40 || rsp % 16 || rsp > size || size - rsp < allocation + 8) return 1;
    result->guest_frame_bytes = allocation;
    result->guest_rip = stack[(rsp + allocation) / 8];
    result->guest_rsp = rsp + allocation + 8;
#if POCKET_GAP_APPLE_WALK
    uintptr_t entry_ip = (uintptr_t)__builtin_extract_return_addr(__builtin_return_address(0));
    walk_native_frame(result, entry_ip, caller_ip);
    if (!result->native_entry_seen || !result->native_caller_seen || !result->native_step_bytes) return 2;
#else
    (void)caller_ip;
#endif
    return 0;
}

#if POCKET_GAP_NATIVE
NOINLINE unsigned pocket_gap_windows_reference(PocketGapResult *result, uint64_t marker) {
    CONTEXT context = {0};
    ++result->unwind_calls;
    RtlCaptureContext(&context);
    for (unsigned i = 0; i < 8; ++i) {
        DWORD64 base = 0;
        PRUNTIME_FUNCTION function = RtlLookupFunctionEntry(context.Rip, &base, NULL);
        if (!function) return 1;
        DWORD64 rsp = context.Rsp;
        int fixture = base + function->BeginAddress == (DWORD64)(uintptr_t)gap_unwind_original;
        DWORD64 return_ip = fixture ? *(const DWORD64 *)(uintptr_t)(rsp + 40) : 0;
        PVOID handler_data = NULL;
        DWORD64 frame = 0;
        RtlVirtualUnwind(UNW_FLAG_NHANDLER, base, context.Rip, function,
            &context, &handler_data, &frame, NULL);
        if (fixture) {
            return (marker != POCKET_GAP_CALLER_RIP || !return_ip ||
                    context.Rsp != rsp + 48 || context.Rip != return_ip);
        }
    }
    return 2;
}
#endif

PocketGapResult pocket_run_gaps(int native) {
    PocketGapResult r = {0};
    GapInput input = {.value = 13, .report = &r, .native = native};
    double (*fp)(uint64_t, double, GapInput *, double) = pocket_gap_fp_entry;
    int64_t (*callback)(uint64_t, GapInput *) = pocket_gap_callback_entry;
#if POCKET_GAP_NATIVE
    if (native) {
        fp = gap_fp_original;
        callback = gap_callback_original;
    }
#endif
    r.fp_return = fp(7, 0x1.0000000000001p0, &input, -0.5);
    input.value = 17;
    r.callback_return[0] = callback(9, &input);
    r.callback_return[1] = callback(0, &input);
    r.callback_invocations = (unsigned)input.guest_hits;
    unsigned unwind_error;
#if POCKET_GAP_NATIVE
    if (native) unwind_error = gap_unwind_original(&r, POCKET_GAP_CALLER_RIP);
    else
#endif
    unwind_error = unwind_driver(&r);
    if (r.fp_calls != 1 || r.fp_b != 0x1.0000000000001p0 || r.fp_d != -0.5 ||
        r.fp_a != 7 || r.fp_pointer_value != 13 || r.fp_return != 5.25) r.errors |= 1;
    if (r.callback_bridge_calls != 2 || r.callback_invocations != 2 ||
        r.callback_seed[0] != 9 || r.callback_seed[1] != 0 ||
        r.callback_pointer_value[0] != 17 || r.callback_pointer_value[1] != 17 ||
        r.callback_return[0] != 26 || r.callback_return[1] != -81) r.errors |= 2;
    if (unwind_error || r.unwind_calls != 1 ||
        (!native && (r.guest_frame_bytes != 40 || r.guest_rsp != 64))) r.errors |= 4;
    return r;
}

unsigned pocket_gap_selftest(void) {
    unsigned errors = pocket_run_gaps(0).errors;
#if POCKET_GAP_NATIVE
    errors |= pocket_run_gaps(1).errors << 3;
#endif
    return errors;
}

#if POCKET_GAP_NATIVE
int main(void) {
    return (int)pocket_gap_selftest();
}
#endif
