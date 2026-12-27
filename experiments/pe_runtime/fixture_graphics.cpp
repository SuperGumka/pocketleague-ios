#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <d3d11.h>
#include <dxgi.h>

#include <array>
#include <cstdio>
#include <wrl/client.h>

namespace {

using Microsoft::WRL::ComPtr;
constexpr UINT kSize = 64;

struct TestWindow {
    HWND handle;
    ~TestWindow() { if (handle) DestroyWindow(handle); }
};

int failure(const char* stage, HRESULT hr) {
    std::fprintf(stderr, "%s failed (0x%08lx)\n", stage, static_cast<unsigned long>(hr));
    return 1;
}

}  // namespace

int main() {
    const HINSTANCE instance = GetModuleHandleW(nullptr);
    WNDCLASSW cls{};
    cls.lpfnWndProc = DefWindowProcW;
    cls.hInstance = instance;
    cls.lpszClassName = L"PocketLeagueD3D11Fixture";
    if (!RegisterClassW(&cls)) return failure("register window", HRESULT_FROM_WIN32(GetLastError()));
    TestWindow window{CreateWindowExW(0, cls.lpszClassName, L"PocketLeague D3D11 Fixture",
                                      WS_OVERLAPPEDWINDOW, 0, 0, kSize, kSize, nullptr, nullptr, instance, nullptr)};
    if (!window.handle) return failure("create window", HRESULT_FROM_WIN32(GetLastError()));

    DXGI_SWAP_CHAIN_DESC descriptor{};
    descriptor.BufferDesc.Width = kSize;
    descriptor.BufferDesc.Height = kSize;
    descriptor.BufferDesc.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
    descriptor.SampleDesc.Count = 1;
    descriptor.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT;
    descriptor.BufferCount = 2;
    descriptor.OutputWindow = window.handle;
    descriptor.Windowed = TRUE;
    descriptor.SwapEffect = DXGI_SWAP_EFFECT_FLIP_DISCARD;
    ComPtr<IDXGISwapChain> swap;
    ComPtr<ID3D11Device> device;
    ComPtr<ID3D11DeviceContext> context;
    HRESULT hr = D3D11CreateDeviceAndSwapChain(nullptr, D3D_DRIVER_TYPE_WARP, nullptr, 0,
                                                nullptr, 0, D3D11_SDK_VERSION, &descriptor,
                                                &swap, &device, nullptr, &context);
    if (FAILED(hr)) return failure("create device and swap chain", hr);

    ComPtr<ID3D11Texture2D> backBuffer;
    hr = swap->GetBuffer(0, IID_PPV_ARGS(&backBuffer));
    if (FAILED(hr)) return failure("get back buffer", hr);
    ComPtr<ID3D11RenderTargetView> view;
    hr = device->CreateRenderTargetView(backBuffer.Get(), nullptr, &view);
    if (FAILED(hr)) return failure("create render target view", hr);

    D3D11_TEXTURE2D_DESC readback{};
    backBuffer->GetDesc(&readback);
    readback.Usage = D3D11_USAGE_STAGING;
    readback.BindFlags = 0;
    readback.MiscFlags = 0;
    readback.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
    ComPtr<ID3D11Texture2D> staging;
    hr = device->CreateTexture2D(&readback, nullptr, &staging);
    if (FAILED(hr)) return failure("create readback texture", hr);

    constexpr std::array<std::array<float, 4>, 3> colors{{
        {1, 0, 0, 1}, {0, 1, 0, 1}, {0, 0, 1, 1},
    }};
    unsigned presented = 0;
    unsigned occluded = 0;
    for (const auto& color : colors) {
        context->ClearRenderTargetView(view.Get(), color.data());
        context->CopyResource(staging.Get(), backBuffer.Get());
        D3D11_MAPPED_SUBRESOURCE mapped{};
        hr = context->Map(staging.Get(), 0, D3D11_MAP_READ, 0, &mapped);
        if (FAILED(hr)) return failure("map readback texture", hr);
        const auto* center = static_cast<const unsigned char*>(mapped.pData) +
                             mapped.RowPitch * (kSize / 2) + 4 * (kSize / 2);
        bool matches = true;
        for (size_t channel = 0; channel < color.size(); ++channel) {
            if (center[channel] != static_cast<unsigned char>(color[channel] * 255)) matches = false;
        }
        context->Unmap(staging.Get(), 0);
        if (!matches) return failure("verify readback pixel", E_FAIL);
        hr = swap->Present(0, 0);
        if (hr == S_OK) ++presented;
        else if (hr == DXGI_STATUS_OCCLUDED) ++occluded;
        else return failure("submit DXGI present", hr);
    }

    std::printf("{\"verified_pixel_readbacks\":%zu,\"present_ok\":%u,\"present_occluded\":%u}\n",
                colors.size(), presented, occluded);
    return 0;
}
