# Roadmap

- [ ] Verify the new Win64 loader, memory, synchronization and exception fixture on iPhone 13.
- [ ] Extend the signed module runtime to handle delay imports and late dependencies with TLS, using differential tests.
- [ ] Validate the existing lifecycle and sustained-performance modes before broader optimization.

## Milestone 1 · Synthetic execution and graphics

- [x] Establish the AOT workspace and evaluate candidate repos at pinned revisions.
- [x] Run a synthetic x86-64 PE lift against a native x86-64 oracle and an independent arithmetic reference.
- [x] Cross-compile ARM64 and verify arithmetic, memory, direct calls, branches and SSE2 semantics in emulation.
- [x] Validate a D3D11 DXBC triangle through Windows WARP.
- [x] Run the signed AOT/ABI diagnostics and linked synthetic process startup on iPhone 13.
- [x] Verify synthetic D3D11 → DXMT → Metal offscreen readback and sustained-load counters on iPhone 13.
- [x] Verify visible DXGI presentation with an original linked fixture on iPhone 13.
- [x] Verify Data Frog X3 face buttons, sticks, D-pad and reconnection on iPhone 13.
- [x] Verify audible playback of the generated test tone on iPhone 13.

## Milestone 2 · Authorized title feasibility

- [x] Build and run the original Windows CRT, DLL, TLS, thread and file I/O reference.
- [x] Evaluate pinned x86recomp offline PE and DLL lifting and a linked leaf through its generated dispatch table on Ubuntu.
- [x] Link the x86recomp control into an ARM64 iPhoneOS Mach-O using the Apple SDK.
- [x] Verify that the offline lift emits dispatch destinations for all five TLS callbacks in the original EXE and DLL.
- [x] Add an experimental x86recomp overlay for static module startup, linked TLS callbacks and x64 guest thread and CRT services.
- [x] Run the unchanged EXE and DLL from the PE entry on Ubuntu. Compare the full result and loader events with Windows and verify the worker lifecycle.
- [x] Package the linked ARM64 iPhoneOS fixture in a sideload IPA for single runs and controlled failures.
- [x] Verify the single full-process run on iPhone 13 against the native Windows reference.
- [x] Verify the controlled initialization and thread failures on iPhone 13.
- [ ] Reset the process runtime between in-app executions and verify the 100- and 1,000-run modes.
- [x] Build the original indexed, textured scene and validate the native Windows WARP reference.
- [x] Run its translated PE on Linux x64 and ARM64 through asset loading, guest window creation and D3D11 request validation.
- [x] Implement the graphical PE's guest window binding and D3D11/DXGI calls through the existing DXMT device and Metal surface.
- [x] Verify the 12-frame reference and 10-second scene on iPhone 13 with matching reports and visual evidence.
- [x] Verify controller-driven guest camera input and guest audio during rendering on iPhone 13.
- [x] Verify ten graphical executions within one launch on iPhone 13.
- [x] Verify both controller sticks and controller reconnect during the same guest run.
- [ ] Verify remaining exposed controller controls.
- [ ] Verify lifecycle recovery, longer frame pacing and thermal behavior, and 100 graphical restarts.

Run the [integrated diagnostics](docs/INTEGRATED_RUNTIME.md) and review the [compatibility gaps](docs/REMAINING_COMPATIBILITY_GAPS.md) before extending fixture coverage.

- [x] Map the archived private executable audit to the tested capabilities in the [readiness matrix](docs/EXECUTABLE_AUDIT.md).
- [x] Compare one isolated bounded indexed load with native Windows x64 and ARM64 emulation.
- [ ] Obtain authoritative evidence for the audited build's supported offline startup path and required launcher state.
- [ ] Compare an original two-target indexed dispatch fixture and a bounded two-module startup dependency, including error cases. Use confirmed startup evidence to select additional ABI and service coverage.
- [x] Verify explicit synthetic regular and delay ordinal import resolution and rejection cases.
- [ ] Establish the required Windows process, module, TLS and ABI semantics and signed AOT coverage for the supported startup path.
- [ ] Run a controlled, officially supported offline startup test after the prerequisite evidence and runtime support are in place.
- [ ] Verify Free Play, audio, physics and controller behavior.
- [ ] Measure sustained gameplay and thermal behavior.

## After the offline milestone

Measure 60 FPS feasibility, frame pacing, residency and thermal behavior. Prototype versioned texture and shader caches, an original SwiftUI launcher, data import and performance settings. Evaluate differential updates, LAN between phones and with PCs, and authorized official-service compatibility after the offline path is stable.
