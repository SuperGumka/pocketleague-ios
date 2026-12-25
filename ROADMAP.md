# Roadmap

## Milestone 1 · Synthetic execution and graphics

- [x] Establish the AOT workspace and evaluate candidate repos at pinned revisions.
- [x] Run a synthetic x86-64 PE lift against a native x86-64 oracle and an independent arithmetic reference.
- [x] Cross-compile ARM64 and verify arithmetic, memory, direct calls, branches and SSE2 semantics in emulation.
- [x] Validate a D3D11 DXBC triangle through Windows WARP.
- [ ] Build and run the diagnostics app on an ARM64 iOS device. Record the self-test, Metal readback, thermal state and memory.
- [ ] Run the synthetic D3D11 triangle through DXMT and Metal on the target device. Verify pixel output, object lifetime, GPU allocation and rendering overhead.

## Milestone 2 · Authorized title feasibility

- Capture the executable version, PE directories, imported modules and offline launcher behavior from an authorized installation.
- Test coverage for the title's instruction mix, control flow, ABI boundaries, runtime services, DXBC and texture formats using small independent fixtures.
- Compare C and Remill lifts using the same fixtures, compiler settings and measurement procedure.
- Attempt an officially documented offline launch only after the runtime can satisfy the selected build's requirements. Record any mandatory dependency on DRM, authentication, anti-cheat or incompatible platform services as a blocker.
- Verify menu, Free Play, audio, physics, Data Frog X3 controls and a sustained 30-minute session.

## After the offline milestone

Measure 60 FPS feasibility, frame pacing, residency and thermal behavior. Prototype versioned texture and shader caches, an original SwiftUI launcher, data import and performance settings. Evaluate differential updates, LAN between phones and with PCs, and authorized official-service compatibility after the offline path is stable.
