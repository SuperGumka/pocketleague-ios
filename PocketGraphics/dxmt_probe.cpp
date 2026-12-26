#include "dxmt_probe.h"

#include "d3d11_device.hpp"
#include "d3d11_swapchain.hpp"
#include "dxgi_object.hpp"
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstring>
#include <thread>
#include <vector>

namespace dxmt {
extern "C" HRESULT WINAPI D3D11CoreCreateDevice(IDXGIFactory *, IDXGIAdapter *, UINT,
    const D3D_FEATURE_LEVEL *, UINT, ID3D11Device **);

HRESULT CreateSwapChain(IDXGIFactory1 *, MTLD3D11Device *, HWND, const DXGI_SWAP_CHAIN_DESC1 *,
                        const DXGI_SWAP_CHAIN_FULLSCREEN_DESC *, IDXGISwapChain1 **out) {
    if (out) *out = nullptr;
    return E_NOTIMPL;
}

UINT RottrTargetHeight(MTLD3D11Device *, const D3D11_TEXTURE2D_DESC1 &) { return 0; }
}

namespace {
// A local Metal adapter for this offscreen probe. DXMT owns the D3D11 device and context.
class HeadlessAdapter final : public dxmt::MTLDXGIObject<IMTLDXGIAdapter> {
public:
    explicit HeadlessAdapter(WMT::Device device) : device_(device) {}

    HRESULT STDMETHODCALLTYPE QueryInterface(REFIID id, void **out) override {
        if (!out) return E_POINTER;
        *out = nullptr;
        if (id != __uuidof(IUnknown) && id != __uuidof(IDXGIObject) &&
            id != __uuidof(IDXGIAdapter) && id != __uuidof(IDXGIAdapter1) &&
            id != __uuidof(IDXGIAdapter2) && id != __uuidof(IDXGIAdapter3) &&
            id != __uuidof(IDXGIAdapter4) && id != __uuidof(IMTLDXGIAdapter))
            return E_NOINTERFACE;
        *out = dxmt::ref(static_cast<IMTLDXGIAdapter *>(this));
        return S_OK;
    }

    WMT::Device STDMETHODCALLTYPE GetMTLDevice() override { return device_; }
    D3DKMT_HANDLE STDMETHODCALLTYPE GetLocalD3DKMT() override { return 0; }
    HRESULT STDMETHODCALLTYPE GetParent(REFIID, void **out) override {
        if (!out) return E_POINTER;
        *out = nullptr;
        return E_NOINTERFACE;
    }
    HRESULT STDMETHODCALLTYPE EnumOutputs(UINT, IDXGIOutput **out) override {
        if (!out) return E_POINTER;
        *out = nullptr;
        return DXGI_ERROR_NOT_FOUND;
    }
    HRESULT STDMETHODCALLTYPE GetDesc(DXGI_ADAPTER_DESC *) override { return E_NOTIMPL; }
    HRESULT STDMETHODCALLTYPE GetDesc1(DXGI_ADAPTER_DESC1 *) override { return E_NOTIMPL; }
    HRESULT STDMETHODCALLTYPE GetDesc2(DXGI_ADAPTER_DESC2 *) override { return E_NOTIMPL; }
    HRESULT STDMETHODCALLTYPE GetDesc3(DXGI_ADAPTER_DESC3 *) override { return E_NOTIMPL; }
    HRESULT STDMETHODCALLTYPE CheckInterfaceSupport(REFGUID, LARGE_INTEGER *) override { return E_NOINTERFACE; }
    HRESULT STDMETHODCALLTYPE RegisterHardwareContentProtectionTeardownStatusEvent(HANDLE, DWORD *) override {
        return E_NOTIMPL;
    }
    void STDMETHODCALLTYPE UnregisterHardwareContentProtectionTeardownStatus(DWORD) override {}
    HRESULT STDMETHODCALLTYPE QueryVideoMemoryInfo(UINT, DXGI_MEMORY_SEGMENT_GROUP, DXGI_QUERY_VIDEO_MEMORY_INFO *) override {
        return E_NOTIMPL;
    }
    HRESULT STDMETHODCALLTYPE SetVideoMemoryReservation(UINT, DXGI_MEMORY_SEGMENT_GROUP, UINT64) override {
        return E_NOTIMPL;
    }
    HRESULT STDMETHODCALLTYPE RegisterVideoMemoryBudgetChangeNotificationEvent(HANDLE, DWORD *) override {
        return E_NOTIMPL;
    }
    void STDMETHODCALLTYPE UnregisterVideoMemoryBudgetChangeNotification(DWORD) override {}

private:
    WMT::Device device_;
};
}

// The pinned winemetal table includes this D3D12 service. This app ships only D3D11.
extern "C" int madeira_ir_convert(void *) {
    return static_cast<int32_t>(0xc0000002u); // STATUS_NOT_IMPLEMENTED
}

// These unused Madeira services are outside the offscreen diagnostic.
extern "C" {
unsigned long ios_wow_base() { return 0; }
int32_t NtSetEvent(void *, void *) { return static_cast<int32_t>(0xc0000002u); }
int ios_frame_stats_on = 0;
volatile int ios_exc_msg_count = 0;
volatile int ios_srv_wait_count = 0;
volatile int ios_srv_wait_timeouts = 0;
volatile int ios_srv_req_count = 0;
volatile long long ios_srv_wait_us = 0;
volatile long long ios_srv_wait_req_us = 0;
unsigned long long ios_fps_cap_dxmt_pace() { return 0; }
void ios_xp_set_role(int, uint64_t) {}
void ios_xp_pe_publish(uint64_t, uint64_t) {}
void ios_frame_game_tick() {}
void ios_frame_encode_present(int) {}
void ios_frame_drawable_wait(unsigned long long) {}
void ios_frame_gpu(unsigned long long, unsigned long long) {}
void ios_frame_note_display(int, int, int) {}
void ios_frame_limiter(unsigned long long) {}
void ios_frame_pass(unsigned, unsigned, unsigned, unsigned) {}
void madeira_frame_mark(const void *) {}
int madeira_sfx_wanted() { return 0; }
int madeira_sfx_apply(void *, void *) { return 0; }
void madeira_vframes_committed(void *) {}
int madeira_vframes_next(void *, int, void **out) {
    if (out) *out = nullptr;
    return 0;
}
int madeira_vframes_present(void *, void *, double) { return 0; }
void madeira_swap_overlay_stats(unsigned long long *file, unsigned long long *donor,
                                unsigned long long *pool, unsigned long long *guarded) {
    unsigned long long *counters[] = {file, donor, pool, guarded};
    for (auto *value : counters) {
        if (value) *value = 0;
    }
}
}

PocketDXMTResult PocketRunDXMT(void *metal_device, const void *vs_bytes, size_t vs_size,
                            const void *ps_bytes, size_t ps_size) {
    using dxmt::Com;
    PocketDXMTResult result = {};
    result.stage = "load DXBC";
    if (vs_size < 4 || ps_size < 4 || std::memcmp(vs_bytes, "DXBC", 4) || std::memcmp(ps_bytes, "DXBC", 4)) {
        result.hresult = E_INVALIDARG;
        return result;
    }

#define CHECK(label, expression) do { \
    result.stage = label; \
    result.hresult = (expression); \
    if (FAILED(result.hresult)) return result; \
} while (false)

    result.stage = "select local Metal device";
    if (!metal_device) {
        result.hresult = E_FAIL;
        return result;
    }
    WMT::Device local;
    local.handle = reinterpret_cast<obj_handle_t>(metal_device);
    auto adapter = Com<HeadlessAdapter>::transfer(new HeadlessAdapter(local));
    Com<ID3D11Device> device;
    const D3D_FEATURE_LEVEL level = D3D_FEATURE_LEVEL_11_0;
    CHECK("DXMT D3D11CoreCreateDevice", dxmt::D3D11CoreCreateDevice(nullptr, adapter.ptr(), 0, &level, 1, &device));
    result.feature_level = device->GetFeatureLevel();
    Com<IMTLDXGIDevice> dxmt_device;
    CHECK("query DXMT Metal device", device->QueryInterface(IID_PPV_ARGS(&dxmt_device)));
    auto gpu = dxmt_device->GetMTLDevice();
    if (!gpu.handle || gpu.handle != adapter->GetMTLDevice().handle ||
        !gpu.name().getCString(result.metal_device, sizeof(result.metal_device), WMTUTF8StringEncoding)) {
        result.hresult = E_FAIL;
        return result;
    }
    Com<ID3D11DeviceContext> context;
    device->GetImmediateContext(&context);
    Com<IMTLD3D11DeviceContext> dxmt_context;
    CHECK("query DXMT Metal context", context->QueryInterface(IID_PPV_ARGS(&dxmt_context)));
    result.backend_verified = 1;
    Com<ID3D11VertexShader> vs;
    Com<ID3D11PixelShader> ps;
    CHECK("create vertex shader from DXBC", device->CreateVertexShader(vs_bytes, vs_size, nullptr, &vs));
    CHECK("create pixel shader from DXBC", device->CreatePixelShader(ps_bytes, ps_size, nullptr, &ps));
    result.shaders_created = 1;

    constexpr UINT side = 64;
    Com<ID3D11Texture2D> target, staging;
    Com<ID3D11RenderTargetView> view;
    D3D11_TEXTURE2D_DESC desc = {};
    desc.Width = side;
    desc.Height = side;
    desc.MipLevels = 1;
    desc.ArraySize = 1;
    desc.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
    desc.SampleDesc.Count = 1;
    desc.BindFlags = D3D11_BIND_RENDER_TARGET;
    CHECK("create render target", device->CreateTexture2D(&desc, nullptr, &target));
    CHECK("create render target view", device->CreateRenderTargetView(target.ptr(), nullptr, &view));
    desc.Usage = D3D11_USAGE_STAGING;
    desc.BindFlags = 0;
    desc.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
    CHECK("create staging texture", device->CreateTexture2D(&desc, nullptr, &staging));
    D3D11_RASTERIZER_DESC raster_desc = {};
    raster_desc.FillMode = D3D11_FILL_SOLID;
    raster_desc.CullMode = D3D11_CULL_NONE;
    raster_desc.DepthClipEnable = TRUE;
    Com<ID3D11RasterizerState> raster;
    CHECK("create rasterizer", device->CreateRasterizerState(&raster_desc, &raster));

    ID3D11RenderTargetView *target_view = view.ptr();
    const float blue[4] = {0, 0, 1, 1};
    const D3D11_VIEWPORT viewport = {0, 0, side, side, 0, 1};
    context->OMSetRenderTargets(1, &target_view, nullptr);
    context->ClearRenderTargetView(target_view, blue);
    context->RSSetViewports(1, &viewport);
    context->RSSetState(raster.ptr());
    context->IASetPrimitiveTopology(D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
    context->VSSetShader(vs.ptr(), nullptr, 0);
    context->PSSetShader(ps.ptr(), nullptr, 0);
    context->Draw(3, 0);
    context->CopyResource(staging.ptr(), target.ptr());
    D3D11_MAPPED_SUBRESOURCE mapped = {};
    CHECK("draw and map staging texture", context->Map(staging.ptr(), 0, D3D11_MAP_READ, 0, &mapped));
    result.readback_mapped = 1;
    if (mapped.pData && mapped.RowPitch >= side * 4) {
        const auto *pixels = static_cast<const uint8_t *>(mapped.pData);
        std::memcpy(result.corner, pixels, 4);
        std::memcpy(result.center, pixels + 32 * size_t(mapped.RowPitch) + 32 * 4, 4);
    }
    context->Unmap(staging.ptr(), 0);
    CHECK("query device removal status", device->GetDeviceRemovedReason());
    result.metal_bytes = gpu.currentAllocatedSize();
    const uint8_t expected_corner[4] = {0, 0, 255, 255};
    const uint8_t expected_center[4] = {0, 255, 0, 255};
    result.passed = !std::memcmp(result.corner, expected_corner, 4) && !std::memcmp(result.center, expected_center, 4);
    result.stage = result.passed ? "passed" : "pixel mismatch";
    return result;
#undef CHECK
}

PocketDXMTResult PocketRunDXMTLoad(void *metal_device, const void *vs_bytes, size_t vs_size,
    const void *ps_bytes, size_t ps_size, const PocketDXMTLoadConfig *config,
    const volatile int *stop_requested, PocketDXMTLoadSampleCallback sample_callback,
    void *sample_context) {
    using Clock = std::chrono::steady_clock;
    using Milliseconds = std::chrono::duration<double, std::milli>;
    using dxmt::Com;
    PocketDXMTResult result = {};
    result.stage = "validate load configuration";
    if (!config || !metal_device || !vs_bytes || !ps_bytes || vs_size < 4 || ps_size < 4 ||
        std::memcmp(vs_bytes, "DXBC", 4) || std::memcmp(ps_bytes, "DXBC", 4) ||
        config->duration_seconds == 0 || config->sample_interval_seconds == 0 ||
        config->target_frame_rate == 0 || config->draws_per_frame == 0 ||
        config->target_width < 64 || config->target_height < 64) {
        result.hresult = E_INVALIDARG;
        return result;
    }

#define LOAD_CHECK(label, expression) do { \
    result.stage = label; \
    result.hresult = (expression); \
    if (FAILED(result.hresult)) return result; \
} while (false)

    WMT::Device local;
    local.handle = reinterpret_cast<obj_handle_t>(metal_device);
    auto adapter = Com<HeadlessAdapter>::transfer(new HeadlessAdapter(local));
    Com<ID3D11Device> device;
    const D3D_FEATURE_LEVEL requested_level = D3D_FEATURE_LEVEL_11_0;
    LOAD_CHECK("create sustained DXMT device", dxmt::D3D11CoreCreateDevice(
        nullptr, adapter.ptr(), 0, &requested_level, 1, &device));
    result.feature_level = device->GetFeatureLevel();
    Com<IMTLDXGIDevice> dxmt_device;
    LOAD_CHECK("verify sustained DXMT Metal device", device->QueryInterface(IID_PPV_ARGS(&dxmt_device)));
    auto gpu = dxmt_device->GetMTLDevice();
    if (!gpu.handle || gpu.handle != adapter->GetMTLDevice().handle ||
        !gpu.name().getCString(result.metal_device, sizeof(result.metal_device), WMTUTF8StringEncoding)) {
        result.stage = "verify sustained Metal device identity";
        result.hresult = E_FAIL;
        return result;
    }
    Com<ID3D11DeviceContext> context;
    device->GetImmediateContext(&context);
    Com<IMTLD3D11DeviceContext> dxmt_context;
    LOAD_CHECK("verify sustained DXMT context", context->QueryInterface(IID_PPV_ARGS(&dxmt_context)));
    result.backend_verified = 1;

    Com<ID3D11VertexShader> vs;
    Com<ID3D11PixelShader> ps;
    LOAD_CHECK("create sustained vertex shader", device->CreateVertexShader(vs_bytes, vs_size, nullptr, &vs));
    LOAD_CHECK("create sustained pixel shader", device->CreatePixelShader(ps_bytes, ps_size, nullptr, &ps));
    result.shaders_created = 1;
    D3D11_TEXTURE2D_DESC desc = {};
    desc.Width = config->target_width;
    desc.Height = config->target_height;
    desc.MipLevels = 1;
    desc.ArraySize = 1;
    desc.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
    desc.SampleDesc.Count = 1;
    desc.BindFlags = D3D11_BIND_RENDER_TARGET;
    Com<ID3D11Texture2D> target;
    Com<ID3D11RenderTargetView> view;
    LOAD_CHECK("create sustained render target", device->CreateTexture2D(&desc, nullptr, &target));
    LOAD_CHECK("create sustained render target view", device->CreateRenderTargetView(target.ptr(), nullptr, &view));
    D3D11_RASTERIZER_DESC raster_desc = {};
    raster_desc.FillMode = D3D11_FILL_SOLID;
    raster_desc.CullMode = D3D11_CULL_NONE;
    raster_desc.DepthClipEnable = TRUE;
    Com<ID3D11RasterizerState> raster;
    LOAD_CHECK("create sustained rasterizer", device->CreateRasterizerState(&raster_desc, &raster));
    ID3D11RenderTargetView *target_view = view.ptr();
    const D3D11_VIEWPORT viewport = {0, 0, static_cast<float>(config->target_width),
        static_cast<float>(config->target_height), 0, 1};
    context->OMSetRenderTargets(1, &target_view, nullptr);
    context->RSSetViewports(1, &viewport);
    context->RSSetState(raster.ptr());
    context->IASetPrimitiveTopology(D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
    context->VSSetShader(vs.ptr(), nullptr, 0);
    context->PSSetShader(ps.ptr(), nullptr, 0);

    auto percentile = [](std::vector<double> values, double p) -> double {
        if (values.empty()) return 0;
        std::sort(values.begin(), values.end());
        const size_t index = static_cast<size_t>(std::ceil(p * values.size())) - 1;
        return values[std::min(index, values.size() - 1)];
    };
    std::vector<double> cpu_window, wait_window, interval_window;
    const auto run_start = Clock::now();
    const auto run_end = run_start + std::chrono::seconds(config->duration_seconds);
    const auto frame_budget = std::chrono::duration_cast<Clock::duration>(
        std::chrono::duration<double>(1.0 / config->target_frame_rate));
    auto sample_end = run_start + std::chrono::seconds(config->sample_interval_seconds);
    auto previous_frame_start = run_start;
    uint64_t completed_frames = 0;
    uint64_t missed_deadlines = 0;
    result.stage = "running repeated DXMT draw";
    if (sample_callback) {
        PocketDXMTLoadSample sample = {};
        sample.metal_allocation_bytes = gpu.currentAllocatedSize();
        sample.hresult = device->GetDeviceRemovedReason();
        std::strncpy(sample.stage, "load_started", sizeof(sample.stage) - 1);
        sample_callback(&sample, sample_context);
    }
    while (Clock::now() < run_end && !(stop_requested && __atomic_load_n(stop_requested, __ATOMIC_RELAXED))) {
        const auto frame_start = Clock::now();
        if (completed_frames) interval_window.push_back(Milliseconds(frame_start - previous_frame_start).count());
        previous_frame_start = frame_start;
        const auto cpu_start = Clock::now();
        const float clear[4] = {0.0f, 0.0f, 0.25f, 1.0f};
        context->ClearRenderTargetView(target_view, clear);
        for (uint32_t draw = 0; draw < config->draws_per_frame; ++draw) context->Draw(3, 0);
        context->Flush();
        const auto cpu_done = Clock::now();
        cpu_window.push_back(Milliseconds(cpu_done - cpu_start).count());
        const auto wait_start = Clock::now();
        dxmt_context->WaitUntilGPUIdle();
        const auto frame_done = Clock::now();
        wait_window.push_back(Milliseconds(frame_done - wait_start).count());
        if (frame_done - frame_start > frame_budget) ++missed_deadlines;
        ++completed_frames;
        result.hresult = device->GetDeviceRemovedReason();
        if (FAILED(result.hresult)) {
            result.stage = "DXMT device removed during sustained draw";
            return result;
        }
        if (frame_done < frame_start + frame_budget) std::this_thread::sleep_until(frame_start + frame_budget);

        const auto now = Clock::now();
        if (now >= sample_end || now >= run_end) {
            PocketDXMTLoadSample sample = {};
            sample.elapsed_ms = static_cast<uint64_t>(Milliseconds(now - run_start).count());
            sample.completed_frames = completed_frames;
            sample.missed_deadlines = missed_deadlines;
            sample.cpu_submission_p50_ms = percentile(cpu_window, 0.50);
            sample.cpu_submission_p95_ms = percentile(cpu_window, 0.95);
            sample.completion_wait_p50_ms = percentile(wait_window, 0.50);
            sample.completion_wait_p95_ms = percentile(wait_window, 0.95);
            sample.frame_interval_p50_ms = percentile(interval_window, 0.50);
            sample.frame_interval_p95_ms = percentile(interval_window, 0.95);
            sample.frame_interval_p99_ms = percentile(interval_window, 0.99);
            sample.metal_allocation_bytes = gpu.currentAllocatedSize();
            sample.hresult = device->GetDeviceRemovedReason();
            std::strncpy(sample.stage, "running", sizeof(sample.stage) - 1);
            if (sample_callback) sample_callback(&sample, sample_context);
            cpu_window.clear();
            wait_window.clear();
            interval_window.clear();
            sample_end += std::chrono::seconds(config->sample_interval_seconds);
        }
    }
    dxmt_context->WaitUntilGPUIdle();
    const auto run_finish = Clock::now();
    result.hresult = device->GetDeviceRemovedReason();
    result.metal_bytes = gpu.currentAllocatedSize();
    result.load_completed_frames = completed_frames;
    result.load_missed_deadlines = missed_deadlines;
    result.load_elapsed_ms = static_cast<uint64_t>(Milliseconds(run_finish - run_start).count());
    result.load_completed_normally = run_finish >= run_end &&
        !(stop_requested && __atomic_load_n(stop_requested, __ATOMIC_RELAXED));
    if (sample_callback && (!cpu_window.empty() || !wait_window.empty() || !interval_window.empty())) {
        PocketDXMTLoadSample sample = {};
        sample.elapsed_ms = result.load_elapsed_ms;
        sample.completed_frames = completed_frames;
        sample.missed_deadlines = missed_deadlines;
        sample.cpu_submission_p50_ms = percentile(cpu_window, 0.50);
        sample.cpu_submission_p95_ms = percentile(cpu_window, 0.95);
        sample.completion_wait_p50_ms = percentile(wait_window, 0.50);
        sample.completion_wait_p95_ms = percentile(wait_window, 0.95);
        sample.frame_interval_p50_ms = percentile(interval_window, 0.50);
        sample.frame_interval_p95_ms = percentile(interval_window, 0.95);
        sample.frame_interval_p99_ms = percentile(interval_window, 0.99);
        sample.metal_allocation_bytes = result.metal_bytes;
        sample.hresult = result.hresult;
        std::strncpy(sample.stage, "final", sizeof(sample.stage) - 1);
        sample_callback(&sample, sample_context);
    }
    result.passed = SUCCEEDED(result.hresult) && completed_frames > 0;
    result.stage = result.passed ? "load stopped cleanly" : "no completed load frames";
    return result;
#undef LOAD_CHECK
}
