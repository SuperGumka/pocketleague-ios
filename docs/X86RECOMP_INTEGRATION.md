# Experimental x86recomp backend

The [runtime architecture](WINDOWS_RUNTIME_ARCHITECTURE.md) and [API inventory](WINDOWS_API_COVERAGE.md) document which parts of the pinned runtime and overlays are used in the compact profile.

`python -m scripts.evaluate_pe_runtime` selects the existing PocketRecompiler path for a compiler-produced control PE. Use `--backend x86recomp --source PATH --lifter PATH` for the pinned upstream offline tool. The experiment builds only from the original files in `experiments/pe_runtime`.

The small CMake project under `experiments/pe_runtime/upstream` builds the upstream tool and its image, guest memory, unwind and log sources. The parent x86recomp graphics and runtime projects are outside this build. The Python adapter verifies the source revision, creates analysis seed files, reads compiled PE exports and captures the upstream report. For the leaf, a clean report and exactly one linked dispatch table entry are required. The runner verifies guest entry 42 and explicitly rejects the neighboring address. It uses no guest executable mapping.

The follow-up workflow passes the Windows job's three original binaries and JSON report to Linux and Apple. The `--reference PATH` mode checks every image hash and the expected Windows results before lifting. This avoids comparing independently linked binaries across hosts.

The [graphical PE workflow](FULL_GRAPHICAL_PE_EXECUTION.md) hashes the WARP reference EXE and external assets, lifts the exact EXE into the compact layout, and executes its linked entry through the runtime. Its report records worker asset verification, window creation and the first reached unsupported call.

The iPhone target links the same generated C++ and registers static D3D11 and DXGI COM dispatch with the existing HLE runtime. It binds a native DXMT swap chain to the guest window for the frame and 10-second modes. [DXMT integration](GUEST_DXMT_INTEGRATION.md), [Device acceptance](FIRST_GRAPHICAL_FRAME.md)

| Environment | Result |
| --- | --- |
| Local Windows 10 x64, Python 3.12.10, Zig 0.15.2 | Original EXE plus independent DLL completed under the native Windows loader. Result was sum 94 and score 47. The separate compiler-produced control returned 42 and lifted with PocketRecompiler. |
| GitHub Ubuntu 24.04 | Upstream source built with its pinned Zydis dependency. The two-instruction leaf emitted C++, linked and returned 42 through its generated table. The unlisted neighbor was rejected. |
| GitHub Ubuntu 24.04, complete fixture and DLL | The upstream tool emitted seven files covering 1,062 recovered entries and 67,315 instructions, with no unsupported instruction or warning rows. The follow-up run reproduced these results with the exact Windows oracle binaries, whose SHA-256 values matched. These counts describe the recovered output. Full compilation, imported service binding, startup and execution of that output remain unverified. |
| Apple SDK, Xcode runner | The shared-reference job ran the generated leaf on the Apple host and linked it for ARM64 iPhoneOS with A15 targeting. Its image identities matched the Windows oracle. The output is a test Mach-O, and the complete generated application was outside this link check. |
| Physical iPhone | No experimental executable or app was run. The existing PocketLeague diagnostics retain their previous verified status. |

[Shared Windows and Ubuntu verification](https://github.com/SuperGumka/pocketleague-ios/actions/runs/52137049935)

The offline adapter now validates the ordered TLS callback tables in the EXE and DLL, seeds each callback into x86recomp's function discovery and checks the emitted table for a generated destination at every callback's guest address. The Ubuntu workflow verified all five from the exact Windows oracle binaries. The EXE callback RVAs are `0x1000`, `0x1740` and `0x17D0`. The DLL callback RVAs are `0x13D0` and `0x1460`. The focused tests cover order and duplicate requests, invalid and unterminated tables, and absent dispatch destinations. This prepares the address set for module and thread startup work. [TLS dispatch report](https://github.com/SuperGumka/pocketleague-ios/actions/runs/52160737506/artifacts/17996446693)

The standard PocketLeague sideload build and existing ARM64 simulator regression passed on the evaluation branch. That app is the existing runtime and carries no experimental x86recomp object. [Standard regression](https://github.com/SuperGumka/pocketleague-ios/actions/runs/52136493003)

The executable and DLL both contain nonempty TLS callback lists. Unmodified upstream `CheckNoTlsCallbacks` rejects that input. The opt-in host overlay now validates and dispatches the callbacks in the static process profile. Validation of the full process and app-safe lifecycle remains separate. [Upstream TLS check](https://github.com/Awis13/x86recomp/blob/1c90fe3a5dad37d0cca551fc9c8ab66a106ede1e/src/runtime/process.cpp), [Host process profile](FULL_PE_RUNTIME.md#experimental-host-process-profile)

The original EXE also imports `CreateThread` and `GetExitCodeThread`. The pinned `kernel32_sync.cpp` registers `CreateThread` with `HLE`, and the x64 dispatcher explicitly rejects handlers without the `HLE64` flag. There is a native thread-object implementation to reuse, but the reviewed registrations contain no `GetExitCodeThread` handler. The EXE's UCRT imports include `tmpfile` and `puts`, for which no handler was found in the pinned HLE sources. In contrast, `_initterm`, `malloc`, `fread`, `fwrite`, `fseek`, `CreateEventW` and `WaitForSingleObject` have x64 registrations. These are source observations. Execution is still needed to verify semantics. [Synchronization handlers](https://github.com/Awis13/x86recomp/blob/1c90fe3a5dad37d0cca551fc9c8ab66a106ede1e/src/runtime/hle/kernel32_sync.cpp), [x64 import gate](https://github.com/Awis13/x86recomp/blob/1c90fe3a5dad37d0cca551fc9c8ab66a106ede1e/src/runtime/hle/hle.cpp)
