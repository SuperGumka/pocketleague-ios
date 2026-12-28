#include "runtime/hle/hle.h"
#include "runtime/hle/kernel32_state.h"
#include "runtime/log.h"
#if defined(POCKET_SCENE_DXMT)
#include "scene_dxmt.h"
#endif

#include <string>

namespace recomp::hle {
namespace {

constexpr uint32_t wm_create = 0x0001, wm_destroy = 0x0002;
constexpr uint32_t wm_nc_create = 0x0081, wm_nc_destroy = 0x0082;
constexpr uint32_t invalid_parameter = 87, invalid_window = 1400;
constexpr uint32_t missing_class = 1407, class_exists = 1410;
constexpr gaddr class_atom = 0xc001;

struct SceneWindow {
    std::u16string class_name;
    gaddr procedure = 0;
    gaddr instance = 0;
    gaddr handle = 0;
    bool visible = false;
};

SceneWindow window;

bool readable(gaddr start, size_t size) {
    const auto& memory = g_proc->mem;
    return start && start < memory.size() && size <= memory.size() - start &&
           memory.IsCommitted(start) && memory.IsCommitted(start + size - 1);
}

std::u16string class_name_at(gaddr address) {
    std::u16string name;
    if (address < 0x10000) return name;
    for (unsigned i = 0; i != 256; ++i) {
        if (!readable(address + i * 2, 2)) return {};
        const char16_t ch = Rd16(address + i * 2);
        if (!ch) return name;
        name.push_back(ch);
    }
    return {};
}

struct GuestAllocation {
    gaddr address = 0;
    ~GuestAllocation() { if (address) HeapFreeProcess(address); }
};

bool destroy(Ctx& c, gaddr handle) {
    if (!window.handle || handle != window.handle) {
        SetLastError(invalid_window);
        return false;
    }
    CallGuest(c, window.procedure, {handle, wm_destroy, 0, 0});
    CallGuest(c, window.procedure, {handle, wm_nc_destroy, 0, 0});
#if defined(POCKET_SCENE_DXMT)
    DetachSceneWindow(handle);
#endif
    window.handle = 0;
    window.visible = false;
    HeapFreeProcess(handle);
    return true;
}

}  // namespace

HLE64("user32.dll", RegisterClassW, 1) {
    const gaddr descriptor = Arg(c, 0);
    if (!readable(descriptor, 72)) {
        SetLastError(invalid_parameter);
        return 0;
    }
    const auto name = class_name_at(Rd64(descriptor + 64));
    const gaddr procedure = Rd64(descriptor + 8);
    const gaddr instance = Rd64(descriptor + 24);
    if (name.empty() || !HasLinkedTarget(procedure)) {
        SetLastError(invalid_parameter);
        return 0;
    }
    if (window.procedure) {
        if (window.class_name != name || window.instance != instance)
            FatalF("graphics scene supports one window class");
        SetLastError(class_exists);
        return 0;
    }
    if (Rd32(descriptor + 16) || Rd32(descriptor + 20) || Rd64(descriptor + 56))
        FatalF("graphics scene does not support extra window storage or a class menu");
    window.class_name = name;
    window.procedure = procedure;
    window.instance = instance;
    StaticProcessLog("PL_WINDOW class_registered %llx\n", (unsigned long long)procedure);
    return class_atom;
}

HLE64("user32.dll", CreateWindowExW, 12) {
    if (!window.procedure || Arg(c, 10) != window.instance ||
        (Arg(c, 1) != class_atom && class_name_at(Arg(c, 1)) != window.class_name)) {
        SetLastError(missing_class);
        return 0;
    }
    if (window.handle || Arg(c, 8) || Arg(c, 9))
        FatalF("graphics scene supports one top-level window without a menu");
    GuestAllocation handle{HeapAllocProcess(8, true)}, info{HeapAllocProcess(80, true)};
    if (!handle.address || !info.address) {
        SetLastError(8);
        return 0;
    }
    Wr64(info.address, Arg(c, 11));       // CREATESTRUCTW.lpCreateParams
    Wr64(info.address + 8, window.instance);
    Wr32(info.address + 32, Arg(c, 7));   // cy
    Wr32(info.address + 36, Arg(c, 6));   // cx
    Wr32(info.address + 40, Arg(c, 5));   // y
    Wr32(info.address + 44, Arg(c, 4));   // x
    Wr32(info.address + 48, Arg(c, 3));   // style
    Wr64(info.address + 56, Arg(c, 2));   // lpszName
    Wr64(info.address + 64, Arg(c, 1));   // lpszClass
    Wr32(info.address + 72, Arg(c, 0));   // dwExStyle
    if (!CallGuest(c, window.procedure, {handle.address, wm_nc_create, 0, info.address})) return 0;
    if (uint32_t(CallGuest(c, window.procedure, {handle.address, wm_create, 0, info.address})) == UINT32_MAX) {
        CallGuest(c, window.procedure, {handle.address, wm_nc_destroy, 0, 0});
        return 0;
    }
#if defined(POCKET_SCENE_DXMT)
    if (!AttachSceneWindow(handle.address)) {
        CallGuest(c, window.procedure, {handle.address, wm_destroy, 0, 0});
        CallGuest(c, window.procedure, {handle.address, wm_nc_destroy, 0, 0});
        SetLastError(invalid_window);
        return 0;
    }
#endif
    window.handle = handle.address;
    handle.address = 0;
    StaticProcessLog("PL_WINDOW created %llx\n", (unsigned long long)window.handle);
    return window.handle;
}

HLE64("user32.dll", DefWindowProcW, 4) {
    switch (uint32_t(Arg(c, 1))) {
    case wm_nc_create: return 1;
    case wm_create:
    case wm_destroy:
    case wm_nc_destroy: return 0;
    default: FatalF("graphics scene has no default window handler for message %x", uint32_t(Arg(c, 1)));
    }
}

HLE64("user32.dll", ShowWindow, 2) {
    if (!window.handle || Arg(c, 0) != window.handle) return 0;
    const bool was_visible = window.visible;
    window.visible = Arg(c, 1) != 0;
    return was_visible;
}

HLE64("user32.dll", DestroyWindow, 1) {
    return destroy(c, Arg(c, 0));
}

HLE64("d3d11.dll", D3D11CreateDeviceAndSwapChain, 12) {
    constexpr uint32_t invalid_argument = 0x80070057u;
    constexpr uint32_t sdk_version = 7;
    constexpr uint32_t hardware = 1, warp = 5, bgra8_unorm = 87, flip_discard = 4;
    constexpr uint32_t render_target_output = 0x20;
    const gaddr descriptor = Arg(c, 7);
    const gaddr swap_out = Arg(c, 8), device_out = Arg(c, 9), context_out = Arg(c, 11);
    const uint32_t driver = Arg(c, 1);
    if (!readable(descriptor, 72) || !readable(swap_out, 8) ||
        !readable(device_out, 8) || !readable(context_out, 8) ||
        uint32_t(Arg(c, 6)) != sdk_version)
        return invalid_argument;

    const uint32_t width = Rd32(descriptor), height = Rd32(descriptor + 4);
    const uint32_t format = Rd32(descriptor + 16), buffer_count = Rd32(descriptor + 40);
    const gaddr hwnd = Rd64(descriptor + 48);
    if (!window.handle || hwnd != window.handle || !width || !height || width > 4096 || height > 4096)
        return invalid_argument;
    if (Arg(c, 0) || Arg(c, 2) || Arg(c, 3) || Arg(c, 4) || Arg(c, 5) || Arg(c, 10) ||
        (driver != hardware && driver != warp) || format != bgra8_unorm || buffer_count != 2 ||
        Rd32(descriptor + 8) != 0 || Rd32(descriptor + 12) != 0 ||
        Rd32(descriptor + 20) != 0 || Rd32(descriptor + 24) != 0 ||
        Rd32(descriptor + 28) != 1 || Rd32(descriptor + 32) != 0 ||
        Rd32(descriptor + 36) != render_target_output || Rd32(descriptor + 56) != 1 ||
        Rd32(descriptor + 60) != flip_discard || Rd32(descriptor + 64) != 0)
        FatalF("graphics scene requested an unsupported D3D11 device or DXGI swap chain");

    StaticProcessLog("PL_D3D11 request %u %u %u %u %u\n", width, height, format, buffer_count, driver);
#if defined(POCKET_SCENE_DXMT)
    if (driver != hardware || width != 640 || height != 360) return invalid_argument;
    return OpenSceneDevice(hwnd, width, height, swap_out, device_out, context_out);
#else
    FatalF("d3d11.dll!D3D11CreateDeviceAndSwapChain needs a bound DXMT surface");
#endif
}

}  // namespace recomp::hle
