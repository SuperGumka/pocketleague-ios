# Full PE runtime integration

The signed process profile now has a [runtime manifest and module lifecycle](DYNAMIC_MODULE_RUNTIME.md). The host stress mode can reclaim a guest and launch another within the same process. [Restart results](RUNTIME_RESTART_VALIDATION.md)

The evaluation builds an original Windows process and independent DLL, runs them under the native Windows loader as the reference, and submits the same source-built modules to the pinned x86recomp lifter. The compact profile ran the original PE entry on iPhone 13 and passed the normal and controlled failure modes. The [graphical PE milestone](FULL_GRAPHICAL_PE_EXECUTION.md) uses the same compact runtime.

## Experimental host process profile

The host workflow applies an overlay to a clean checkout of x86recomp `1c90fe3`. It links upstream's generated table and ordinary PE entry against its existing loader, guest memory, x64 ABI and Win32/UCRT libraries. It runs only the original Windows reference EXE and DLL verified by the workflow.

The profile validates TLS callback destinations in the compiled table, binds static DLL imports, and attaches dependencies before the EXE entry. The EXE and DLL callback invocations use module handles, the Windows notification reason and the reserved argument. Existing guest thread objects own separate CPU state, guest stacks and TLS. The overlay supplies x64 thread creation and exit status handling, and reports attach and detach events from the guest thread. The shutdown path releases the TLS blocks allocated for each notified thread. This host executable is single-shot. Upstream process globals, background tasks, fatal exits and host stack ownership still need an app-safe lifecycle before an iPhone diagnostic can call it repeatedly.

The native Windows debugger trace records the 24 loader notifications through the five callback addresses and the DLL entry point. The separate CRT calls to TLS functions also appear in the raw trace. The host checker compares the full result object and the loader notification sequence, accounting for the different load addresses and thread IDs. It verifies the module arguments, callback RVAs, DLL entry RVA, reserved arguments and distinct main and worker identities. [PE TLS callback format](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format#tls-callback-functions), [Windows DLL entry point](https://learn.microsoft.com/en-us/windows/desktop/Dlls/dllmain)

The first linked Linux execution stopped at a missing target inside the MinGW TLS switch. The offline evaluator supplies the lifter's jump-table input after validating the read-only table and its destination ranges against the original PE. With that input Ubuntu ran the original PE to completion, matched the full result with sum 94 and all 24 native Windows loader events, and returned the expected statuses for controlled initialization and worker failures. [Passing host run](https://github.com/SuperGumka/pocketleague-ios/actions/runs/52164463932/job/161305785253)

The equivalent ARM64 macOS executable also matched all 24 Windows loader events and passed the normal and controlled failure modes. The same runner compiled the overlay sources against the iPhoneOS SDK. These checks cover full execution on an Apple host and iPhoneOS compilation. [Apple ARM64 validation](https://github.com/SuperGumka/pocketleague-ios/actions/runs/52164725037/job/161306169940)

The fixture does not import the optional CORE-MATH functions. The fixture profile links rejection functions for those CRT paths, and execution fails if one is reached.

The first device report on iOS 27.3 matched its Windows fixture hashes and stopped before the PE entry with “cannot reserve the guest arena.” That build requested a 64 GiB guest address range and a same-size inaccessible guard. The compact profile uses 256 MiB for the guest and 256 MiB for the guard. It relocates the EXE and DLL to 32 MiB and 64 MiB respectively and verifies these bases in the host trace. This is reserved address space. The device report measures physical footprint separately.

## Physical iPhone diagnostic

The retried GitHub workflow passed the compact runtime comparison on macOS and packaged the replacement iPhoneOS diagnostic. The iPhone 13 report on iOS 27.3 matched both Windows fixture hashes, sum 94, and all 24 Windows loader events. The guest worker and process each returned 0. The phone used 16 KiB host pages, and the report recorded no JIT or fallback. [Verified IPA](https://github.com/SuperGumka/pocketleague-ios/actions/runs/52327626524/artifacts/18081385456)

Both controlled failure reports came from the same IPA. The initialization failure ran the DLL attach and detach notifications, stopped before the EXE entry point, and returned 1114. The thread failure entered the EXE, rejected worker creation, ran EXE and DLL detach notifications, and returned 3.

Sideload the compact IPA using the same signing workflow as the earlier diagnostics. Open **PocketLeague Process**, choose **Run once**, and use **Share report** to export **pocket-full-x86recomp-process-report.json**. To test either controlled failure, quit the app and reopen it before choosing the mode. Keep the report from each run.

Run the report checker below after extracting **PocketLeague-Windows-oracle** from the same workflow run into **out/windows-reference**.

    python -m scripts.check_x86_process --compact --device-report pocket-full-x86recomp-process-report.json --reference out/windows-reference

The report includes the EXE and DLL hashes, the guest result, lifecycle trace, elapsed time, memory footprint snapshots, and thermal states. Peak footprint, per-stage timings and the in-app 100- and 1,000-run modes need a resettable runtime.

## Runtime shape

Use the existing project and retain its diagnostic entry points. Build on a host from authorized PE inputs. Recover module identities, sections, entry points, ordinary and delayed imports, exports, TLS callbacks and unwind ranges. Generate native objects and a table keyed by guest module and RVA. A runtime resolver should translate only a registered guest address into a statically linked entry or a typed service. PE data pages use a separate memory domain. A missing target or import is a diagnostic failure.

Use x86recomp for offline lifting first. The Linux evaluation already demonstrates its generated-address table on a compiler-produced entry. Use Wine as the behavior reference for the smallest Windows services reached by the original fixture, and retain the existing PocketLeague DXMT, audio and input services. Use rev.ng for independent discovery if x86recomp misses reachable targets. Remill is an instruction-semantics option with a larger integration surface. [Source matrix](THIRD_PARTY_RUNTIME_EVALUATION.md)

## Gate for the original process

1. Reproduce the 24-event native Windows loader trace in the experimental runtime. The unmodified upstream runtime rejects these callback lists.
2. Resolve the real CRT and Kernel32 imports used by the fixture. Keep unresolved services explicit and add per-thread TEB/TLS state, bounded guest heap and handle ownership. Compare file I/O, thread join and termination to Windows.
3. Compile and link the complete generated application into the Apple app using a compatible set of runtime components. Validate the build identity and collected startup state in a signed simulator build and then on iPhone.
4. Once the process gate passes, implement the separate graphical EXE. Its window, D3D11 resources, DXBC, swap chain, worker threads, assets and shutdown need to run through the same guest runtime. Existing standalone graphics and peripheral diagnostics provide reference results.

The first device diagnostic should identify app and fixture revisions, entry RVA, module lifecycle, TLS events, unresolved calls, thread results, and termination. The graphical diagnostic then adds 1-, 5-, and 20-minute reports with displayed frame callbacks, frame-time percentiles, CPU/GPU timings where available, memory, thermal changes, peripheral activity and shutdown.

The original graphical fixture in [fixture_graphics.cpp](../experiments/pe_runtime/fixture_graphics.cpp) uses native Windows WARP as its reference. It creates a hidden window with a DXGI swap chain, clears red, green and blue, and checks a center pixel before each Present call. The Windows test verified all three readbacks and logged three occluded Present calls. To run it through the same x86recomp process, the next boundary is the Win32 window handle and guest COM vtables for the D3D11 device, immediate context, surface and swap chain. Those methods can reuse the existing DXMT device and attached Metal layer. The fixture still needs to exercise DXBC rendering and the guest audio and controller adapters in that process.

## Rocket League

General module and process execution, reached instruction and API coverage, and the exact offline startup requirements remain open. The Win32 fixture is original and the private executable audit is used only for the existing categories of requirements. The game was not launched. [Compatibility matrix](EXECUTABLE_AUDIT.md)
