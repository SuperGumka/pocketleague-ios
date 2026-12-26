#ifndef POCKET_INDIRECT_PROBE_H
#define POCKET_INDIRECT_PROBE_H

#include "signed_probe.h"

typedef enum { POCKET_INDIRECT_RIP, POCKET_INDIRECT_BASE, POCKET_INDIRECT_COUNT } PocketIndirectForm;

typedef struct {
    const char *identity, *status;
    uint32_t target_rva;
    int identity_verified, entry_invoked;
    PocketSignedCase observed;
} PocketIndirectResult;

uint32_t pocket_indirect_target(PocketIndirectForm form);
PocketIndirectResult pocket_run_indirect(PocketIndirectForm form, uint32_t target,
                                        const char *expected_identity);

#endif
