#ifndef POCKET_SIGNED_PROBE_H
#define POCKET_SIGNED_PROBE_H

#include <stdint.h>

enum { POCKET_LINKED_AOT = 1, POCKET_SIGNED_CASES = 3 };

typedef struct {
    uint64_t result;
    uint32_t calls;
    uint64_t a, d, e;
    double b, f;
    int pointers_verified;
    int bridge_status;
} PocketSignedCase;

typedef struct {
    PocketSignedCase cases[POCKET_SIGNED_CASES];
    int identity_verified;
    const char *status;
} PocketSignedResult;

extern const char pocket_signed_aot_identity[];
PocketSignedResult pocket_run_signed_probe(unsigned mode, const char *expected_identity);

#endif
