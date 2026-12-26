#include "indirect_probe.h"
#include "abi_fixture.h"

#include <string.h>

ABI_WINDOWS uint64_t pocket_indirect_rip_entry(uint64_t, double, const uint64_t *, uint64_t,
                                              uint64_t, double, const uint64_t *);
ABI_WINDOWS uint64_t pocket_indirect_base_entry(uint64_t, double, const uint64_t *, uint64_t,
                                               uint64_t, double, const uint64_t *);
extern const char pocket_indirect_rip_identity[], pocket_indirect_base_identity[];
extern const uint32_t pocket_indirect_rip_target, pocket_indirect_base_target;

static uint64_t run_rip(uint64_t a, double b, const uint64_t *p, uint64_t d,
                        uint64_t e, double f, const uint64_t *q) {
    return pocket_indirect_rip_entry(a, b, p, d, e, f, q);
}

static uint64_t run_base(uint64_t a, double b, const uint64_t *p, uint64_t d,
                         uint64_t e, double f, const uint64_t *q) {
    return pocket_indirect_base_entry(a, b, p, d, e, f, q);
}

typedef struct {
    PocketSignedEntry run;
    const char *identity;
    const uint32_t *target;
    uint64_t seed, expected;
    int bridge_status;
} Fixture;

static const Fixture fixtures[] = {
    [POCKET_INDIRECT_RIP] = {run_rip, pocket_indirect_rip_identity, &pocket_indirect_rip_target,
                           2, 324, 0},
    [POCKET_INDIRECT_BASE] = {run_base, pocket_indirect_base_identity, &pocket_indirect_base_target,
                            0, (uint64_t)-64, -73},
};

uint32_t pocket_indirect_target(PocketIndirectForm form) {
    return (unsigned)form < POCKET_INDIRECT_COUNT ? *fixtures[form].target : UINT32_MAX;
}

PocketIndirectResult pocket_run_indirect(PocketIndirectForm form, uint32_t target,
                                        const char *expected_identity) {
    PocketIndirectResult result = {.identity = "", .status = "invalid-target", .target_rva = target};
    if ((unsigned)form >= POCKET_INDIRECT_COUNT) return result;
    const Fixture *fixture = &fixtures[form];
    result.identity = fixture->identity;
    // The guest RVA is an identifier. Only the compiled-in wrapper can be invoked.
    if (target != *fixture->target) return result;
    result.status = "identity-mismatch";
    if (!expected_identity || strcmp(expected_identity, fixture->identity)) return result;
    result.identity_verified = 1;
    result.entry_invoked = 1;
    result.observed = pocket_run_abi_case(fixture->run, fixture->seed, 5);
    PocketSignedCase observed = result.observed;
    result.status = "bridge-mismatch";
    if (observed.calls == 1 && observed.pointers_verified && observed.p_value == 13 &&
        observed.q_value == 17 && observed.a == fixture->seed && observed.b == 1.75 &&
        observed.d == 3 && observed.e == 5 && observed.f == 8.0 &&
        observed.bridge_status == fixture->bridge_status && observed.result == fixture->expected) {
        result.status = "passed";
    }
    return result;
}
