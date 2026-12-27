# Full PE runtime integration

The evaluation builds an original Windows process and independent DLL, runs them under the native Windows loader as the reference, and submits the same source-built modules to the pinned x86recomp lifter. An experimental runtime profile uses the generated dispatch table with the original PE entry. Signed iOS integration remains open.

## Experimental host process profile

The host workflow applies an overlay to a clean checkout of x86recomp `1c90fe3`. It links upstream's generated table and ordinary PE entry against its existing loader, guest memory, x64 ABI and Win32/UCRT libraries. It runs only the original Windows reference EXE and DLL verified by the workflow.

The profile validates TLS callback destinations in the compiled table, binds static DLL imports, and attaches dependencies before the EXE entry. The EXE and DLL callback invocations use module handles, the Windows notification reason and the reserved argument. Existing guest thread objects own separate CPU state, guest stacks and TLS. The overlay supplies x64 thread creation and exit status handling, and reports attach and detach events from the guest thread. The shutdown path releases the TLS blocks allocated for each notified thread. This host executable is single-shot. Upstream process globals, background tasks, fatal exits and host stack ownership still need an app-safe lifecycle before an iPhone diagnostic can call it repeatedly.

The host checksum checker compares the original EXE's full result object with the Windows run. It separately checks the host lifecycle trace against the callback RVAs and DLL entry, expected module order, notification arguments and distinct thread identities. The earlier native reference output verifies TLS and worker values, but provides no timestamped native callback-order trace. The source of the expected lifecycle rules is documented separately. [Windows DLL entry point](https://learn.microsoft.com/en-us/windows/desktop/Dlls/dllmain), [Visual C++ runtime DLL behavior](https://learn.microsoft.com/en-us/cpp/build/run-time-library-behavior)

The first linked Linux execution reached the first DLL TLS callback and stopped at a missing target in the MinGW TLS switch. The offline evaluator now supplies the published lifter's jump-table input for that compiler pattern after validating the read-only table and its destination ranges against the original PE. [Host run](https://github.com/SuperGumka/pocketleague-ios/actions/runs/52163033612/job/161300878491)

The fixture does not import the optional CORE-MATH functions. The host-only link provides rejection functions for those CRT paths, and execution fails if one is reached. On iPhone, the existing upstream 64 GiB guest virtual address reservation, host stack ownership and temporary-file handling also need validation against the app sandbox and 16 KiB host pages. The guest reservation and stack limits are virtual address sizes. The iPhone diagnostic must measure physical footprint separately.

## Runtime shape

Use the existing project and retain its diagnostic entry points. Build on a host from authorized PE inputs. Recover module identities, sections, entry points, ordinary and delayed imports, exports, TLS callbacks and unwind ranges. Generate native objects and a table keyed by guest module and RVA. A runtime resolver should translate only a registered guest address into a statically linked entry or a typed service. PE data pages use a separate memory domain. A missing target or import is a diagnostic failure.

Use x86recomp for offline lifting first. The Linux evaluation already demonstrates its generated-address table on a compiler-produced entry. Use Wine as the behavior reference for the smallest Windows services reached by the original fixture, and retain the existing PocketLeague DXMT, audio and input services. Use rev.ng for independent discovery if x86recomp misses reachable targets. Remill is an instruction-semantics option with a larger integration surface. [Source matrix](THIRD_PARTY_RUNTIME_EVALUATION.md)

## Gate for the original process

1. Compare the experimental attach and detach order with a callback-level trace from the original EXE and DLL on Windows. The unmodified upstream runtime rejects these callback lists.
2. Resolve the real CRT and Kernel32 imports used by the fixture. Keep unresolved services explicit and add per-thread TEB/TLS state, bounded guest heap and handle ownership. Compare file I/O, thread join and termination to Windows.
3. Compile and link the complete generated application into the Apple app using a compatible set of runtime components. Validate the build identity and collected startup state in a signed simulator build and then on iPhone.
4. Once the process gate passes, implement the separate graphical EXE. Its window, D3D11 resources, DXBC, swap chain, worker threads, assets and shutdown need to run through the same guest runtime. Existing standalone graphics and peripheral diagnostics provide reference results.

The first device diagnostic should identify app and fixture revisions, entry RVA, module lifecycle, TLS events, unresolved calls, thread results, and termination. The graphical diagnostic then adds 1-, 5-, and 20-minute reports with displayed frame callbacks, frame-time percentiles, CPU/GPU timings where available, memory, thermal changes, peripheral activity and shutdown.

## Rocket League

General module and process execution, reached instruction and API coverage, and the exact offline startup requirements remain open. The Win32 fixture is original and the private executable audit is used only for the existing categories of requirements. The game was not launched. [Compatibility matrix](EXECUTABLE_AUDIT.md)
