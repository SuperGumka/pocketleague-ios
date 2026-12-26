#ifndef POCKET_ABI_FIXTURE_H
#define POCKET_ABI_FIXTURE_H

#include <stdint.h>

#if defined(__x86_64__) && !defined(_WIN32)
#define ABI_WINDOWS __attribute__((ms_abi))
#else
#define ABI_WINDOWS
#endif

#define ABI_ROOT_SP 57
#define ABI_RBX_SENTINEL UINT64_C(0x567812349abcdef0)

typedef struct {
    uint64_t stack[ABI_ROOT_SP + 8];
    uint64_t rax, rbx, rcx, r9;
    const uint64_t *r8;
    double xmm0, xmm1;
} AbiState;

typedef union {
    uint64_t bits;
    double fp;
} AbiDouble;

static inline uint64_t abi_double_bits(double value) {
    return ((AbiDouble){.fp = value}).bits;
}

static inline uint64_t abi_truncate(double value) {
    if (value >= -0x1p63 && value < 0x1p63) return (uint64_t)(int64_t)value;
    return UINT64_C(1) << 63;
}

ABI_WINDOWS double pocket_abi_callback(uint64_t a, double b, const uint64_t *p, uint64_t d,
                                       uint64_t e, double f, const uint64_t *q);
ABI_WINDOWS uint64_t pocket_abi_entry(uint64_t a, double b, const uint64_t *p, uint64_t d,
                                      uint64_t e, double f, const uint64_t *q);
uint64_t pocket_abi_lifted(uint64_t a, double b, const uint64_t *p, uint64_t d,
                           uint64_t e, double f, const uint64_t *q);

static inline void abi_service(AbiState *state, unsigned sp) {
    state->stack[sp + 1] = state->rcx;
    state->stack[sp + 4] = state->r9;
    state->xmm0 = pocket_abi_callback(state->rcx, state->xmm1, state->r8, state->r9,
        state->stack[sp + 5], ((AbiDouble){.bits = state->stack[sp + 6]}).fp,
        (const uint64_t *)(uintptr_t)state->stack[sp + 7]);
}

#endif
