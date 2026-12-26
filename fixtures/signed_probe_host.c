#include "signed_probe.h"

#include <string.h>

int main(void) {
    PocketSignedResult result = pocket_run_signed_probe(POCKET_LINKED_AOT, pocket_signed_aot_identity);
    if (!result.identity_verified || strcmp(result.status, "passed")
        || result.cases[1].bridge_status != -73 || result.cases[2].bridge_status != -74) return 1;
    result = pocket_run_signed_probe(POCKET_LINKED_AOT, "wrong fixture");
    if (strcmp(result.status, "identity-mismatch") || result.cases[0].calls) return 2;
    result = pocket_run_signed_probe(0, pocket_signed_aot_identity);
    if (strcmp(result.status, "external-code-unsupported") || result.cases[0].calls) return 3;
    return 0;
}
