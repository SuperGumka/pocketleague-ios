#!/usr/bin/env bash
set -euo pipefail

root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$root"
madeira="$root/out/dxmt-ios/Madeira"
madeira_rev=34a2c9c2a8f7b9a4b19b4cd5fa70ac84d80fa9c8
dxmt_rev=894091fc2525a7f3efb711a8f49a7ba0529c0d03

if [[ ! -d "$madeira/.git" ]]; then
    git init -q "$madeira"
    git -C "$madeira" fetch -q --depth 1 https://github.com/willfaust/Madeira.git "$madeira_rev"
    git -C "$madeira" checkout -q --detach FETCH_HEAD
fi
[[ $(git -C "$madeira" rev-parse HEAD) == "$madeira_rev" ]]
git -C "$madeira" submodule update --init --depth 1 dxmt
[[ $(git -C "$madeira/dxmt" rev-parse HEAD) == "$dxmt_rev" ]]
git -C "$madeira/dxmt" submodule update --init --depth 1 include/native/directx external/nvapi

echo "Madeira $madeira_rev, DXMT $dxmt_rev"
case "${1:-all}" in
    fetch)
        exit 0
        ;;
    llvm)
        exec bash "$madeira/tools/build/build-llvm-ios.sh"
        ;;
    backend)
        export MADEIRA_ALLOW_NO_D3D12=1
        exec bash "$madeira/tools/build/build-dxmt-ios.sh"
        ;;
    all|frontend)
        ;;
    *)
        echo "Usage: bash scripts/build_dxmt_ios.sh [fetch|frontend|llvm|backend|all]" >&2
        exit 2
        ;;
esac

src="$madeira/dxmt/src"
headers="$madeira/dxmt/include"
obj="$root/out/dxmt-ios/frontend"
mkdir -p "$obj"
sdk=$(xcrun --sdk iphoneos --show-sdk-path)
# The native KMT implementation rejects opening an NT handle by name.
# Keep the Windows handle cleanup call in the platform where it is declared.
python3 - "$src/d3d11" <<'PY'
from pathlib import Path
import sys

root = Path(sys.argv[1])

def patch(filename, old, new):
    path = root / filename
    source = path.read_text(encoding="utf-8")
    if new not in source:
        if source.count(old) != 1:
            raise SystemExit(f"Unexpected source in pinned DXMT file {filename}")
        path.write_text(source.replace(old, new), encoding="utf-8")

def guard(filename, source, condition):
    patch(filename, source, f"#if {condition}\n{source}\n#endif")

cleanup = "  CloseHandle(openFromName.hNtHandle);"
patch("d3d11_texture_device.cpp", cleanup, f"#ifdef _WIN32\n{cleanup}\n#endif")
fence = "                                                 HANDLE Event) final {"
patch("d3d11_fence.cpp", fence, fence + """
#ifndef _WIN32
    if (Event)
      return E_NOTIMPL;
    return event.waitUntilSignaledValue(Value, ~0ull) ? S_OK : E_FAIL;
#else""")
signal = "    MTLSharedEvent_setWin32EventAtValue(event.handle, shared_event_listener, Event, Value);\n    return S_OK;"
patch("d3d11_fence.cpp", signal, signal + "\n#endif")

# The direct native iOS fixture has a layer and no executable-specific
# settings, desktop DXGI parent, or Win32 waitable semaphore.
swap = "d3d11_swapchain.cpp"
guard(swap, '''  static const bool on =
      env::getEnvVar("MADEIRA_ROTTR_BACKBUFFER") == "1" && !_stricmp(env::getExeName().c_str(), "ROTTR.exe");
  return on;''', "!DXMT_NATIVE")
patch(swap, "bool RottrOn() {", "bool RottrOn() {\n#if DXMT_NATIVE\n  return false;\n#endif")
guard(swap, """    present_semaphore_ = CreateSemaphore(nullptr, frame_latency,
                                         DXGI_MAX_SWAP_CHAIN_BUFFERS, nullptr);""", "!DXMT_NATIVE")
patch(swap, "  HANDLE present_semaphore_;", "  HANDLE present_semaphore_ = nullptr;")
patch(swap, "      abort();", "      initial = E_FAIL;\n      return;")
patch(swap, "    WMT::ReleaseMetalView(native_view_);",
      "    if (native_view_) WMT::ReleaseMetalView(native_view_);")
guard(swap, "    CloseHandle(present_semaphore_);", "!DXMT_NATIVE")
patch(swap, "    return factory_->QueryInterface(riid, parent);",
      "    if (!parent) return E_POINTER;\n    *parent = nullptr;\n"
      "    return factory_.ptr() ? factory_->QueryInterface(riid, parent) : E_NOINTERFACE;")
patch(swap, "      if (report)\n        return;",
      "      if (report || !pFactory)\n        return;")
path = root / swap
source = path.read_text(encoding="utf-8")
release = "        ReleaseSemaphore(present_semaphore_, 1, nullptr);"
guarded = f"#if !DXMT_NATIVE\n{release}\n#endif"
if source.count(guarded) != 2:
    if source.count(release) != 2:
        raise SystemExit("Unexpected present semaphore calls")
    path.write_text(source.replace(release, guarded), encoding="utf-8")
guard(swap, """    if (max_latency > frame_latency) {
      ReleaseSemaphore(present_semaphore_, max_latency - frame_latency,
                       nullptr);
    }""", "!DXMT_NATIVE")
patch(swap, "  HANDLE STDMETHODCALLTYPE GetFrameLatencyWaitableObject() override {",
      "  HANDLE STDMETHODCALLTYPE GetFrameLatencyWaitableObject() override {\n#if DXMT_NATIVE\n"
      "    return nullptr;\n#else")
patch(swap, "    return result;\n  };\n\n  HRESULT STDMETHODCALLTYPE\n  SetMatrixTransform",
      "    return result;\n#endif\n  };\n\n  HRESULT STDMETHODCALLTYPE\n  SetMatrixTransform")
PY
args=(-target arm64-apple-ios18.0 -isysroot "$sdk" -std=c++20 -O2 -fblocks
    -DDXMT_NATIVE=1 -DDXMT_MADEIRA=1 -DDXMT_IOS=1 -DDXMT_PAGE_SIZE=4096 -DNOMINMAX
    '-DE_UNEXPECTED=((HRESULT)0x8000ffff)'
    -I"$headers" -I"$headers/native/windows" -I"$headers/native/directx"
    -I"$madeira/dxmt/libs" -I"$src/nativemetal" -I"$src/winemetal" -I"$src/airconv"
    -I"$src/util" -I"$src/dxmt" -I"$src/d3d11" -I"$src/dxgi" -I"$src/d3d10"
    -I"$madeira/build/dxmt-ios/shader-headers")
sources=("$root/PocketGraphics/dxmt_probe.cpp")
while IFS= read -r source; do
    sources+=("$src/d3d11/$source")
done < <(sed -nE "s/^[[:space:]]*'([^']+\.cpp)',[[:space:]]*$/\1/p" "$src/d3d11/meson.build")
objects=()
for source in "${sources[@]}"; do
    name=$(basename "$source" .cpp)
    echo "Compiling $name"
    xcrun --sdk iphoneos clang++ "${args[@]}" -c "$source" -o "$obj/$name.o"
    objects+=("$obj/$name.o")
done
xcrun --sdk iphoneos libtool -static -o "$obj/libPocketDXMT.a" "${objects[@]}"
if [[ ${1:-all} == all ]]; then
    bash "$madeira/tools/build/build-llvm-ios.sh"
    MADEIRA_ALLOW_NO_D3D12=1 bash "$madeira/tools/build/build-dxmt-ios.sh"
fi
