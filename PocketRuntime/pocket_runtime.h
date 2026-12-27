#ifndef POCKET_RUNTIME_H
#define POCKET_RUNTIME_H

#include <stdint.h>

#define POCKET_BUFFER_SIZE 36

/* Test-only AOT-to-host ABI: x86-64 guest ECX, EDX, R8D, and R9 buffer. */
typedef uint32_t (*PocketDXMTBridge)(void *context, uint32_t operation,
    uint32_t vertex_count, uint32_t marker, uint8_t *vertex_data);
uint32_t pocket_execute_dxmt(void *context, uint8_t vertex_data[24]);
uint32_t pocket_dxmt_bridge(void *context, uint32_t operation,
    uint32_t vertex_count, uint32_t marker, uint8_t *vertex_data);
uint32_t pocket_execute_dxgi(void *context, uint8_t vertex_data[24]);
uint32_t pocket_dxgi_bridge(void *context, uint32_t operation,
    uint32_t vertex_count, uint32_t marker, uint8_t *vertex_data);
uint32_t pocket_peripheral_bridge(void *context, uint32_t operation,
    uint32_t argument, uint32_t marker, uint8_t *packet);

#if defined(_WIN32) && defined(POCKET_SHARED)
#define POCKET_API __declspec(dllexport)
#else
#define POCKET_API
#endif

#if defined(__aarch64__) && __BYTE_ORDER__ == __ORDER_LITTLE_ENDIAN__
#include <arm_neon.h>
typedef uint32x4_t PocketVector;
#else
typedef struct { uint32_t lane[4]; } PocketVector;
#endif

typedef struct {
    uint32_t eax, ecx, edx, r8d;
    unsigned zf;
    uint8_t *buffer;
    void *host_context;
    PocketVector xmm0, xmm1;
} PocketGuest;

static inline uint32_t pocket_load32(const uint8_t *p) {
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static inline void pocket_store32(uint8_t *p, uint32_t value) {
    for (unsigned i = 0; i < 4; ++i) {
        p[i] = (uint8_t)(value >> (8 * i));
    }
}

#if defined(__aarch64__) && __BYTE_ORDER__ == __ORDER_LITTLE_ENDIAN__

static inline PocketVector pocket_vector_from_low(uint32_t value) {
    return vsetq_lane_u32(value, vdupq_n_u32(0), 0);
}

static inline uint32_t pocket_vector_low(PocketVector value) {
    return vgetq_lane_u32(value, 0);
}

static inline PocketVector pocket_vector_broadcast(PocketVector value) {
    return vdupq_laneq_u32(value, 0);
}

static inline PocketVector pocket_vector_load(const uint8_t *p) {
    return vreinterpretq_u32_u8(vld1q_u8(p));
}

static inline void pocket_vector_store(uint8_t *p, PocketVector value) {
    vst1q_u8(p, vreinterpretq_u8_u32(value));
}

static inline PocketVector pocket_vector_add(PocketVector a, PocketVector b) {
    return vaddq_u32(a, b);
}

#else

static inline PocketVector pocket_vector_from_low(uint32_t value) {
    return (PocketVector){{value, 0, 0, 0}};
}

static inline uint32_t pocket_vector_low(PocketVector value) {
    return value.lane[0];
}

static inline PocketVector pocket_vector_broadcast(PocketVector value) {
    const uint32_t low = value.lane[0];
    return (PocketVector){{low, low, low, low}};
}

static inline PocketVector pocket_vector_load(const uint8_t *p) {
    PocketVector value;
    for (unsigned i = 0; i < 4; ++i) {
        value.lane[i] = pocket_load32(p + 4 * i);
    }
    return value;
}

static inline void pocket_vector_store(uint8_t *p, PocketVector value) {
    for (unsigned i = 0; i < 4; ++i) {
        pocket_store32(p + 4 * i, value.lane[i]);
    }
}

static inline PocketVector pocket_vector_add(PocketVector a, PocketVector b) {
    for (unsigned i = 0; i < 4; ++i) {
        a.lane[i] += b.lane[i];
    }
    return a;
}

#endif

/* buffer points to 36 writable bytes and may be unaligned. */
POCKET_API uint32_t pocket_execute(uint32_t seed, uint32_t bias, uint8_t buffer[POCKET_BUFFER_SIZE]);

#endif
