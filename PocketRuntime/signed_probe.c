#include "signed_probe.h"
#include "abi_fixture.h"

#include <string.h>

typedef struct {
    PocketSignedCase *observation;
    const uint64_t *p, *q;
} ProbeCall;

static _Thread_local ProbeCall *active;

ABI_WINDOWS double pocket_abi_callback(uint64_t a, double b, const uint64_t *p, uint64_t d,
                                       uint64_t e, double f, const uint64_t *q) {
    if (!active) return -74.0;
    PocketSignedCase *observed = active->observation;
    ++observed->calls;
    observed->a = a;
    observed->b = b;
    observed->d = d;
    observed->e = e;
    observed->f = f;
    observed->pointers_verified = p == active->p && q == active->q;
    if (observed->pointers_verified) {
        observed->p_value = *p;
        observed->q_value = *q;
    }
    if (!observed->pointers_verified || (a != 2 && a != 0) || b != 1.75 ||
        d != 3 || e != 5 || f != 8.0) {
        observed->bridge_status = -74;
        return -74.0;
    }
    if (a == 0) {
        observed->bridge_status = -73;
        return -73.0;
    }
    return (double)(a + 3 * *p + 5 * d + 7 * e + 11 * *q) + 2 * b + 4 * f;
}

PocketSignedCase pocket_run_abi_case(PocketSignedEntry entry, uint64_t seed, uint64_t fifth) {
    PocketSignedCase result = {0};
    const uint64_t p = 13, q = 17;
    ProbeCall call = {.observation = &result, .p = &p, .q = &q};
    active = &call;
    result.result = entry(seed, 1.75, &p, 3, fifth, 8.0, &q);
    active = NULL;
    return result;
}

PocketSignedResult pocket_run_signed_probe(unsigned mode, const char *expected_identity) {
    PocketSignedResult result = {0};
    if (mode != POCKET_LINKED_AOT) {
        result.status = "external-code-unsupported";
        return result;
    }
    if (!expected_identity || strcmp(expected_identity, pocket_signed_aot_identity) != 0) {
        result.status = "identity-mismatch";
        return result;
    }
    result.identity_verified = 1;
    const uint64_t a[] = {2, 0, 0}, e[] = {5, 5, 6};
    const int status[] = {0, -73, -74};
    const uint64_t returned[] = {315, (uint64_t)-73, (uint64_t)-74};
    result.status = "passed";
    for (unsigned i = 0; i < POCKET_SIGNED_CASES; ++i) {
        PocketSignedCase *observed = &result.cases[i];
        *observed = pocket_run_abi_case(pocket_abi_lifted, a[i], e[i]);
        if (observed->calls != 1 || !observed->pointers_verified ||
            observed->a != a[i] || observed->b != 1.75 || observed->d != 3 ||
            observed->e != e[i] || observed->f != 8.0 ||
            observed->bridge_status != status[i] || observed->result != returned[i]) {
            result.status = "bridge-mismatch";
        }
    }
    return result;
}
