#ifndef POCKET_GAP_PROBE_H
#define POCKET_GAP_PROBE_H

#include <stdint.h>

#define POCKET_GAP_CALLER_RIP UINT64_C(0x1234)

typedef struct {
    double fp_b, fp_d, fp_return;
    uint64_t fp_a, fp_pointer_value;
    unsigned fp_calls, callback_bridge_calls, callback_invocations;
    uint64_t callback_seed[2], callback_pointer_value[2];
    int64_t callback_return[2];
    uint64_t guest_rip;
    unsigned guest_rsp, guest_frame_bytes, unwind_calls, native_step_bytes;
    int native_entry_seen, native_caller_seen;
    unsigned errors;
} PocketGapResult;

typedef struct {
    uint64_t value;
    uint64_t guest_hits;
    PocketGapResult *report;
    int native;
} GapInput;

extern const char pocket_gap_fp_identity[], pocket_gap_callback_identity[], pocket_gap_unwind_identity[];

double pocket_gap_fp_entry(uint64_t, double, GapInput *, double);
int64_t pocket_gap_callback_entry(uint64_t, GapInput *);
int64_t pocket_gap_guest_entry(uint64_t, GapInput *);
unsigned pocket_gap_unwind_entry(PocketGapResult *, uint64_t);

double pocket_gap_fp_bridge(uint64_t, double, GapInput *, double);
int64_t pocket_gap_callback_bridge(uint64_t, GapInput *);
unsigned pocket_gap_unwind_bridge(PocketGapResult *, const uint64_t *, unsigned, unsigned, unsigned, uintptr_t);
PocketGapResult pocket_run_gaps(int native);

#endif
