#include "pocket_probe.h"

unsigned pocket_selftest(void) {
    const uint32_t inputs[] = {0, 1, 0x7fffffffu, 0x80000000u, 0xffffffffu};
    const uint32_t lanes[] = {0, 1, 0x80000000u, 0xffffffffu};
    unsigned number = 0;
    for (unsigned i = 0; i < 5; ++i) {
        for (unsigned j = 0; j < 5; ++j) {
            for (unsigned k = 0; k < 5; ++k) {
                uint8_t bytes[POCKET_BUFFER_SIZE + 2] = {0};
                uint8_t *buffer = bytes + 1;
                bytes[0] = 0xa5;
                bytes[sizeof(bytes) - 1] = 0x5a;
                pocket_store32(buffer, inputs[k]);
                for (unsigned lane = 0; lane < 4; ++lane) {
                    pocket_store32(buffer + 4 + 4 * lane, lanes[lane]);
                }
                ++number;
                uint32_t mixed = ((inputs[i] + inputs[k]) ^ inputs[j]) + inputs[i];
                if (pocket_execute(inputs[i], inputs[j], buffer) != mixed
                    || bytes[0] != 0xa5 || bytes[sizeof(bytes) - 1] != 0x5a
                    || pocket_load32(buffer) != inputs[k]) {
                    return number;
                }
                for (unsigned lane = 0; lane < 4; ++lane) {
                    if (pocket_load32(buffer + 4 + 4 * lane) != lanes[lane]
                        || pocket_load32(buffer + 20 + 4 * lane) != lanes[lane] + mixed) {
                        return number;
                    }
                }
            }
        }
    }
    return 0;
}

uint32_t pocket_benchmark(uint32_t iterations) {
    uint8_t buffer[POCKET_BUFFER_SIZE] = {3, 0, 0, 0, 1, 0, 0, 0};
    uint32_t value = 0;
    for (uint32_t i = 0; i < iterations; ++i) {
        value = pocket_execute(i & 255u, value + i, buffer);
        value ^= pocket_load32(buffer + 24);
    }
    return value;
}
