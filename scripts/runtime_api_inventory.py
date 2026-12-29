"""Inventory the callable handlers in the patched compact-runtime CMake target."""

import argparse
import json
from pathlib import Path
import re

from scripts.evaluate_pe_runtime import UPSTREAM


ROOT = Path(__file__).resolve().parents[1]
PROCESS = ROOT / "experiments/pe_runtime"
REGISTRATION = re.compile(r'^\s*HLE(64|_NAMED|_NAMED_X)?\(\s*"([^"]+)"\s*,\s*(?:"([^"]+)"|(\w+))', re.M)
COM = re.compile(r'^METHOD\((\w+)\)', re.M)
HOST_CASE = "fixture_app.cpp, native Windows service differential"
LINKED_CASE = "fixture_app.cpp, linked Linux x64 and ARM64 service differential"
IPHONE_GRAPHICS = "graphical PE on iPhone 13, build 098bc44"


def annotations():
    rows = {}

    def add(dll, exports, arguments, result, limits, tests, host, arm64, iphone,
            status="bounded_implementation", *, untested=()):
        for name in exports.split():
            evidence = ([], "not_claimed", "not_claimed", "not_claimed") if name in untested else (tests, host, arm64, iphone)
            rows[dll, name] = (status, arguments, result, limits, *evidence)

    add("kernel32.dll", "GetModuleHandleA GetModuleHandleW GetModuleHandleExW GetModuleFileNameW LoadLibraryExW LoadLibraryW FreeLibrary GetProcAddress",
        "Packaged module names, ordinals, guest code addresses and the supported flags for each entry point",
        "Live handles or linked callable guest addresses, with Win32 failure and buffer-size results",
        "The late-loader may attach a signed independent DLL without static TLS. Delay imports, late packaged dependencies and arbitrary DLL discovery remain open.",
        [HOST_CASE, LINKED_CASE, "fixture.dll named and ordinal lookup, reference balancing and negative cases"],
        "windows_and_linked_linux_passed", "linked_linux_passed", "pending", untested=("GetModuleHandleA",))
    add("kernel32.dll", "VirtualAlloc VirtualFree VirtualProtect VirtualQuery HeapCreate HeapDestroy HeapAlloc HeapReAlloc HeapFree HeapSize GetProcessHeap",
        "Guest reservations and addresses, private page flags, and existing heap handles",
        "Guest addresses, sizes, prior protection or Win32 failure",
        "4 KiB guest bookkeeping and a compact arena. Guard/write-copy page flags and general mapped-section coverage remain open.",
        [HOST_CASE, LINKED_CASE, "original graphical streaming and memory check"], "windows_and_linked_linux_passed",
        "linked_linux_passed", "prior_basic_allocation_only", untested=("HeapReAlloc",))
    add("kernel32.dll", "GetLastError SetLastError GetCommandLineA GetCommandLineW GetCurrentProcessId GetCurrentThreadId GetEnvironmentVariableA GetEnvironmentVariableW SetEnvironmentVariableA SetEnvironmentVariableW GetCurrentDirectoryW SetCurrentDirectoryW GetFullPathNameW GetTickCount64",
        "x64 TEB error, command-line pointers, environment names and buffers, and mapped directory paths",
        "Win32 error, identifier, string length or guest pointer as appropriate",
        "The current narrow path/environment model uses Windows-1252; general Unicode environment and paths remain open.",
        [HOST_CASE, LINKED_CASE], "windows_and_linked_linux_passed", "linked_linux_passed", "earlier_process_subset_only",
        untested=("SetEnvironmentVariableA", "SetLastError"))
    add("kernel32.dll", "CreateThread GetExitCodeThread WaitForSingleObject CreateEventW SetEvent CloseHandle",
        "Linked guest callback or bounded kernel handles",
        "A real native worker, guest exit status or Win32 wait result",
        "Worker cancellation, abandoned mutex coverage and full security attributes remain open.",
        ["original EXE/DLL loader and worker fixture", "graphical asset worker"], "passed", "passed", "passed")
    add("kernel32.dll", "InitOnceExecuteOnce CreateMutexW ReleaseMutex CreateSemaphoreW ReleaseSemaphore WaitForMultipleObjects",
        "Aligned guest INIT_ONCE, linked callbacks and waitable guest handles",
        "One published success, retry after callback failure, or the applicable Win32 synchronization result",
        "Advanced INIT_ONCE flags, lock-abandonment and broader named object lifetime still require tests.",
        [HOST_CASE, LINKED_CASE], "windows_and_linked_linux_passed", "linked_linux_passed", "pending")
    add("kernel32.dll", "RtlCaptureContext RtlLookupFunctionEntry RtlVirtualUnwind",
        "Win64 CONTEXT and validated runtime function table entries",
        "Captured guest context, matching image table entry or one metadata-driven unwind",
        "ContextPointers output and asynchronous hardware exceptions remain open.",
        [HOST_CASE, LINKED_CASE], "windows_and_linked_linux_passed", "linked_linux_passed", "earlier_unwind_subset_only")
    for name in ("RtlCaptureContext", "RtlLookupFunctionEntry", "RtlVirtualUnwind"):
        rows["ntdll.dll", name] = rows["kernel32.dll", name]
    add("kernel32.dll", "RaiseException", "Exception code, flags and up to 15 readable guest parameters", "Dispatches through the existing guest SEH machinery",
        "The fixture exercises one explicit software exception and a constant filter. Broader C/C++ dispatch and host-fault translation remain open.",
        [HOST_CASE, LINKED_CASE], "windows_and_linked_linux_passed", "linked_linux_passed", "pending")
    add("api-ms-win-crt-private-l1-1-0.dll", "__C_specific_handler",
        "Win64 exception record, frame address, context and dispatcher context", "Continues the guest C exception search or transfers to the handler",
        "The fixture checks the import alias, constant filter and landing target.",
        [HOST_CASE, LINKED_CASE], "windows_and_linked_linux_passed", "linked_linux_passed", "pending")
    add("ucrtbase.dll", "wcscmp", "Readable, terminated UTF-16 guest strings", "Signed lexicographic comparison result",
        "Unsigned UTF-16 code-unit ordering.", [HOST_CASE, LINKED_CASE], "windows_and_linked_linux_passed", "linked_linux_passed", "pending")
    add("xinput9_1_0.dll", "XInputGetState XInputGetCapabilities", "Controller slots 0–3 and exact writable guest output structures",
        "Populates slot 0 from GameController and returns disconnected for other valid slots",
        "iOS extended gamepad only. Vibration and remaining physical controls unverified.", [IPHONE_GRAPHICS], "not_claimed", "passed_on_iphone", "passed")
    add("winmm.dll", "waveOutOpen waveOutPrepareHeader waveOutWrite waveOutReset waveOutUnprepareHeader waveOutClose",
        "One signed 16-bit mono PCM stream and one Win64 WAVEHDR", "WinMM status with native playback completion",
        "One queued buffer. No looping, volume, multiple voices or XAudio2.", [IPHONE_GRAPHICS], "not_claimed", "passed_on_iphone", "passed")
    add("d3d11.dll", "D3D11CreateDeviceAndSwapChain", "Verified compact scene descriptor and a bound guest HWND",
        "DXMT D3D11 device, context, swap chain or HRESULT", "Supported BGRA8 windowed profile and fixed launch presets.",
        [IPHONE_GRAPHICS], "descriptor_boundary_passed", "passed_on_iphone", "passed")
    add("user32.dll", "TranslateMessage", "Guest MSG pointer", "Zero for the fixture's queue",
        "Fixture message path carries no keyboard input and produces no translated messages.", [IPHONE_GRAPHICS],
        "not_claimed", "bounded_fixture_only", "bounded_fixture_only", "fixture_subset")
    add("kernel32.dll", "VirtualLock", "Legacy handler accepts the address and size", "Returns success without locking pages",
        "Legacy x86 placeholder. The compact x64 dispatcher rejects the handler.", [], "not_claimed", "not_claimed", "not_claimed", "stub")
    return rows


def record(dll, export, location, status, audited):
    values = audited.get((dll, export), (status, "not audited", "not audited", "A registration alone establishes no behavioral coverage.", [],
                                         "not_claimed", "not_claimed", "not_claimed"))
    status, args, result, limits, tests, host, arm64, iphone = values
    return dict(dll=dll, export=export, implementation=location, status=status, arguments=args, returns=result,
                limitations=limits, tests=tests, verification=dict(host=host, arm64=arm64, iphone=iphone))


def generate(runtime):
    audited = annotations()
    cmake = (PROCESS / "process_core/CMakeLists.txt").read_text(encoding="utf-8")
    upstream = [runtime / name for name in re.findall(r'"\$\{runtime}/([^"\n]+\.cpp)"', cmake)]
    project = [PROCESS / "scene_window_hle.cpp", PROCESS / "scene_peripherals.cpp", PROCESS / "scene_dxmt_hle.cpp"]
    rows = []
    for path in upstream + project:
        source = path.read_text(encoding="utf-8")
        prefix = "upstream_overlay/" + path.relative_to(runtime).as_posix() if path in upstream else path.relative_to(ROOT).as_posix()
        for found in REGISTRATION.finditer(source):
            macro, dll, literal, identifier = found.groups()
            status = "registered_x64_unaudited" if macro in ("64", "_NAMED_X") else "legacy_x86_only"
            rows.append(record(dll, literal or identifier, f"{prefix}:{source.count(chr(10), 0, found.start()) + 1}", status, audited))
        if path.name == "scene_dxmt_hle.cpp":
            methods = set(COM.findall(source))
            methods.update(re.findall(r'^(?:VIEW|SHADER|STATE|BIND|BIND_SHADER)\((\w+),', source, re.M))
            for name in sorted(methods):
                rows.append(dict(dll="guest_com", export=name, implementation=prefix, status="scene_com_subset",
                                 arguments="Typed Win64 vtable slot and validated guest addresses for the fixture profile",
                                 returns="DXMT operation or explicit bridge error", limitations="Coverage depends on the interface and reached scene operations.",
                                 tests=[IPHONE_GRAPHICS], verification=dict(host="abi_layout_checked", arm64="fixture_path_only", iphone="fixture_path_only")))
    resolver = runtime / "hle/hle.cpp"
    resolver_source = resolver.read_text(encoding="utf-8")
    for dll, names in {"ntdll.dll": "RtlCaptureContext RtlLookupFunctionEntry RtlVirtualUnwind",
                       "api-ms-win-crt-private-l1-1-0.dll": "__C_specific_handler"}.items():
        for name in names.split():
            line = next(number for number, line in enumerate(resolver_source.splitlines(), 1) if f'name == "{name}"' in line)
            rows.append(record(dll, name, f"upstream_overlay/hle/hle.cpp:{line}", "resolved_import_alias", audited))
    gaps = {
        "kernel32.dll": "GetSystemTimePreciseAsFileTime GetLogicalProcessorInformationEx GetNativeSystemInfo FlsAlloc FlsFree FlsGetValue FlsSetValue SleepEx",
        "advapi32.dll": "RegOpenKeyExW RegCreateKeyExW RegQueryValueExW RegSetValueExW RegCloseKey RegEnumKeyExW RegEnumValueW RegDeleteValueW RegDeleteKeyW",
        "user32.dll": "RegisterClassExW GetClientRect GetWindowRect AdjustWindowRectEx PostMessageW SendMessageW",
        "xinput9_1_0.dll": "XInputSetState",
        "xaudio2_9.dll": "XAudio2Create",
        "dsound.dll": "DirectSoundCreate8",
        "ws2_32.dll": "WSAStartup WSACleanup getaddrinfo socket connect recv send select",
    }
    present = {(row["dll"], row["export"]) for row in rows}
    for dll, names in gaps.items():
        for name in names.split():
            if (dll, name) not in present:
                rows.append(record(dll, name, None, "missing_in_compact_target", {}))
    rows.sort(key=lambda row: (row["dll"], row["export"], row["implementation"] or ""))
    return dict(schema_version=1, upstream_revision=UPSTREAM, scope="Compact x64 process target and graphical HLEs",
                note="Physical evidence applies to its recorded IPA. Unreviewed registrations carry no compatibility claim.", exports=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="pinned x86recomp checkout after applying the PocketLeague overlays")
    parser.add_argument("--output", type=Path, default=ROOT / "docs/WINDOWS_API_COVERAGE.json")
    args = parser.parse_args()
    doc = generate(args.source / "src/runtime")
    rows = [json.dumps(row, ensure_ascii=False) for row in doc.pop("exports")]
    body = json.dumps(doc, indent=2, ensure_ascii=False)
    args.output.write_text(body[:-2] + ',\n  "exports": [\n    ' + ",\n    ".join(rows) + "\n  ]\n}\n", encoding="utf-8")
    print(f"Inventoried {len(rows)} registrations and explicit gaps")


if __name__ == "__main__":
    main()
