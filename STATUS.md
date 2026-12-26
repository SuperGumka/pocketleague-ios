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
| Apple SDK compile and link | Configured on the GitHub Xcode 27 runner |
| IPA packaging | GitHub job validates and uploads `PocketLeague-iPhone` |
| IPA signing | Windows sideloading tool signs with the user's Apple account |
| iPhone 13 install and launch | Pending a paired device |
| DXMT to Metal | Pending native DXMT integration and device test |
| Rocket League executable | No authorized installation available in this workspace |
| Free Play | Pending |
| Sustained gameplay | Pending |

Earlier Actions runs failed to parse the unquoted install command containing `--only-binary=:all:`. The command now uses a YAML block scalar. The iPhone job uploads its IPA before the simulator test. Physical device validation requires installing it via Windows, then collecting the diagnostic record. The iOS app exercises a direct Metal triangle control. DXMT integration remains open.

The Windows Rocket League executable and game data were unavailable. Its current import graph, control-flow recovery, shader compatibility, officially supported offline startup and Free Play behavior are unknown. The synthetic runtime cannot load or launch the game.
