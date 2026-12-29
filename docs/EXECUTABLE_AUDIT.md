# Rocket League executable compatibility audit

The [Win64 runtime readiness assessment](RUNTIME_COMPATIBILITY_READINESS.md) tracks new original differential fixtures and the remaining compatibility gates. The private title's reachability and behavior still require independent evidence.

The [signed iOS model](PE_EXECUTION_BOUNDARY.md) records the current PE execution boundary and the reproducible startup fixture. Its physical iPhone result covers build-time linked synthetic code. General PE process loading remains unsupported.

The compact x86recomp profile matched sum 94 and all 24 Windows loader events on iPhone 13 and passed both controlled failures. The separate graphical reference runs natively on Windows WARP. Its linked Linux execution entered the real PE and verified the worker's asset checksum. The private title's reached instructions, dependencies and services remain unknown. [Full PE runtime evaluation](FULL_PE_RUNTIME.md), [Graphical PE execution](FULL_GRAPHICAL_PE_EXECUTION.md)

The original graphical fixture passed both iPhone 13 modes with visible rendering and matching reports. The 12-frame reference matched both sampled Windows WARP pixels. The private executable's startup path still requires evidence of the reached dependencies, loader and ABI behavior, and graphics interfaces. [COM coverage](GUEST_COM_BRIDGE.md), [Device results](FIRST_GRAPHICAL_FRAME.md)

The newer diagnostic adds guest XInput and WinMM, process restart, and bounded asset streaming tests. The readiness matrix separates results from earlier physical runs and the new integrated tests. [Remaining compatibility gaps](REMAINING_COMPATIBILITY_GAPS.md)

The [machine-readable matrix](EXECUTABLE_AUDIT.json) records categorical findings from the archived read-only audit and evidence from original fixtures. An earlier milestone matched the installed executable to the private audit. This assessment reviewed the archive and did not reverify the installed executable's identity. Static observations identify candidate requirements. Startup reachability, order and dependency criticality remain unknown.

## What the executable requires

| Requirement category | Status and tested PocketLeague support | Smallest missing check | Possible offline startup effect |
| --- | --- | --- | --- |
| PE sections | **Partial.** `Image` and `loader.prepare` validate and map bounded synthetic x64 PE sections into inert bytes on the Windows host. | Test a permitted cross-section access and a rejected unmapped range. | Image and module layout are prerequisites. |
| Base relocations | **Tested for the observed types.** `loader.prepare` applies DIR64 at alternate bases and accepts ABSOLUTE padding. The RIP fixture checks exactly one changed slot, and the larger signed fixture exercises rebased references. | Rebase the linked EXE and DLL together during a full x86recomp process run. | Relevant if startup requires rebasing. |
| Indirect calls | **Partial.** `abi_fixture.py` and `rip_fixture.py` verify a fixed register target and two read-only memory forms. The memory forms passed on Windows x64, emulated ARM64 and iPhone 13. | Test one original two-target indexed table with an out-of-range rejection. | Could affect early indirect transfer. Actual targets and reachability are unknown. |
| Memory addressing | **Partial.** Fixed stack slots and RIP-relative data are covered by the ABI fixtures. The new `indexed_fixture.py` case verifies a bounded base/index/scale/displacement load on Windows x64 and emulated ARM64. | Verify a narrowly scoped thread-state load once a required GS/TEB use is established. | Could affect startup table reads and thread-local state. Actual use is unknown. |
| Regular imports | **Partial.** Ubuntu and Apple ARM64 bound the original fixture's static DLL import and reached its Win32 and CRT handlers. An earlier linked startup fixture exercised a named service on iPhone. | Test forwarded exports and unresolved imports in the full process profile. | A required module or service could block startup. The imported names alone do not establish which ones. |
| Delayed imports | **Partial.** The inert loader accepts explicitly mapped names and ordinals. Synthetic tests verify a present ordinal, a missing ordinal and reserved-bit rejection. The earlier linked iPhone startup fixture exercised a named delay service. | If startup evidence identifies a reached delay import, test its lookup and failure sequence on a two-module fixture. | Could block startup if an early path calls the dependency. |
| TLS | **Partial.** The two x86recomp hosts matched the Windows EXE and DLL TLS callbacks and separate main and worker TLS values. An earlier iPhone fixture consumed a copied TLS context. | Verify callbacks and independent TLS in repeated full-process runs on iPhone. | Could affect early per-thread initialization. |
| Unwind and exceptions | **Partial.** Windows x64 recovered one live `UWOP_ALLOC_SMALL` frame. The ABI-gap diagnostic verified a modeled x64 recovery and a live native ARM64 unwind on iPhone 13. Windows SEH and C++ exception dispatch are unsupported. | Compare one prolog that saves a nonvolatile register. | Could affect startup error handling. Exception imports alone do not establish that path. |
| Windows x64 ABI | **Partial.** The ABI fixtures cover fixed register and stack arguments, shadow space, alignment, RBX, nested calls, and a typed reentry callback. Mixed FP and callback results passed on iPhone. | Add a fixed signature only when evidence identifies it at a relevant boundary. | Every reached call boundary relies on its actual signature. Varargs and general register state remain open. |
| Process initialization | **Partial.** The experimental runtime ran the original PE entry and DLL startup through linked ARM64 and x64 code and matched the Windows loader trace. The earlier bounded signed startup fixture returned 42 and propagated −23 on iPhone. | Verify the full-process IPA and add coverage for dynamic dependencies and app-safe runtime teardown. | Startup needs verified support for the title's reached modules and services. [Startup stages and device results](PROCESS_STARTUP.md) |
| D3D11 and DXGI | **Partial.** Offscreen pixel readback and separate visible AOT-to-DXGI presentation passed on iPhone 13. The latter had 97 successful submissions, 96 positive display callbacks and a recording showing the color cycle. | Determine the graphics calls and signatures actually reached on the startup path. [Presentation diagnostic](DXGI_PRESENTATION.md) | Could block graphics initialization or the first visible frame. The game path is unknown. |
| Audio and input | **Partial.** The linked single-slot XInput state subset passed on iPhone 13 with Data Frog X3. The guest PCM fixture verified submission, start, early stop, natural completion and cleanup. The user heard both pitches. | Identify the guest signatures and dependencies reached during startup. [Device tests](DEVICE_DIAGNOSTICS.md) | Could affect startup if initialization is mandatory. Its timing and error behavior are unknown. |
| EOS anti-cheat and launcher prerequisites | **Unknown.** The private static audit records these categories. Publisher sources describe general PC offline play. | Obtain authoritative exact-build evidence for the supported offline launcher and startup prerequisites. | Could block official startup. Import presence cannot establish the exact-build behavior. |

The static sample used bounded linear decoding at function starts. It does not recover full control flow, establish actual target addresses, or determine startup API usage. It can miss leaf functions and code outside the sampled windows. See the [PE format](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format) and [x64 unwind metadata](https://learn.microsoft.com/en-us/cpp/build/exception-handling-x64?view=msvc-170).

## Synthetic evidence and next experiments

The original instruction fixture exercises modular `SUB` and a ZF-driven branch. The native x86-64 oracle and lifted host output passed all 1,149 vectors, and the A15-targeted ARM64 ELF passed the same vectors in Unicorn. The main lifter still rejects general indirect calls, guest stack and RIP/GS addressing and locked arithmetic. The bounded ABI fixture profiles support the cases listed above.

The indirect-call fixture assembles two original PEs with RIP-relative and register-plus-displacement call operands. The preparer checks a read-only table, an exact DIR64 change between two bases, and a designated RET stub. Both fixture comparisons passed again on native Windows x64 and in A15-targeted ARM64 emulation at O0 and O2. The supplied [iPhone report](INDIRECT_AOT_IPHONE.md) also passed again against its IPA, with results 324 and −64 and rejection of the invalid target before dispatch.

The new bounded indexed-load fixture tests an unsigned index guard, 32-bit index zero extension, a scale of four and a displacement of four into an original read-only table. Seven inputs exercise the three valid elements, the first out-of-range index, and large unsigned values. The native Windows x64 assembly, lifted Windows x64 code and emulated A15-targeted ARM64 ELF agreed at O0 and O2. Four verifier tests check extraction and malformed bounds, addressing and section mutations. The focused suite passed 23 tests on Windows with Python 3.12.10, Zig 0.15.2, Capstone 5.0.6 and Unicorn 2.1.4. This standalone case has no new iPhone result. Reproduce with `python -m scripts.check_indexed_load`.

The available indirect-call, ABI-gap and linked startup device reports were rechecked against their validated IPAs. The larger AOT and DXMT phone results rely on the previously recorded validations because their raw reports were unavailable for this assessment. The larger AOT IPA was available for package validation.

### PE loader and ABI readiness

The original startup fixture now has a host test variant whose delay slot identifies the linked synthetic service by ordinal. Both variants passed the same termination and error propagation checks on Windows 10 x64 (build 19045) and A15-targeted ARM64 emulation at O0 and O2 with Python 3.12.10, Zig 0.15.2, Capstone 5.0.6 and Unicorn 2.1.4. The 24 focused tests also passed. The named variant still matches the earlier iPhone report identity. Run `python -m scripts.check_process` to compare both profiles.

The new fixture preparer maps bytes into an inert buffer. It is separate from the lifter and iOS runtime. The controls in `tests/test_pe_loader.py` exercise original PE images:

| Fixture | Host result | Remaining limitation |
| --- | --- | --- |
| Base relocation | DIR64 fixups at the preferred base and two alternate bases. ABSOLUTE entries are padding. Invalid targets and other types are rejected. | Bounded synthetic image only. No executable mapping or OS loader. |
| Regular imports | Names and ordinals resolve from an explicit map. Missing symbols and malformed ordinal entries fail. | DLL loading and forwarded exports remain unsupported. |
| Delay imports | The original IAT is preserved until explicit binding. Missing symbols fail and the input remains intact. | No lazy call thunk or module lifetime management. |
| TLS | Template bytes and zero fill are copied into independent blocks. Malformed bounds fail. | No Windows TLS slot allocation, thread events or callbacks. |
| Unwind | Validates the version 1 `UWOP_ALLOC_SMALL` record and rejects corrupt code offsets. | No stack unwind execution, Windows SEH or exception crossing. |
| Main instruction lifter | Original instruction cases confirm rejection of indirect calls/jumps, RSP reservation, RIP/GS loads and locked arithmetic. | The separate ABI emitter supports the bounded cases described above. |
| Original DXMT bridge mock | The same mock checked three integer arguments, a pointer, a host context, one call per invocation, and success and error returns on Windows x64 and emulated ARM64. | The newer ABI fixtures cover additional fixed stack and floating-point cases. |

Baseline source is `d2f43f7458794c269fab0fb319bc78f104f19e73` plus the uncommitted audit and readiness changes. Focused runs used Python 3.12.10, Zig 0.15.2, Capstone package 5.0.6 and Unicorn 2.1.4. The earlier PC instruction sample used Capstone package 5.0.9. The on-device baseline is the user-supplied combined DXMT report for `d2f43f7`, which passed the local report checker. The new loader and ABI cases have no iPhone coverage.

The next experiment is to connect a relocatable synthetic image to an original executable guest with validated target dispatch and x64 stack semantics. Then verify native versus lifted nonvolatile registers, shadow space, FP calls, TLS slot use and unwinding. The current inert buffer and metadata validation do not resolve those integration gaps.

## iPhone constraints and launch gate

### Windows x64 execution semantics fixture

The original `fixtures/abi_guest.S` fixture passes seven position-based arguments through two nested calls. It keeps integers and the first pointer in general-purpose registers, a double in XMM1, and an integer, double and second pointer in the fifth through seventh stack slots. The typed host service returns a double in XMM0, and the fixture converts it and returns a 64-bit integer. A negative service result is also checked. The native oracle runs the original x86-64 assembly with a service that checks incoming stack alignment and writes the first and fourth home slots.

| Area | Status and evidence |
| --- | --- |
| Register and stack arguments, mixed FP, integer return and negative result | Supported and tested for the fixed signature by `scripts.check_abi` on native Windows x64 and emulated A15-targeted ARM64 at O0 and O2. Other signatures and variadic calls remain unsupported. |
| Shadow space, alignment, nested frames and RBX | The fixture reserves 32 bytes of home space at each call and models stack growth with bounded slots. The emitter checks alignment and frame balance, and the bridge checks that the RBX sentinel survives. General guest register liveness and preservation rules are incomplete. |
| Indirect targets and callback | Partially supported in the fixture. The emitter resolves adjacent RIP-relative `LEA` and `CALL RAX` at build time. It checks the declared RET stub and substitutes a typed service. Arbitrary indirect targets and re-entrant host-to-guest callbacks remain unsupported. |
| Unwind | A known function body with `UWOP_ALLOC_SMALL` can recover the guest caller RSP and return address from an inert stack snapshot. The fixture checks the same expected result against Windows `RtlVirtualUnwind`. No prolog or epilog inference, handlers, guest SEH or exception crossing. |
| Invalid state | Five focused emitter tests cover bad alignment, unbalanced frames, illegal slot writes, inconsistent argument positions, volatile RCX reuse after a call, bad callback metadata and out-of-image or cyclic targets. The loader tests cover malformed metadata and short or misaligned unwind stacks. |

The fixture uses the Windows x64 positional register and stack rules from [Microsoft's calling convention reference](https://learn.microsoft.com/en-us/cpp/build/x64-calling-convention?view=msvc-170). Results refer to the audit working tree based on `d2f43f7` with Python 3.12.10, Capstone package 5.0.6, Zig 0.15.2 and Unicorn 2.1.4. No new iPhone test was required or run. The fixture and modeled unwind code are outside the iPhone app build.

### Loader stages

1. Parse PE metadata with `Image`.
2. Copy section bytes and zero-fill into a bounded inert buffer.
3. Apply and validate DIR64 relocations.
4. Bind named imports using explicit addresses; bind delay imports in a separate pass.
5. Copy TLS template data into independent blocks. Windows TLS slots, callbacks and thread initialization remain unimplemented.
6. Establish bounded stack and register state for the standalone AOT fixture. No Windows process state connects the loader's mapped bytes to guest execution.
7. Execute only code compiled and linked ahead of time. The fixture build emits C from the original PE instruction bytes and links native code. PocketLeague has no executable PE mapping or PE entry transfer. iOS requires signed executable code, and the mapped x86-64 data cannot run natively on ARM64. [Apple code signing](https://support.apple.com/guide/security/app-code-signing-process-sec7c917bf14/web)

Run the standalone comparison with `python -m scripts.check_abi` after installing the pinned build dependencies and Unicorn 2.1.4. The engineering gate for game startup remains a Windows runtime and loader connected to a sufficiently complete static AOT dispatch model.

The current 256-instruction limit, 4 KiB code-section limit and data-directory restrictions prevent a realistic game translation. IPA size, generated-code size and iPhone 13 peak memory are unknown. The PC file size and synthetic IPA size do not determine them. Measure generated code, link time, IPA size and memory from a representative authorized slice before projecting a full build. The current IPA links native ARM64 code at build time. Host module-loading imports do not show that the game generates executable code, requires plugins or needs a dynamic fallback. Any future safe fallback proposal needs evidence of missed targets plus a shared ABI for guest state, calls, exceptions and memory, within signed executable-code constraints.

Epic describes general Rocket League offline play on PC through the Epic Games Launcher for eligible installed games. Psyonix distinguishes offline modes from protected online play. Exact-build launcher, authentication and protection prerequisites remain unknown. [Rocket League offline play](https://www.epicgames.com/help/c-37599050/c-32343914/can-i-play-rocket-league-in-offline-mode-a14361900), [Epic Games Launcher Offline Mode](https://www.epicgames.com/help/c-182/c-32343914/a19005803), [Psyonix PC announcement](https://www.rocketleague.com/news/easy-anti-cheat-comes-to-rocket-league-on-pc-today/)

### Gates before any controlled offline startup test

1. **Exact-build launcher requirements.** Epic documents offline play through the launcher for eligible PC installs. The archive identifies protection and launcher dependency categories. Obtain publisher or authorized exact-build evidence for the supported launch path, required launcher state and prerequisites. [Rocket League offline play](https://www.epicgames.com/help/c-37599050/c-32343914/can-i-play-rocket-league-in-offline-mode-a14361900), [Launcher Offline Mode](https://www.epicgames.com/help/c-34254770/c-5719350646299/a19005803?lang=en-US)
2. **Module order and required services.** The archive records normal and delayed dependencies and the physical startup test covers one linked fixture. Identify the first reached dependency boundary from authorized evidence, then test one original two-module initializer and a missing dependency. Inert ordinal binding provides a lookup control for this experiment.
3. **Signed AOT coverage.** The fixtures cover bounded indirect transfers and fixed call signatures. Exercise a synthetic two-target indexed dispatch with an invalid-target case, then use established startup signatures to choose further coverage.
4. **Graphics and peripheral adapters.** Visible synthetic presentation, linked guest controller input and audible guest PCM playback passed on iPhone 13. The audio and controller ordinal imports have unknown startup reachability. Use a reached, typed guest call to guide further adapter coverage.

Rocket League launch, Free Play and sustained gameplay remain separate untested stages.

The [linked iPhone ABI diagnostic](SIGNED_AOT_IPHONE.md) uses the same original synthetic fixture and emits its PE identity into the generated object. Its app callback validates arguments and records success, a deliberately returned error, and a rejected invalid argument. The inert PE loader has no executable mapping or entry-transfer support.

The [larger linked fixture](LARGE_AOT_IPHONE.md) adds a synthetic DIR64 table and multiple translation units. Its preferred and rebased function references resolve only to approved, already linked workers. Direct nested calls and adjacent RIP-relative `LEA` and `CALL RAX` are supported in this fixture. General indirect dispatch and arbitrary PE execution remain outside the supported profile. See [measurements](../PERFORMANCE.md) for the three sizes and optimization levels.

An earlier milestone revalidated the larger fixture's iPhone 13 report against local IPA build `803c16f`. It recorded 12 workers, 24 calls and checksum 3858. The earlier smaller ABI and DXMT reports are recorded in [status](../STATUS.md). This milestone added no device run and did not launch Rocket League.

The [linked ABI gap diagnostic](ABI_GAPS_IPHONE.md) covers an exact double return of 5.25, two fixed-signature callback results of 26 and −81, and unwind for one 40-byte allocation. Windows x64 ran the original PE instruction sequences at O0 and O2. ARM64 ELF emulation passed at both levels and validated the modeled guest unwind. The signed ARM64 Simulator app and the physical iPhone 13 on iOS 27.3 both passed all three cases at O2, including a live unwind through the generated entry with a 96-byte native stack advance. The physical-device report matched the IPA and all fixture identities. Windows exception dispatch, arbitrary indirect targets and PE process loading remain unsupported.
