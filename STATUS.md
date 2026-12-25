# Status

## Verified on Windows x64

- The synthetic PE has 53 bytes of x86-64 code and an empty directory table. Its native oracle has byte-identical guest code.
- Eight tests passed, including 1,149 differential vectors for both native x86-64 and lifted host code. Vectors cover both branch paths, integer wraparound, SIMD lane results and unaligned read/write guards.
- The freestanding A15-targeted ARM64 ELF passed the same 1,149 cases through Unicorn. See [performance results](PERFORMANCE.md) for the separate host benchmark.
- The A15 lift also cross-compiled to an iOS ARM64 Mach-O object. The object header was verified.
- The D3D11 reference compiled HLSL to DXBC and passed the WARP triangle pixel readback.
- The workspace started empty with no Git metadata or NxNative checkout. The AOT work has its own local repository.

## Remaining verification

| Gate | State |
| --- | --- |
| AOT fixture | Passed locally on Windows x64 and ARM64 emulation as recorded above |
| Apple SDK compile and link | Pending macOS execution |
| IPA packaging | Scripted, pending macOS execution |
| IPA signing | Scripted for a local identity and profile, pending signing credentials |
| iPhone 13 install and launch | Pending a paired device |
| DXMT to Metal | Pending native DXMT integration and device test |
| Rocket League executable | No authorized installation available in this workspace |
| Free Play | Pending |
| Sustained gameplay | Pending |

This Windows environment has no configured Mac runner or physical iPhone test connection. GitHub Actions runs 51865161580 and 51866033529 failed before scheduling jobs, so they provide no Apple SDK link evidence. Repository Actions are enabled. The pre-job failure reason remains unresolved. The iOS app exercises a direct Metal triangle control. It does not call DXMT.

The Windows Rocket League executable and game data were unavailable. Its current import graph, control-flow recovery, shader compatibility, officially supported offline startup and Free Play behavior are unknown. The synthetic runtime cannot load or launch the game.
