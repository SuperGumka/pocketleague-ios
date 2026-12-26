#ifndef POCKET_LARGE_FIXTURE_H
#define POCKET_LARGE_FIXTURE_H

#include "abi_fixture.h"

typedef uint64_t (ABI_WINDOWS *PocketLargeWorker)(uint64_t, double, const uint64_t *,
    uint64_t, uint64_t, double, const uint64_t *);

typedef struct {
    uint64_t preferred, rebased, linked_rva;
    PocketLargeWorker worker;
} PocketLargeRow;

typedef struct {
    const char *status;
    uint64_t checksum;
    unsigned calls;
} PocketLargeResult;

extern const PocketLargeRow pocket_large_rows[];
extern const uint64_t pocket_large_base;
extern const unsigned pocket_large_count;
extern const char pocket_large_identity[];
PocketLargeResult pocket_run_large(const char *identity);

#endif
