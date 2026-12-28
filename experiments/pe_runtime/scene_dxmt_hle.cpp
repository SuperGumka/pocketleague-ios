#include <windows.h>
#include <d3d11.h>
#include <dxgi.h>

#include "dxmt_probe.h"
#include "scene_dxmt.h"
#include "scene_dxmt_layout.h"
#include "scene_peripherals.h"
#include "runtime/hle/hle.h"
#include "runtime/hle/kernel32_state.h"
#include "runtime/log.h"

#include <array>
#include <chrono>
#include <cstring>
#include <map>
#include <string>

namespace recomp {
namespace {

using Clock = std::chrono::steady_clock;

uint64_t elapsed_us(Clock::time_point start) {
    return std::chrono::duration_cast<std::chrono::microseconds>(Clock::now() - start).count();
}

enum class Kind { Device, Context, Swap, Buffer, Texture, Target, Depth, Resource, Vertex, Pixel, Layout, Sampler, Blend };
struct Object { IUnknown* native; Kind kind; unsigned refs; };
struct Scene {
    void* layer{};
    void* metal{};
    void* presentation{};
    SceneStats* stats{};
    Clock::time_point started{};
    gaddr hwnd{};
    std::map<gaddr, Object> objects;
    std::map<Kind, gaddr> tables;
    std::map<gaddr, gaddr> maps;
};
Scene scene;

const char* kind_name(Kind kind) {
    constexpr const char* names[] = {"ID3D11Device", "ID3D11DeviceContext", "IDXGISwapChain",
        "ID3D11Buffer", "ID3D11Texture2D", "ID3D11RenderTargetView", "ID3D11DepthStencilView",
        "ID3D11ShaderResourceView", "ID3D11VertexShader", "ID3D11PixelShader",
        "ID3D11InputLayout", "ID3D11SamplerState", "ID3D11BlendState"};
    return names[static_cast<unsigned>(kind)];
}

bool accessible(gaddr address, size_t size, Prot permission) {
    const auto& memory = g_proc->mem;
    if (!address || !size || address >= memory.size() || size > memory.size() - address) return false;
    const auto last = address + size - 1;
    constexpr gaddr page = GuestMemory::kPageSize;
    for (gaddr at = address & ~(page - 1); at <= last; at += page)
        if (!(unsigned(memory.QueryProt(at)) & unsigned(permission))) return false;
    return true;
}

uint8_t* checked(gaddr address, size_t size, Prot permission = Prot::R) {
    if (!accessible(address, size, permission))
        FatalF("graphics guest buffer %llx + %zu is inaccessible", (unsigned long long)address, size);
    return GPtr(address);
}

template<class T> T read(gaddr address) {
    T value;
    std::memcpy(&value, checked(address, sizeof value), sizeof value);
    return value;
}

template<class T> void write(gaddr address, const T& value) {
    std::memcpy(checked(address, sizeof value, Prot::W), &value, sizeof value);
}

std::string semantic(gaddr address) {
    std::string name;
    for (unsigned index = 0; index != 64; ++index) {
        const char ch = read<char>(address + index);
        if (!ch) return name;
        name.push_back(ch);
    }
    FatalF("graphics input semantic is unterminated");
}

Object& object(gaddr address) {
    const auto found = scene.objects.find(address);
    if (found == scene.objects.end()) FatalF("unknown graphics COM object %llx", (unsigned long long)address);
    return found->second;
}

template<class T> T* get(gaddr address, Kind kind) {
    auto& value = object(address);
    if (value.kind != kind) FatalF("graphics COM object is %s, expected %s", kind_name(value.kind), kind_name(kind));
    return static_cast<T*>(value.native);
}

GUID kind_iid(Kind kind) {
    switch (kind) {
    case Kind::Device: return __uuidof(ID3D11Device);
    case Kind::Context: return __uuidof(ID3D11DeviceContext);
    case Kind::Swap: return __uuidof(IDXGISwapChain);
    case Kind::Buffer: return __uuidof(ID3D11Buffer);
    case Kind::Texture: return __uuidof(ID3D11Texture2D);
    case Kind::Target: return __uuidof(ID3D11RenderTargetView);
    case Kind::Depth: return __uuidof(ID3D11DepthStencilView);
    case Kind::Resource: return __uuidof(ID3D11ShaderResourceView);
    case Kind::Vertex: return __uuidof(ID3D11VertexShader);
    case Kind::Pixel: return __uuidof(ID3D11PixelShader);
    case Kind::Layout: return __uuidof(ID3D11InputLayout);
    case Kind::Sampler: return __uuidof(ID3D11SamplerState);
    case Kind::Blend: return __uuidof(ID3D11BlendState);
    }
    FatalF("unknown graphics COM interface type");
}

constexpr const char* hle_module = "pocketscene.dll";
struct Slot { unsigned index; const char* name; };
gaddr table_for(Kind kind) {
    if (const auto known = scene.tables.find(kind); known != scene.tables.end()) return known->second;
    constexpr Slot device[] = {{3,"CreateBuffer"},{5,"CreateTexture2D"},{7,"CreateShaderResourceView"},
        {9,"CreateRenderTargetView"},{10,"CreateDepthStencilView"},{11,"CreateInputLayout"},
        {12,"CreateVertexShader"},{15,"CreatePixelShader"},{20,"CreateBlendState"},{23,"CreateSamplerState"}};
    constexpr Slot context[] = {{7,"VSSetConstantBuffers"},{8,"PSSetShaderResources"},{9,"PSSetShader"},
        {10,"PSSetSamplers"},{11,"VSSetShader"},{12,"DrawIndexed"},{14,"Map"},{15,"Unmap"},
        {16,"PSSetConstantBuffers"},{17,"IASetInputLayout"},{18,"IASetVertexBuffers"},{19,"IASetIndexBuffer"},
        {24,"IASetPrimitiveTopology"},{33,"OMSetRenderTargets"},{35,"OMSetBlendState"},{44,"RSSetViewports"},
        {47,"CopyResource"},{48,"UpdateSubresource"},{50,"ClearRenderTargetView"},
        {53,"ClearDepthStencilView"},{110,"ClearState"}};
    constexpr Slot swap[] = {{8,"Present"},{9,"GetBuffer"}};
    const unsigned size = kind == Kind::Context ? 115 : kind == Kind::Device ? 43 : kind == Kind::Swap ? 18 : 16;
    const gaddr table = HeapAllocProcess(size * 8, false);
    if (!table) FatalF("cannot allocate a guest graphics vtable");
    for (unsigned slot = 0; slot < size; ++slot) {
        const auto method = std::string(kind_name(kind)) + " slot " + std::to_string(slot);
        Wr64(table + slot * 8, hle::ThunkFor(hle_module, method));
    }
    Wr64(table, hle::ThunkFor(hle_module, "QueryInterface"));
    Wr64(table + 8, hle::ThunkFor(hle_module, "AddRef"));
    Wr64(table + 16, hle::ThunkFor(hle_module, "Release"));
    const auto install = [&](const auto& slots) {
        for (auto entry : slots) Wr64(table + entry.index * 8, hle::ThunkFor(hle_module, entry.name));
    };
    if (kind == Kind::Device) install(device);
    if (kind == Kind::Context) install(context);
    if (kind == Kind::Swap) install(swap);
    scene.tables.emplace(kind, table);
    return table;
}

gaddr adopt(IUnknown* native, Kind kind) {
    if (!native) FatalF("DXMT returned a null %s", kind_name(kind));
    for (auto& [handle, value] : scene.objects) {
        if (value.native == native && value.kind == kind) {
            ++value.refs;
            native->Release();
            return handle;
        }
    }
    const auto table = table_for(kind);
    const auto handle = HeapAllocProcess(8, false);
    if (!handle) {
        native->Release();
        FatalF("cannot allocate a guest graphics COM object");
    }
    Wr64(handle, table);
    scene.objects.emplace(handle, Object{native, kind, 1});
    return handle;
}

template<class T, class Create>
uint32_t create(gaddr output, Kind kind, Create call, bool shader = false) {
    if (!accessible(output, 8, Prot::W)) return E_POINTER;
    Wr64(output, 0);
    T* native = nullptr;
    const auto started = shader ? Clock::now() : Clock::time_point{};
    const HRESULT result = call(&native);
    if (shader) scene.stats->shader_us += elapsed_us(started);
    if (FAILED(result)) {
        scene.stats->last_hresult = uint32_t(result);
        StaticProcessLog("PL_GFX HRESULT %s %08x\n", kind_name(kind), uint32_t(result));
        if (native) native->Release();
        return result;
    }
    Wr64(output, adopt(native, kind));
    if (shader) ++scene.stats->shaders;
    else ++scene.stats->resources;
    return result;
}

template<class T> T* single(gaddr array, unsigned count, Kind kind) {
    if (count != 1) FatalF("graphics scene expects one binding for %s", kind_name(kind));
    const auto handle = read<gaddr>(array);
    return handle ? get<T>(handle, kind) : nullptr;
}

#define DEVICE() get<ID3D11Device>(Arg(c, 0), Kind::Device)
#define CONTEXT() get<ID3D11DeviceContext>(Arg(c, 0), Kind::Context)
#define SWAP() get<IDXGISwapChain>(Arg(c, 0), Kind::Swap)
#define METHOD(name) HLE64("pocketscene.dll", name, kCdecl)

}  // namespace

void PrepareSceneSurface(void* layer, void* metal, SceneStats& stats) {
    scene.layer = layer;
    scene.metal = metal;
    scene.stats = &stats;
    scene.started = Clock::now();
}

bool AttachSceneWindow(gaddr hwnd) {
    if (!scene.layer || !scene.metal || !scene.stats || scene.hwnd || !hwnd) return false;
    scene.hwnd = hwnd;
    scene.stats->bound = true;
    return true;
}

void DetachSceneWindow(gaddr hwnd) {
    if (scene.hwnd == hwnd) scene.hwnd = 0;
}

uint32_t OpenSceneDevice(gaddr hwnd, unsigned width, unsigned height, gaddr swap_out, gaddr device_out, gaddr context_out) {
    if (!accessible(swap_out, 8, Prot::W) || !accessible(device_out, 8, Prot::W) ||
        !accessible(context_out, 8, Prot::W)) return E_POINTER;
    Wr64(swap_out, 0);
    Wr64(device_out, 0);
    Wr64(context_out, 0);
    if (SceneStopRequested()) return DXGI_ERROR_ACCESS_LOST;
    if (!scene.hwnd || scene.hwnd != hwnd || scene.presentation) return E_INVALIDARG;
    scene.presentation = PocketDXGICreatePresentation(scene.layer, scene.metal, width, height);
    if (!scene.presentation) return E_FAIL;
    void *native_device, *native_context, *native_swap;
    const auto result = PocketDXGIOpenGuestPresentation(scene.presentation, &native_device, &native_context, &native_swap);
    if (FAILED(HRESULT(result))) {
        scene.stats->last_hresult = result;
        const auto snapshot = PocketDXGIPresentationSnapshot(scene.presentation);
        StaticProcessLog("PL_GFX HRESULT %s %08x\n", snapshot.stage, result);
        return result;
    }
    Wr64(swap_out, adopt(static_cast<IDXGISwapChain*>(native_swap), Kind::Swap));
    Wr64(device_out, adopt(static_cast<ID3D11Device*>(native_device), Kind::Device));
    Wr64(context_out, adopt(static_cast<ID3D11DeviceContext*>(native_context), Kind::Context));
    scene.stats->device_created = true;
    StaticProcessLog("PL_GFX DXMT device and swap chain created\n");
    return result;
}

void FinishSceneSurface() {
    for (const auto& [handle, guest] : scene.maps) HeapFreeProcess(guest);
    if (scene.presentation) {
        PocketDXGIPresentationDrain(scene.presentation);
        scene.stats->metal_bytes = PocketDXGIPresentationMetalBytes(scene.presentation);
        scene.stats->peak_metal_bytes = std::max(scene.stats->peak_metal_bytes.load(), scene.stats->metal_bytes.load());
    }
    if (scene.stats) scene.stats->forced_releases = unsigned(scene.objects.size());
    for (const auto& [handle, value] : scene.objects) {
        value.native->Release();
        HeapFreeProcess(handle);
    }
    for (const auto& [kind, table] : scene.tables) HeapFreeProcess(table);
    PocketDXGIDestroyPresentation(scene.presentation);
    scene = {};
}

bool SceneStopRequested() { return scene.stats && scene.stats->stop; }

namespace hle {

METHOD(QueryInterface) {
    const gaddr handle = Arg(c, 0), output = Arg(c, 2);
    if (!accessible(output, 8, Prot::W)) return uint32_t(E_POINTER);
    Wr64(output, 0);
    if (!accessible(Arg(c, 1), sizeof(GUID), Prot::R)) return uint32_t(E_POINTER);
    auto& value = object(handle);
    const auto iid = read<GUID>(Arg(c, 1));
    if (iid != __uuidof(IUnknown) && iid != kind_iid(value.kind)) return uint32_t(E_NOINTERFACE);
    ++value.refs;
    Wr64(output, handle);
    return S_OK;
}

METHOD(AddRef) { return ++object(Arg(c, 0)).refs; }
METHOD(Release) {
    const gaddr handle = Arg(c, 0);
    auto& value = object(handle);
    if (value.refs > 1) return --value.refs;
    if (scene.maps.contains(handle)) FatalF("graphics resource released while mapped");
    value.native->Release();
    scene.objects.erase(handle);
    HeapFreeProcess(handle);
    ++scene.stats->released;
    return 0;
}

METHOD(GetBuffer) {
    const auto output = Arg(c, 3);
    if (!accessible(output, 8, Prot::W)) return uint32_t(E_POINTER);
    Wr64(output, 0);
    if (!accessible(Arg(c, 2), sizeof(GUID), Prot::R)) return uint32_t(E_POINTER);
    if (read<GUID>(Arg(c, 2)) != __uuidof(ID3D11Texture2D)) return uint32_t(E_NOINTERFACE);
    return create<ID3D11Texture2D>(output, Kind::Texture, [&](auto** out) {
        return SWAP()->GetBuffer(UINT(Arg(c, 1)), IID_PPV_ARGS(out));
    });
}

METHOD(Present) {
    if (SceneStopRequested() && !scene.stats->cooperative_stop) return uint32_t(DXGI_ERROR_ACCESS_LOST);
    const HRESULT hr = SWAP()->Present(UINT(Arg(c, 1)), UINT(Arg(c, 2)));
    if (hr == S_OK) {
        if (scene.stats->cooperative_stop) SceneInputPresented();
        ++scene.stats->presents;
        if (scene.stats->presents == 1) {
            scene.stats->first_present_us = elapsed_us(scene.started);
            StaticProcessLog("PL_GFX first Present accepted\n");
        }
        if (scene.stats->presents == 1 || scene.stats->presents % 60 == 0)
            scene.stats->peak_metal_bytes = std::max(scene.stats->peak_metal_bytes.load(), PocketDXGIPresentationMetalBytes(scene.presentation));
    } else if (FAILED(hr)) {
        scene.stats->last_hresult = uint32_t(hr);
    }
    return uint32_t(hr);
}

METHOD(CreateBuffer) {
    const auto desc = read<D3D11_BUFFER_DESC>(Arg(c, 1));
    if (!desc.ByteWidth || desc.ByteWidth > 16u * 1024 * 1024) return uint32_t(E_INVALIDARG);
    D3D11_SUBRESOURCE_DATA data{};
    if (Arg(c, 2)) {
        data = read<D3D11_SUBRESOURCE_DATA>(Arg(c, 2));
        data.pSysMem = checked(reinterpret_cast<uintptr_t>(data.pSysMem), desc.ByteWidth);
    }
    return create<ID3D11Buffer>(Arg(c, 3), Kind::Buffer, [&](auto** out) {
        return DEVICE()->CreateBuffer(&desc, Arg(c, 2) ? &data : nullptr, out);
    });
}

METHOD(CreateTexture2D) {
    const auto desc = read<D3D11_TEXTURE2D_DESC>(Arg(c, 1));
    if (!desc.Width || !desc.Height || desc.Width > 4096 || desc.Height > 4096 ||
        desc.MipLevels != 1 || desc.ArraySize != 1 || desc.SampleDesc.Count != 1) return uint32_t(E_INVALIDARG);
    D3D11_SUBRESOURCE_DATA data{};
    if (Arg(c, 2)) {
        data = read<D3D11_SUBRESOURCE_DATA>(Arg(c, 2));
        if (desc.Format != DXGI_FORMAT_R8G8B8A8_UNORM || data.SysMemPitch < desc.Width * 4 ||
            data.SysMemPitch > 16384) return uint32_t(E_INVALIDARG);
        const size_t bytes = size_t(data.SysMemPitch) * (desc.Height - 1) + desc.Width * 4;
        data.pSysMem = checked(reinterpret_cast<uintptr_t>(data.pSysMem), bytes);
    }
    return create<ID3D11Texture2D>(Arg(c, 3), Kind::Texture, [&](auto** out) {
        return DEVICE()->CreateTexture2D(&desc, Arg(c, 2) ? &data : nullptr, out);
    });
}

#define VIEW(method, view, kind) \
METHOD(method) { \
    if (Arg(c, 2)) return uint32_t(E_INVALIDARG); \
    return create<view>(Arg(c, 3), Kind::kind, [&](auto** out) { \
        return DEVICE()->method(get<ID3D11Texture2D>(Arg(c, 1), Kind::Texture), nullptr, out); \
    }); \
}
VIEW(CreateRenderTargetView, ID3D11RenderTargetView, Target)
VIEW(CreateDepthStencilView, ID3D11DepthStencilView, Depth)
VIEW(CreateShaderResourceView, ID3D11ShaderResourceView, Resource)
#undef VIEW

#define SHADER(method, type, kind) \
METHOD(method) { \
    const auto length = Arg(c, 2); \
    if (length < 32 || length > 1024 * 1024 || Arg(c, 3)) return uint32_t(E_INVALIDARG); \
    const auto* data = checked(Arg(c, 1), length); \
    if (std::memcmp(data, "DXBC", 4) || read<uint32_t>(Arg(c, 1) + 24) != length) return uint32_t(E_INVALIDARG); \
    return create<type>(Arg(c, 4), Kind::kind, [&](auto** out) { \
        return DEVICE()->method(data, length, nullptr, out); \
    }, true); \
}
SHADER(CreateVertexShader, ID3D11VertexShader, Vertex)
SHADER(CreatePixelShader, ID3D11PixelShader, Pixel)
#undef SHADER

METHOD(CreateInputLayout) {
    const auto count = Arg(c, 2), length = Arg(c, 4);
    if (!count || count > 16 || length < 32 || length > 1024 * 1024) return uint32_t(E_INVALIDARG);
    std::array<D3D11_INPUT_ELEMENT_DESC, 16> elements;
    std::array<std::string, 16> names;
    std::memcpy(elements.data(), checked(Arg(c, 1), count * sizeof(elements[0])),
                count * sizeof(elements[0]));
    for (unsigned i = 0; i < count; ++i) {
        names[i] = semantic(reinterpret_cast<uintptr_t>(elements[i].SemanticName));
        elements[i].SemanticName = names[i].c_str();
    }
    const auto* data = checked(Arg(c, 3), length);
    return create<ID3D11InputLayout>(Arg(c, 5), Kind::Layout, [&](auto** out) {
        return DEVICE()->CreateInputLayout(elements.data(), UINT(count), data, length, out);
    });
}

#define STATE(method, type, desc_type, kind) \
METHOD(method) { \
    const auto desc = read<desc_type>(Arg(c, 1)); \
    return create<type>(Arg(c, 2), Kind::kind, [&](auto** out) { return DEVICE()->method(&desc, out); }); \
}
STATE(CreateBlendState, ID3D11BlendState, D3D11_BLEND_DESC, Blend)
STATE(CreateSamplerState, ID3D11SamplerState, D3D11_SAMPLER_DESC, Sampler)
#undef STATE

#define BIND(method, type, kind) \
METHOD(method) { \
    auto* value = single<type>(Arg(c, 3), unsigned(Arg(c, 2)), Kind::kind); \
    CONTEXT()->method(UINT(Arg(c, 1)), 1, &value); \
    return 0; \
}
BIND(VSSetConstantBuffers, ID3D11Buffer, Buffer)
BIND(PSSetConstantBuffers, ID3D11Buffer, Buffer)
BIND(PSSetShaderResources, ID3D11ShaderResourceView, Resource)
BIND(PSSetSamplers, ID3D11SamplerState, Sampler)
#undef BIND

#define BIND_SHADER(method, type, kind) \
METHOD(method) { \
    if (Arg(c, 2) || Arg(c, 3)) FatalF("graphics scene does not support shader class instances"); \
    CONTEXT()->method(get<type>(Arg(c, 1), Kind::kind), nullptr, 0); \
    return 0; \
}
BIND_SHADER(VSSetShader, ID3D11VertexShader, Vertex)
BIND_SHADER(PSSetShader, ID3D11PixelShader, Pixel)
#undef BIND_SHADER

METHOD(IASetInputLayout) {
    CONTEXT()->IASetInputLayout(get<ID3D11InputLayout>(Arg(c, 1), Kind::Layout));
    return 0;
}
METHOD(IASetVertexBuffers) {
    auto* buffer = single<ID3D11Buffer>(Arg(c, 3), unsigned(Arg(c, 2)), Kind::Buffer);
    const UINT stride = read<uint32_t>(Arg(c, 4)), offset = read<uint32_t>(Arg(c, 5));
    CONTEXT()->IASetVertexBuffers(UINT(Arg(c, 1)), 1, &buffer, &stride, &offset);
    return 0;
}
METHOD(IASetIndexBuffer) {
    CONTEXT()->IASetIndexBuffer(get<ID3D11Buffer>(Arg(c, 1), Kind::Buffer), DXGI_FORMAT(Arg(c, 2)), UINT(Arg(c, 3)));
    return 0;
}
METHOD(IASetPrimitiveTopology) {
    CONTEXT()->IASetPrimitiveTopology(D3D11_PRIMITIVE_TOPOLOGY(Arg(c, 1)));
    return 0;
}
METHOD(OMSetRenderTargets) {
    auto* target = single<ID3D11RenderTargetView>(Arg(c, 2), unsigned(Arg(c, 1)), Kind::Target);
    auto* depth = Arg(c, 3) ? get<ID3D11DepthStencilView>(Arg(c, 3), Kind::Depth) : nullptr;
    CONTEXT()->OMSetRenderTargets(1, &target, depth);
    return 0;
}
METHOD(OMSetBlendState) {
    std::array<float, 4> factor{};
    if (Arg(c, 2)) factor = read<std::array<float, 4>>(Arg(c, 2));
    CONTEXT()->OMSetBlendState(get<ID3D11BlendState>(Arg(c, 1), Kind::Blend),
                               Arg(c, 2) ? factor.data() : nullptr, UINT(Arg(c, 3)));
    return 0;
}
METHOD(RSSetViewports) {
    if (Arg(c, 1) != 1) FatalF("graphics scene expects one viewport");
    const auto viewport = read<D3D11_VIEWPORT>(Arg(c, 2));
    CONTEXT()->RSSetViewports(1, &viewport);
    return 0;
}
METHOD(ClearRenderTargetView) {
    const auto color = read<std::array<float, 4>>(Arg(c, 2));
    CONTEXT()->ClearRenderTargetView(get<ID3D11RenderTargetView>(Arg(c, 1), Kind::Target), color.data());
    ++scene.stats->clears;
    return 0;
}
METHOD(ClearDepthStencilView) {
    CONTEXT()->ClearDepthStencilView(get<ID3D11DepthStencilView>(Arg(c, 1), Kind::Depth),
                                     UINT(Arg(c, 2)), ArgF(c, 3), UINT8(Arg(c, 4)));
    return 0;
}
METHOD(UpdateSubresource) {
    if (Arg(c, 2) || Arg(c, 3)) FatalF("graphics scene expects a whole constant buffer update");
    auto* buffer = get<ID3D11Buffer>(Arg(c, 1), Kind::Buffer);
    D3D11_BUFFER_DESC desc{};
    buffer->GetDesc(&desc);
    CONTEXT()->UpdateSubresource(buffer, 0, nullptr, checked(Arg(c, 4), desc.ByteWidth), 0, 0);
    return 0;
}
METHOD(DrawIndexed) {
    CONTEXT()->DrawIndexed(UINT(Arg(c, 1)), UINT(Arg(c, 2)), INT(Arg(c, 3)));
    ++scene.stats->draws;
    return 0;
}
METHOD(CopyResource) {
    CONTEXT()->CopyResource(get<ID3D11Texture2D>(Arg(c, 1), Kind::Texture),
                            get<ID3D11Texture2D>(Arg(c, 2), Kind::Texture));
    return 0;
}
METHOD(Map) {
    const auto handle = Arg(c, 1);
    const auto output = Arg(c, 5);
    if (Arg(c, 2) || Arg(c, 3) != D3D11_MAP_READ || Arg(c, 4) ||
        !accessible(output, 16, Prot::W) || scene.maps.contains(handle)) return uint32_t(E_INVALIDARG);
    auto* texture = get<ID3D11Texture2D>(handle, Kind::Texture);
    auto* context = CONTEXT();
    D3D11_TEXTURE2D_DESC desc{};
    texture->GetDesc(&desc);
    D3D11_MAPPED_SUBRESOURCE mapped{};
    const HRESULT hr = context->Map(texture, 0, D3D11_MAP_READ, 0, &mapped);
    if (FAILED(hr)) return uint32_t(hr);
    const uint64_t size = uint64_t(mapped.RowPitch) * desc.Height;
    if (!mapped.pData || !size || size > 64u * 1024 * 1024) {
        context->Unmap(texture, 0);
        return uint32_t(E_FAIL);
    }
    const auto guest = HeapAllocProcess(size, false);
    if (!guest) {
        context->Unmap(texture, 0);
        return uint32_t(E_OUTOFMEMORY);
    }
    std::memcpy(GPtr(guest), mapped.pData, size);
    context->Unmap(texture, 0);
    scene.maps.emplace(handle, guest);
    write<uint64_t>(output, guest);
    write<uint32_t>(output + 8, mapped.RowPitch);
    write<uint32_t>(output + 12, mapped.DepthPitch);
    return S_OK;
}
METHOD(Unmap) {
    const auto match = scene.maps.find(Arg(c, 1));
    if (Arg(c, 2) || match == scene.maps.end()) FatalF("graphics scene Unmap has no matching Map");
    HeapFreeProcess(match->second);
    scene.maps.erase(match);
    return 0;
}
METHOD(ClearState) { CONTEXT()->ClearState(); return 0; }

}  // namespace hle
}  // namespace recomp
