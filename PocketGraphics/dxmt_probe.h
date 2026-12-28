#ifndef POCKET_DXMT_PROBE_H
#define POCKET_DXMT_PROBE_H

#include <stddef.h>
#include <stdint.h>

typedef struct PocketDXGIPresentationResult {
    const char *stage;
    uint32_t hresult;
    unsigned layer_bound;
    unsigned backend_verified;
    unsigned swap_chain_created;
    unsigned bridge_calls;
    unsigned present_attempts;
    unsigned present_s_ok;
    unsigned present_errors;
    unsigned color_mask;
    uint64_t metal_bytes;
} PocketDXGIPresentationResult;

typedef struct PocketDXMTResult {
    const char *stage;
    int32_t hresult;
    uint32_t feature_level;
    int backend_verified;
    int shaders_created;
    int buffer_uploaded;
    int render_target_created;
    int readback_mapped;
    int passed;
    uint64_t metal_bytes;
    uint64_t load_completed_frames;
    uint64_t load_missed_deadlines;
    uint64_t load_elapsed_ms;
    int load_completed_normally;
    uint8_t corner[4];
    uint8_t center[4];
    char metal_device[256];
} PocketDXMTResult;

typedef struct PocketDXMTAOTContext {
    void *metal_device;
    const void *vs;
    size_t vs_size;
    const void *ps;
    size_t ps_size;
    PocketDXMTResult result;
    uint32_t bridge_calls;
} PocketDXMTAOTContext;

typedef struct PocketDXMTLoadSample {
    uint64_t elapsed_ms;
    uint64_t completed_frames;
    uint64_t missed_deadlines;
    double cpu_submission_p50_ms;
    double cpu_submission_p95_ms;
    double completion_wait_p50_ms;
    double completion_wait_p95_ms;
    double frame_interval_p50_ms;
    double frame_interval_p95_ms;
    double frame_interval_p99_ms;
    uint64_t pacing_wake_samples;
    double pacing_wake_late_p50_ms;
    double pacing_wake_late_p95_ms;
    uint64_t pacing_resume_samples;
    double pacing_resume_p50_ms;
    double pacing_resume_p95_ms;
    uint64_t metal_allocation_bytes;
    int32_t hresult;
    char stage[96];
} PocketDXMTLoadSample;

typedef void (*PocketDXMTLoadSampleCallback)(const PocketDXMTLoadSample *, void *);
typedef struct PocketDXMTLoadConfig {
    uint32_t duration_seconds;
    uint32_t sample_interval_seconds;
    uint32_t target_frame_rate;
    uint32_t draws_per_frame;
    uint32_t target_width;
    uint32_t target_height;
} PocketDXMTLoadConfig;

#ifdef __cplusplus
extern "C" {
#endif

void *PocketDXGICreatePresentation(void *layer, void *metal, unsigned width, unsigned height);
uint32_t PocketDXGIOpenGuestPresentation(void *session, void **device, void **context, void **swap_chain);
uint64_t PocketDXGIPresentationMetalBytes(void *session);
void PocketDXGIPresentationDrain(void *session);
PocketDXGIPresentationResult PocketDXGIPresentationSnapshot(void *session);
void PocketDXGIDestroyPresentation(void *session);
PocketDXMTResult PocketRunDXMT(void *metal_device, const void *vs, size_t vs_size, const void *ps, size_t ps_size);
uint32_t pocket_dxmt_bridge(void *context, uint32_t operation, uint32_t vertex_count,
    uint32_t marker, uint8_t *vertex_data);
PocketDXMTResult PocketRunDXMTLoad(void *metal_device, const void *vs, size_t vs_size,
    const void *ps, size_t ps_size, const PocketDXMTLoadConfig *config,
    const volatile int *stop_requested, PocketDXMTLoadSampleCallback sample_callback,
    void *sample_context);
#ifdef __cplusplus
}
#endif

#endif
