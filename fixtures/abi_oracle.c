#include "abi_fixture.h"

ABI_WINDOWS double pocket_abi_callback(uint64_t a, double b, const uint64_t *p, uint64_t d,
                                       uint64_t e, double f, const uint64_t *q) {
    if (a == 0) return -73.0;
    return (double)(a + 3 * *p + 5 * d + 7 * e + 11 * *q) + 2 * b + 4 * f;
}

unsigned pocket_abi_selftest(void) {
    const uint64_t p = 13, q = 17;
    const uint64_t expected = 315;
    if (pocket_abi_lifted(2, 1.75, &p, 3, 5, 8.0, &q) != expected) return 1;
    if (pocket_abi_lifted(0, 1.75, &p, 3, 5, 8.0, &q) != (uint64_t)-73) return 2;
#ifdef POCKET_NATIVE_REFERENCE
    if (pocket_abi_entry(2, 1.75, &p, 3, 5, 8.0, &q) != expected) return 3;
    if (pocket_abi_entry(0, 1.75, &p, 3, 5, 8.0, &q) != (uint64_t)-73) return 4;
#endif
    return 0;
}

#ifdef POCKET_NATIVE_REFERENCE
int main(void) {
    return (int)pocket_abi_selftest();
}
#endif
