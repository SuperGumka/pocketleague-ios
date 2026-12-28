#pragma once

#include <cstddef>
#include <cstdint>

namespace recomp {

struct SceneInputMetrics {
    uint64_t polls{}, changed_packets{}, native_events{}, connects{}, disconnects{}, reconnects{};
    uint64_t skipped_packets{}, max_poll_gap_us{}, max_native_to_poll_us{}, max_poll_to_present_us{};
    unsigned native_pressed{}, native_released{}, pressed{}, released{}, axes{}, triggers{};
};

struct SceneAudioMetrics {
    unsigned opened{}, submitted{}, started{}, completed{}, interrupted{}, errors{}, peak_queue{};
    uint64_t max_enqueue_us{}, max_submit_to_start_us{};
};

struct SceneAudioHost {
    void* context;
    void (*play)(void*, uint64_t, const void*, size_t, unsigned);
    void (*stop)(void*);
};

void SceneUpdateController(bool connected, uint16_t buttons, uint8_t lt, uint8_t rt,
                           float lx, float ly, float rx, float ry);
void ScenePreparePeripherals(SceneAudioHost host);
void SceneFinishPeripherals();
void SceneAudioStarted(uint64_t ticket);
void SceneAudioFinished(uint64_t ticket, bool success, bool interrupted);
void SceneInputPresented();
SceneInputMetrics SceneInputSnapshot();
SceneAudioMetrics SceneAudioSnapshot();

} // namespace recomp
