#pragma once

#include <atomic>
#include <cstdint>

namespace recomp {

struct SceneStats {
    std::atomic_uint draws{}, presents{}, shaders{}, resources{};
    std::atomic_bool stop{}, bound{}, device_created{};
    std::atomic_uint last_hresult{}, released{}, forced_releases{};
    std::atomic_uint64_t metal_bytes{};
};

void PrepareSceneSurface(void* layer, void* metal, SceneStats& stats);
bool AttachSceneWindow(uint64_t hwnd);
void DetachSceneWindow(uint64_t hwnd);
uint32_t OpenSceneDevice(uint64_t hwnd, unsigned width, unsigned height,
                         uint64_t swap_out, uint64_t device_out, uint64_t context_out);
void FinishSceneSurface();
bool SceneStopRequested();

}  // namespace recomp
