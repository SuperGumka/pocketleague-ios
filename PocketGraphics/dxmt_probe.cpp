#include "dxmt_probe.h"

#include "config/config.hpp"
#include "d3d11_device.hpp"
#include <cstring>

namespace dxmt {
Com<IMTLDXGIAdapter> CreateAdapter(WMT::Device, IDXGIFactory2 *, Config &);
extern "C" HRESULT WINAPI D3D11CoreCreateDevice(IDXGIFactory *, IDXGIAdapter *, UINT,
    const D3D_FEATURE_LEVEL *, UINT, ID3D11Device **);
}

// The pinned winemetal table includes this D3D12 service. This app ships only D3D11.
extern "C" int madeira_ir_convert(void *) {
    return static_cast<int32_t>(0xc0000002u); // STATUS_NOT_IMPLEMENTED
}

PocketDXMTResult PocketRunDXMT(const void *vs_bytes, size_t vs_size, const void *ps_bytes, size_t ps_size) {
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

    result.stage = "enumerate Metal adapters through DXMT";
    auto adapters = WMT::CopyAllDevices();
    if (!adapters || adapters.count() == 0) {
        result.hresult = E_FAIL;
        return result;
    }
    auto adapter = dxmt::CreateAdapter(adapters.object(0), nullptr, dxmt::Config::getInstance());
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
    result.backend_verified = 1;

    Com<ID3D11DeviceContext> context;
    device->GetImmediateContext(&context);
    Com<IMTLD3D11DeviceContext> dxmt_context;
    CHECK("query DXMT Metal context", context->QueryInterface(IID_PPV_ARGS(&dxmt_context)));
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
