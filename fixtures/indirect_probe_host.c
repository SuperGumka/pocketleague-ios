#include "indirect_probe.h"

#include <string.h>

extern const char pocket_indirect_rip_identity[], pocket_indirect_base_identity[];

int main(void) {
    PocketIndirectResult rip = pocket_run_indirect(POCKET_INDIRECT_RIP,
        pocket_indirect_target(POCKET_INDIRECT_RIP), pocket_indirect_rip_identity);
    if (strcmp(rip.status, "passed") || rip.observed.result != 324 || !rip.entry_invoked) return 1;
    PocketIndirectResult base = pocket_run_indirect(POCKET_INDIRECT_BASE,
        pocket_indirect_target(POCKET_INDIRECT_BASE), pocket_indirect_base_identity);
    if (strcmp(base.status, "passed") || base.observed.result != (uint64_t)-64
        || base.observed.bridge_status != -73 || !base.entry_invoked) return 2;
    PocketIndirectResult rejected = pocket_run_indirect(POCKET_INDIRECT_RIP, UINT32_MAX,
        pocket_indirect_rip_identity);
    if (strcmp(rejected.status, "invalid-target") || rejected.entry_invoked || rejected.observed.calls) return 3;
    rejected = pocket_run_indirect(POCKET_INDIRECT_BASE, pocket_indirect_target(POCKET_INDIRECT_BASE),
        pocket_indirect_rip_identity);
    if (strcmp(rejected.status, "identity-mismatch") || rejected.entry_invoked || rejected.observed.calls) return 4;
    return 0;
}
