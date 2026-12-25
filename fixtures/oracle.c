#include <stdint.h>

extern __attribute__((ms_abi)) uint32_t pocket_guest(uint32_t, uint32_t, uint8_t *);

uint32_t pocket_oracle(uint32_t seed, uint32_t bias, uint8_t *buffer) {
    return pocket_guest(seed, bias, buffer);
}
