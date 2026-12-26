#include "large_fixture.h"

ABI_WINDOWS double pocket_large_callback(uint64_t a, double b, const uint64_t *p, uint64_t d,
                                        uint64_t e, double f, const uint64_t *q) {
    if (a == 0) return -73.0;
    return (double)(a + 3 * *p + 5 * d + 7 * e + 11 * *q) + 2 * b + 4 * f;
}

static int identity_matches(const char *identity) {
    if (!identity) return 0;
    for (unsigned i = 0; i <= 64; ++i) {
        if (identity[i] != pocket_large_identity[i]) return 0;
        if (!identity[i]) return 1;
    }
    return 0;
}

static PocketLargeWorker resolve(const PocketLargeRow *row, uint64_t address, uint64_t base) {
    if (address < base || address - base != row->linked_rva) return 0;
    return row->worker;
}

PocketLargeResult pocket_run_large(const char *identity) {
    PocketLargeResult result = {"identity-mismatch", 0, 0};
    if (!identity_matches(identity)) return result;
    const uint64_t p = 13, q = 17;
    result.status = "relocation-mismatch";
    for (unsigned index = 0; index < pocket_large_count; ++index) {
        const PocketLargeRow *row = &pocket_large_rows[index];
        PocketLargeWorker worker = resolve(row, row->rebased, pocket_large_base + UINT64_C(0x200000));
        if (!worker || worker != resolve(row, row->preferred, pocket_large_base)
                || resolve(row, row->rebased + 1, pocket_large_base + UINT64_C(0x200000))) return result;
        uint64_t success = worker(2, 1.75, &p, 3, 5, 8.0, &q);
        uint64_t failure = worker(0, 1.75, &p, 3, 5, 8.0, &q);
        result.calls += 2;
        if (success != 316 + index || failure != (uint64_t)-72 + index) {
            result.status = "worker-result-mismatch";
            return result;
        }
        result.checksum += success;
    }
    result.status = "passed";
    return result;
}

unsigned pocket_large_selftest(void) {
    PocketLargeResult invalid = pocket_run_large("wrong fixture");
    if (invalid.calls || invalid.status[0] != 'i') return 1;
    PocketLargeResult result = pocket_run_large(pocket_large_identity);
    uint64_t n = pocket_large_count;
    if (result.calls != 2 * n || result.checksum != 316 * n + n * (n - 1) / 2) return 2;
    return 0;
}

#ifdef POCKET_LARGE_HOST
int main(void) {
    return (int)pocket_large_selftest();
}
#endif
