#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <d3d11.h>
#include <mmsystem.h>
#include <xinput.h>
#include <wrl/client.h>

#include "scene_dxmt_layout.h"

#include <array>
#include <algorithm>
#include <atomic>
#include <cstdio>
#include <cstring>

namespace {
using Microsoft::WRL::ComPtr;
constexpr UINT default_width = 640;
constexpr unsigned reference_frames = 12;

unsigned decimal(const char* text) {
    unsigned value = 0;
    for (; *text; ++text) {
        if (*text < '0' || *text > '9' || value > 10000) return UINT32_MAX;
        value = value * 10 + unsigned(*text - '0');
    }
    return value;
}

struct Vertex { float position[3], normal[3], uv[2]; };
struct Assets {
    Vertex vertices[24];
    unsigned short indices[36];
    unsigned char texture[16 * 16 * 4];
    unsigned char pcm[1600 * 2];
    float camera_gain;
    unsigned checksum = 2166136261u;
};

bool read_file(const char* name, void* data, size_t size, unsigned* checksum = nullptr) {
    FILE* file = std::fopen(name, "rb");
    if (!file) return false;
    unsigned char trailing;
    const bool exact = std::fread(data, 1, size, file) == size && std::fread(&trailing, 1, 1, file) == 0 &&
                       !std::ferror(file);
    const bool closed = std::fclose(file) == 0;
    if (exact && closed && checksum) {
        const auto* bytes = static_cast<const unsigned char*>(data);
        for (size_t i = 0; i < size; ++i) *checksum = (*checksum ^ bytes[i]) * 16777619u;
    }
    return exact && closed;
}

DWORD WINAPI load_assets(void* argument) {
    auto& a = *static_cast<Assets*>(argument);
    return read_file("scene.mesh", a.vertices, sizeof a.vertices, &a.checksum) &&
           read_file("scene.indices", a.indices, sizeof a.indices, &a.checksum) &&
           read_file("scene.rgba", a.texture, sizeof a.texture, &a.checksum) &&
           read_file("scene.pcm", a.pcm, sizeof a.pcm, &a.checksum) &&
           read_file("scene.cfg", &a.camera_gain, sizeof a.camera_gain, &a.checksum) &&
           a.camera_gain > 0.0f && a.camera_gain <= 1.0f ? 0u : 1u;
}

struct Sound {
    HWAVEOUT device{};
    WAVEHDR buffer{};
    bool prepared{};
    ~Sound() {
        if (!device) return;
        waveOutReset(device);
        if (prepared) waveOutUnprepareHeader(device, &buffer, sizeof buffer);
        waveOutClose(device);
    }
    bool initialize(Assets& assets) {
        WAVEFORMATEX format{WAVE_FORMAT_PCM, 1, 16000, 32000, 2, 16, 0};
        if (waveOutOpen(&device, WAVE_MAPPER, &format, 0, 0, CALLBACK_NULL) != MMSYSERR_NOERROR) return false;
        buffer.lpData = reinterpret_cast<char*>(assets.pcm);
        buffer.dwBufferLength = sizeof assets.pcm;
        prepared = waveOutPrepareHeader(device, &buffer, sizeof buffer) == MMSYSERR_NOERROR;
        return prepared;
    }
    void play() {
        if (prepared && !(buffer.dwFlags & WHDR_INQUEUE))
            waveOutWrite(device, &buffer, sizeof buffer);
    }
};

struct Window {
    HWND handle{};
    ~Window() { if (handle) DestroyWindow(handle); }
};

LRESULT CALLBACK window_proc(HWND window, UINT message, WPARAM wparam, LPARAM lparam) {
    if (message == WM_CLOSE) {
        PostQuitMessage(0);
        return 0;
    }
    return DefWindowProcW(window, message, wparam, lparam);
}

bool continue_window() {
    MSG message{};
    while (PeekMessageW(&message, nullptr, 0, 0, PM_REMOVE)) {
        if (message.message == WM_QUIT) return false;
        TranslateMessage(&message);
        DispatchMessageW(&message);
    }
    return true;
}

constexpr unsigned stream_chunks = 512;
constexpr unsigned stream_chunk_bytes = 65536;

struct StreamResult {
    std::atomic_bool stop{false};
    unsigned reads{}, random_reads{}, errors{}, max_read_us{};
    uint64_t read_us{}, bytes{};
    bool large_seek{};
};

bool stream_extent(FILE* input) {
    unsigned char byte = 0;
    return _fseeki64(input, (1LL << 32) + 4096, SEEK_SET) == 0 && std::fread(&byte, 1, 1, input) == 0 &&
           std::feof(input) && !std::ferror(input);
}

bool stream_chunk(unsigned char* buffer, unsigned chunk, bool verify_extent, StreamResult& result) {
    FILE* input = std::fopen("scene.stream", "rb");
    if (!input) return false;
    if (verify_extent) result.large_seek = stream_extent(input);
    LARGE_INTEGER start{}, end{}, frequency{};
    QueryPerformanceFrequency(&frequency);
    QueryPerformanceCounter(&start);
    const bool read = _fseeki64(input, int64_t(chunk) * stream_chunk_bytes, SEEK_SET) == 0 &&
                      std::fread(buffer, 1, stream_chunk_bytes, input) == stream_chunk_bytes;
    QueryPerformanceCounter(&end);
    const bool closed = std::fclose(input) == 0;
    unsigned marker = 0, trailer = 0;
    if (read) {
        std::memcpy(&marker, buffer, sizeof marker);
        std::memcpy(&trailer, buffer + stream_chunk_bytes - sizeof trailer, sizeof trailer);
    }
    if (!read || !closed || marker != chunk || trailer != ~chunk || (verify_extent && !result.large_seek)) return false;
    ++result.reads;
    result.bytes += stream_chunk_bytes;
    if (frequency.QuadPart > 0) {
        const auto microseconds = uint64_t(end.QuadPart - start.QuadPart) * 1000000 / frequency.QuadPart;
        result.read_us += microseconds;
        result.max_read_us = std::max(result.max_read_us, unsigned(microseconds));
    }
    return true;
}

bool stream_bounded_memory() {
    HANDLE heap = GetProcessHeap();
    auto* block = static_cast<unsigned char*>(HeapAlloc(heap, HEAP_ZERO_MEMORY, 64));
    if (!block) return false;
    block[0] = 0x5a;
    auto* expanded = static_cast<unsigned char*>(HeapReAlloc(heap, HEAP_ZERO_MEMORY, block, 4096));
    const bool valid = expanded && expanded[0] == 0x5a && expanded[4095] == 0;
    const bool freed = HeapFree(heap, 0, expanded ? expanded : block) != FALSE;
    return valid && freed;
}

bool stream_buffer_valid(void* buffer) {
    MEMORY_BASIC_INFORMATION memory{};
    return VirtualQuery(buffer, &memory, sizeof memory) == sizeof memory && memory.State == MEM_COMMIT &&
           memory.Protect == PAGE_READWRITE;
}

bool release_stream_buffer(void* buffer) {
    DWORD previous = 0;
    const bool protected_read = VirtualProtect(buffer, stream_chunk_bytes, PAGE_READONLY, &previous) && previous == PAGE_READWRITE;
    const bool decommitted = VirtualFree(buffer, stream_chunk_bytes, MEM_DECOMMIT) != FALSE;
    const bool released = VirtualFree(buffer, 0, MEM_RELEASE) != FALSE;
    return protected_read && decommitted && released;
}

DWORD WINAPI stream_assets(void* argument) {
    auto& result = *static_cast<StreamResult*>(argument);
    auto* buffer = static_cast<unsigned char*>(VirtualAlloc(nullptr, stream_chunk_bytes, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE));
    if (!buffer) { ++result.errors; return 1; }
    if (!stream_buffer_valid(buffer) || !stream_bounded_memory()) ++result.errors;
    for (unsigned index = 0; !result.errors && !result.stop.load(std::memory_order_relaxed); ++index) {
        const bool random = index % 4 == 3;
        const unsigned chunk = random ? (index * 197 + 73) % stream_chunks : (index - index / 4) % stream_chunks;
        if (!stream_chunk(buffer, chunk, index == 0, result)) ++result.errors;
        else if (random) ++result.random_reads;
        Sleep(50);
    }
    if (!release_stream_buffer(buffer)) ++result.errors;
    return result.errors != 0;
}

struct StreamWorker {
    StreamResult result;
    HANDLE handle{};
    ~StreamWorker() { finish(); }
    void finish() {
        if (!handle) return;
        result.stop.store(true, std::memory_order_relaxed);
        WaitForSingleObject(handle, INFINITE);
        CloseHandle(handle);
        handle = nullptr;
    }
};

int stream_reference() {
    StreamResult result;
    FILE* missing = std::fopen("scene.expected-missing", "rb");
    if (missing) { std::fclose(missing); return 1; }
    if (!stream_bounded_memory()) return 1;
    auto* buffer = static_cast<unsigned char*>(VirtualAlloc(nullptr, stream_chunk_bytes, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE));
    if (!buffer) return 1;
    bool valid = stream_buffer_valid(buffer);
    for (unsigned index = 0; index != 16 && valid; ++index)
        valid = stream_chunk(buffer, index & 1 ? stream_chunks - index : index, index == 0, result);
    if (!release_stream_buffer(buffer) || !valid) return 1;
    std::printf("{\"reads\":%u,\"bytes\":%llu,\"large_seek\":true,\"missing_file_rejected\":true}\n",
                result.reads, static_cast<unsigned long long>(result.bytes));
    return 0;
}

int failure(const char* stage, HRESULT hr = E_FAIL) {
    std::fprintf(stderr, "%s failed (0x%08lx)\n", stage, static_cast<unsigned long>(hr));
    return 1;
}

float axis(SHORT value) {
    if (value > XINPUT_GAMEPAD_LEFT_THUMB_DEADZONE)
        return float(value - XINPUT_GAMEPAD_LEFT_THUMB_DEADZONE) / (32767 - XINPUT_GAMEPAD_LEFT_THUMB_DEADZONE);
    if (value < -XINPUT_GAMEPAD_LEFT_THUMB_DEADZONE)
        return float(value + XINPUT_GAMEPAD_LEFT_THUMB_DEADZONE) / (32768 - XINPUT_GAMEPAD_LEFT_THUMB_DEADZONE);
    return 0;
}

struct Uniforms {
    float pose[4], material[4], camera[4];
};
}

int main(int argc, char** argv) {
    if (argc == 2 && std::strcmp(argv[1], "--stream-check") == 0) return stream_reference();
    const bool warp = argc == 2 && std::strcmp(argv[1], "--reference") == 0;
    const bool reference = warp || (argc == 2 && std::strcmp(argv[1], "--iphone-reference") == 0);
    const bool smoke = argc == 2 && std::strcmp(argv[1], "--smoke") == 0;
    const bool benchmark = argc == 5 && std::strcmp(argv[1], "--benchmark") == 0;
    const bool interactive = !reference && !smoke && !benchmark;
    const bool scripted = !interactive;
    const unsigned duration = benchmark ? decimal(argv[2]) : smoke ? 10 : 0;
    const unsigned width = benchmark ? decimal(argv[3]) : default_width;
    const unsigned height = width * 9 / 16;
    const unsigned target_fps = benchmark ? decimal(argv[4]) : 60;
    if (benchmark && ((duration != 10 && duration != 60 && duration != 300 && duration != 1200) ||
                      (width != 640 && width != 960 && width != 1280 && width != 1920) ||
                      (target_fps != 0 && target_fps != 30 && target_fps != 60))) return failure("benchmark configuration");
    Assets assets{};
    HANDLE worker = CreateThread(nullptr, 0, load_assets, &assets, 0, nullptr);
    if (!worker) return failure("create asset worker", HRESULT_FROM_WIN32(GetLastError()));
    const DWORD waited = WaitForSingleObject(worker, INFINITE);
    DWORD worker_exit = 1;
    const bool worker_ok = waited == WAIT_OBJECT_0 && GetExitCodeThread(worker, &worker_exit) && !worker_exit;
    CloseHandle(worker);
    if (!worker_ok) return failure("read assets");
    std::printf("PL_SCENE_ASSETS %08x\n", assets.checksum);

    const HINSTANCE instance = GetModuleHandleW(nullptr);
    WNDCLASSW cls{};
    cls.lpfnWndProc = window_proc;
    cls.hInstance = instance;
    cls.lpszClassName = L"PocketLeagueOriginalScene";
    if (!RegisterClassW(&cls)) return failure("register window", HRESULT_FROM_WIN32(GetLastError()));
    Window window{CreateWindowExW(0, cls.lpszClassName, L"PocketLeague Scene", WS_OVERLAPPEDWINDOW,
                                  CW_USEDEFAULT, CW_USEDEFAULT, width, height, nullptr, nullptr, instance, nullptr)};
    if (!window.handle) return failure("create window", HRESULT_FROM_WIN32(GetLastError()));
    if (interactive) ShowWindow(window.handle, SW_SHOW);

    DXGI_SWAP_CHAIN_DESC swap_desc{};
    swap_desc.BufferDesc.Width = width;
    swap_desc.BufferDesc.Height = height;
    swap_desc.BufferDesc.Format = DXGI_FORMAT_B8G8R8A8_UNORM;
    swap_desc.SampleDesc.Count = 1;
    swap_desc.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT;
    swap_desc.BufferCount = 2;
    swap_desc.OutputWindow = window.handle;
    swap_desc.Windowed = TRUE;
    swap_desc.SwapEffect = DXGI_SWAP_EFFECT_FLIP_DISCARD;
    ComPtr<IDXGISwapChain> swap;
    ComPtr<ID3D11Device> device;
    ComPtr<ID3D11DeviceContext> context;
    const D3D_DRIVER_TYPE driver = warp ? D3D_DRIVER_TYPE_WARP : D3D_DRIVER_TYPE_HARDWARE;
    HRESULT hr = D3D11CreateDeviceAndSwapChain(nullptr, driver, nullptr, 0, nullptr, 0, D3D11_SDK_VERSION,
                                               &swap_desc, &swap, &device, nullptr, &context);
    if (FAILED(hr)) return failure("create device and swap chain", hr);

#define CHECK(stage, expression) do { hr = (expression); if (FAILED(hr)) return failure(stage, hr); } while (false)
    {
        ComPtr<IUnknown> identity;
        ComPtr<ID3D11Device> repeated;
        CHECK("query COM identity", device.As(&identity));
        CHECK("query original interface", identity.As(&repeated));
        if (repeated.Get() != device.Get()) return failure("validate COM identity");
        repeated->AddRef();
        repeated->Release();
        const GUID unsupported{};
        void* rejected = device.Get();
        if (identity->QueryInterface(unsupported, &rejected) != E_NOINTERFACE || rejected)
            return failure("reject unsupported interface");
    }
    unsigned char vs_data[8192], ps_data[8192];
    // The builder pads the DXBC files. Header size selects the verified shader payload.
    if (!read_file("scene.vs.dxbc", vs_data, sizeof vs_data) ||
        !read_file("scene.ps.dxbc", ps_data, sizeof ps_data)) return failure("read shaders");
    unsigned vs_size, ps_size;
    std::memcpy(&vs_size, vs_data + 24, 4);
    std::memcpy(&ps_size, ps_data + 24, 4);
    if (vs_size < 32 || vs_size > sizeof vs_data || ps_size < 32 || ps_size > sizeof ps_data)
        return failure("validate shader lengths");
    ComPtr<ID3D11VertexShader> vs;
    ComPtr<ID3D11PixelShader> ps;
    CHECK("create vertex shader", device->CreateVertexShader(vs_data, vs_size, nullptr, &vs));
    CHECK("create pixel shader", device->CreatePixelShader(ps_data, ps_size, nullptr, &ps));
    const D3D11_INPUT_ELEMENT_DESC elements[] = {
        {"POSITION", 0, DXGI_FORMAT_R32G32B32_FLOAT, 0, 0, D3D11_INPUT_PER_VERTEX_DATA, 0},
        {"NORMAL", 0, DXGI_FORMAT_R32G32B32_FLOAT, 0, 12, D3D11_INPUT_PER_VERTEX_DATA, 0},
        {"TEXCOORD", 0, DXGI_FORMAT_R32G32_FLOAT, 0, 24, D3D11_INPUT_PER_VERTEX_DATA, 0}
    };
    ComPtr<ID3D11InputLayout> layout;
    CHECK("create input layout", device->CreateInputLayout(elements, 3, vs_data, vs_size, &layout));
    const D3D11_BUFFER_DESC vs_buffer{sizeof assets.vertices, D3D11_USAGE_IMMUTABLE, D3D11_BIND_VERTEX_BUFFER};
    const D3D11_BUFFER_DESC is_buffer{sizeof assets.indices, D3D11_USAGE_IMMUTABLE, D3D11_BIND_INDEX_BUFFER};
    const D3D11_BUFFER_DESC cb_buffer{sizeof(Uniforms), D3D11_USAGE_DEFAULT, D3D11_BIND_CONSTANT_BUFFER};
    const D3D11_SUBRESOURCE_DATA vertices{assets.vertices}, indices{assets.indices};
    ComPtr<ID3D11Buffer> vb, ib, cb;
    CHECK("create vertex buffer", device->CreateBuffer(&vs_buffer, &vertices, &vb));
    CHECK("create index buffer", device->CreateBuffer(&is_buffer, &indices, &ib));
    CHECK("create constant buffer", device->CreateBuffer(&cb_buffer, nullptr, &cb));
    const D3D11_TEXTURE2D_DESC texture_desc{16, 16, 1, 1, DXGI_FORMAT_R8G8B8A8_UNORM, {1, 0},
                                           D3D11_USAGE_IMMUTABLE, D3D11_BIND_SHADER_RESOURCE};
    const D3D11_SUBRESOURCE_DATA texels{assets.texture, 16 * 4};
    ComPtr<ID3D11Texture2D> texture, depth, back;
    ComPtr<ID3D11ShaderResourceView> resource;
    CHECK("create checker texture", device->CreateTexture2D(&texture_desc, &texels, &texture));
    CHECK("create shader resource view", device->CreateShaderResourceView(texture.Get(), nullptr, &resource));
    D3D11_SAMPLER_DESC sampler_desc{};
    sampler_desc.Filter = D3D11_FILTER_MIN_MAG_MIP_POINT;
    sampler_desc.AddressU = sampler_desc.AddressV = sampler_desc.AddressW = D3D11_TEXTURE_ADDRESS_WRAP;
    sampler_desc.ComparisonFunc = D3D11_COMPARISON_NEVER;
    sampler_desc.MaxLOD = D3D11_FLOAT32_MAX;
    ComPtr<ID3D11SamplerState> sampler;
    CHECK("create sampler", device->CreateSamplerState(&sampler_desc, &sampler));
    D3D11_BLEND_DESC blend_desc{};
    auto& blend_target = blend_desc.RenderTarget[0];
    blend_target.BlendEnable = TRUE;
    blend_target.SrcBlend = D3D11_BLEND_SRC_ALPHA;
    blend_target.DestBlend = D3D11_BLEND_INV_SRC_ALPHA;
    blend_target.BlendOp = D3D11_BLEND_OP_ADD;
    blend_target.SrcBlendAlpha = D3D11_BLEND_ONE;
    blend_target.DestBlendAlpha = D3D11_BLEND_ZERO;
    blend_target.BlendOpAlpha = D3D11_BLEND_OP_ADD;
    blend_target.RenderTargetWriteMask = D3D11_COLOR_WRITE_ENABLE_ALL;
    ComPtr<ID3D11BlendState> blend;
    CHECK("create blend state", device->CreateBlendState(&blend_desc, &blend));
    CHECK("get swap-chain buffer", swap->GetBuffer(0, IID_PPV_ARGS(&back)));
    ComPtr<ID3D11RenderTargetView> target;
    CHECK("create render target", device->CreateRenderTargetView(back.Get(), nullptr, &target));
    const D3D11_TEXTURE2D_DESC depth_desc{width, height, 1, 1, DXGI_FORMAT_D24_UNORM_S8_UINT, {1, 0},
                                         D3D11_USAGE_DEFAULT, D3D11_BIND_DEPTH_STENCIL};
    ComPtr<ID3D11DepthStencilView> depth_view;
    CHECK("create depth texture", device->CreateTexture2D(&depth_desc, nullptr, &depth));
    CHECK("create depth view", device->CreateDepthStencilView(depth.Get(), nullptr, &depth_view));
    ComPtr<ID3D11Texture2D> staging;
    if (reference) {
        const D3D11_TEXTURE2D_DESC staging_desc{width, height, 1, 1, DXGI_FORMAT_B8G8R8A8_UNORM, {1, 0},
                                               D3D11_USAGE_STAGING, 0, D3D11_CPU_ACCESS_READ};
        CHECK("create readback buffer", device->CreateTexture2D(&staging_desc, nullptr, &staging));
    }
    const D3D11_VIEWPORT viewport{0, 0, float(width), float(height), 0, 1};
    const UINT stride = sizeof(Vertex), offset = 0;
    context->IASetInputLayout(layout.Get());
    context->IASetVertexBuffers(0, 1, vb.GetAddressOf(), &stride, &offset);
    context->IASetIndexBuffer(ib.Get(), DXGI_FORMAT_R16_UINT, 0);
    context->IASetPrimitiveTopology(D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
    context->VSSetShader(vs.Get(), nullptr, 0);
    context->VSSetConstantBuffers(0, 1, cb.GetAddressOf());
    context->PSSetShader(ps.Get(), nullptr, 0);
    context->PSSetConstantBuffers(0, 1, cb.GetAddressOf());
    context->PSSetShaderResources(0, 1, resource.GetAddressOf());
    context->PSSetSamplers(0, 1, sampler.GetAddressOf());
    context->RSSetViewports(1, &viewport);
    context->OMSetBlendState(blend.Get(), nullptr, 0xffffffffu);

    Sound audio;
    const bool audio_ready = !scripted && audio.initialize(assets);
    StreamWorker streaming;
    if (benchmark) {
        streaming.handle = CreateThread(nullptr, 0, stream_assets, &streaming.result, 0, nullptr);
        if (!streaming.handle) return failure("start asset streaming worker");
    }
    LARGE_INTEGER start{}, now{}, frequency{};
    if (duration && (!QueryPerformanceFrequency(&frequency) || !QueryPerformanceCounter(&start)))
        return failure("start benchmark timer");
    float c = 1, s = 0, camera_x = 0, camera_y = 0;
    unsigned frame = 0, draws = 0, present_ok = 0, occluded = 0;
    DWORD last_buttons = 0;
    bool was_connected = false;
    unsigned camera_updates = 0, controller_connections = 0, audio_requests = 0;
    unsigned pixel = 0, background = 0;
    while (reference ? frame < reference_frames : smoke || continue_window()) {
        XINPUT_STATE input{};
        const bool available = !scripted && XInputGetState(0, &input) == ERROR_SUCCESS;
        if (available && !was_connected) {
            XINPUT_CAPABILITIES capabilities{};
            if (XInputGetCapabilities(0, XINPUT_FLAG_GAMEPAD, &capabilities) == ERROR_SUCCESS) ++controller_connections;
        }
        was_connected = available;
        if (reference && frame >= 6) input.Gamepad.sThumbLX = 14500;
        const DWORD buttons = input.Gamepad.wButtons;
        if (audio_ready && available && (buttons & ~last_buttons & XINPUT_GAMEPAD_A)) {
            audio.play();
            ++audio_requests;
        }
        last_buttons = buttons;
        const float previous_x = camera_x, previous_y = camera_y;
        camera_x += axis(input.Gamepad.sThumbLX) * assets.camera_gain;
        camera_y += axis(input.Gamepad.sThumbLY) * assets.camera_gain;
        float right_x = 0, right_y = 0;
        if (interactive) {
            camera_x = std::clamp(camera_x, -1.35f, 1.35f);
            camera_y = std::clamp(camera_y, -0.75f, 0.75f);
            right_x = axis(input.Gamepad.sThumbRX) * 0.25f;
            right_y = axis(input.Gamepad.sThumbRY) * 0.25f;
        }
        if (camera_x != previous_x || camera_y != previous_y || right_x || right_y) ++camera_updates;
        const float next_c = c * 0.9992001f - s * 0.0399893f;
        s = s * 0.9992001f + c * 0.0399893f;
        c = next_c;

        const float clear[4]{0.035f, 0.07f, 0.11f, 1};
        context->OMSetRenderTargets(1, target.GetAddressOf(), depth_view.Get());
        context->ClearRenderTargetView(target.Get(), clear);
        context->ClearDepthStencilView(depth_view.Get(), D3D11_CLEAR_DEPTH, 1, 0);
        const Uniforms cubes[] = {
            {{c, s, -0.9f, 0.0f}, {1, 0.58f, 0.24f, 1}, {camera_x, camera_y, 1.65f * height / width, 0}},
            {{c, -s, 1.1f, 0.20f + s * 0.35f}, {0.26f, 0.75f, 1, 0.75f},
             {camera_x + right_x, camera_y + right_y, 1.65f * height / width, 0}}
        };
        for (const Uniforms& cube : cubes) {
            context->UpdateSubresource(cb.Get(), 0, nullptr, &cube, 0, 0);
            context->DrawIndexed(36, 0, 0);
            ++draws;
        }
        if (reference && frame + 1 == reference_frames) {
            context->CopyResource(staging.Get(), back.Get());
            D3D11_MAPPED_SUBRESOURCE map{};
            CHECK("read reference frame", context->Map(staging.Get(), 0, D3D11_MAP_READ, 0, &map));
            const auto* bytes = static_cast<const unsigned char*>(map.pData);
            std::memcpy(&pixel, bytes + map.RowPitch * (height / 2) + 4 * (width * 2 / 5), 4);
            std::memcpy(&background, bytes, 4);
            context->Unmap(staging.Get(), 0);
        }
        hr = swap->Present(target_fps ? 1 : 0, 0);
        if (hr == S_OK) ++present_ok;
        else if (hr == DXGI_STATUS_OCCLUDED) ++occluded;
        else return failure("present", hr);
        ++frame;
        if (duration) {
            if (!QueryPerformanceCounter(&now)) return failure("read smoke timer");
            if (now.QuadPart - start.QuadPart >= frequency.QuadPart * duration) break;
            if (target_fps == 30) {
                const auto next = start.QuadPart + frequency.QuadPart * frame / target_fps;
                const auto milliseconds = (next - now.QuadPart) * 1000 / frequency.QuadPart;
                if (milliseconds > 0) Sleep(DWORD(milliseconds));
            }
        }
    }
    context->ClearState();
    streaming.finish();
    if (streaming.result.errors) return failure("stream external asset");
    if (benchmark)
        std::printf("PL_STREAM %u %u %llu %llu %u %u\n", streaming.result.reads, streaming.result.random_reads,
                    static_cast<unsigned long long>(streaming.result.bytes), static_cast<unsigned long long>(streaming.result.read_us),
                    streaming.result.max_read_us, unsigned(streaming.result.large_seek));
    if (reference && (pixel == background || camera_x <= 0)) return failure("validate scene output");
    std::printf("{\"frames\":%u,\"draws\":%u,\"present_ok\":%u,\"present_occluded\":%u,"
                "\"scene_pixel_bgra\":\"%08x\",\"background_bgra\":\"%08x\","
                "\"asset_checksum\":\"%08x\",\"worker_exit\":%lu,\"camera_moved\":%s,\"audio_ready\":%s,"
                "\"camera_updates\":%u,\"controller_connections\":%u,\"guest_audio_requests\":%u}\n",
                frame, draws, present_ok, occluded, pixel, background, assets.checksum,
                static_cast<unsigned long>(worker_exit), camera_updates ? "true" : "false", audio_ready ? "true" : "false",
                camera_updates, controller_connections, audio_requests);
    return 0;
}
