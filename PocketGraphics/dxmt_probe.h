#ifndef POCKET_DXMT_PROBE_H
#define POCKET_DXMT_PROBE_H

#include <stddef.h>
#include <stdint.h>

typedef struct PocketDXMTResult {
    const char *stage;
    int32_t hresult;
    uint32_t feature_level;
    int backend_verified;
    int shaders_created;
    int readback_mapped;
    int passed;
    uint64_t metal_bytes;
    uint8_t corner[4];
    uint8_t center[4];
    char metal_device[256];
} PocketDXMTResult;

#ifdef __cplusplus
extern "C" {
#endif
PocketDXMTResult PocketRunDXMT(void *metal_device, const void *vs, size_t vs_size, const void *ps, size_t ps_size);
#ifdef __cplusplus
}
#endif

#endif
