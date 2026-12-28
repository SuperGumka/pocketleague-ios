#pragma once

#import <Foundation/Foundation.h>
#include <string.h>

static inline NSMutableData *PocketPCM16MonoWave(uint32_t size, uint32_t rate) {
    const uint32_t header[] = {
        0x46464952, size + 36, 0x45564157, 0x20746d66, 16, 0x00010001,
        rate, rate * 2, 0x00100002, 0x61746164, size
    };
    NSMutableData *wave = [NSMutableData dataWithLength:sizeof(header) + size];
    memcpy(wave.mutableBytes, header, sizeof(header));
    return wave;
}
