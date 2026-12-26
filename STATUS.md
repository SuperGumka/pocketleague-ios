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
| Apple SDK compile and link | Passed on the GitHub Xcode 27 runner in run 51867917315 |
| IPA packaging | GitHub artifact downloaded and validated as an iPhone ARM64 executable |
| IPA signing and installation | Sideloaded copy launched on the user's iPhone |
| iPhone 13 install and launch | User supplied a screenshot and app diagnostic from iOS 27.3 |
| Direct Metal control | Passed 64 × 64 triangle pixel readback on the iPhone |
| Windows WARP control | Passed again with `python -m scripts.build_d3d11 --emit-dxbc` and exported both shaders |
| DXMT IPA | Built and linked for ARM64 with Xcode 27.3 (27C47), iPhoneOS SDK 27.3, and iOS 18.0 deployment target. The downloaded IPA validated at 4,806,717 bytes. [GitHub run](https://github.com/SuperGumka/pocketleague-ios/actions/runs/51949655930) |
| DXMT device on iPhone | Native bridge built. Installation and device creation await the physical iPhone test |
| DXMT to Metal pixel readback on iPhone | Device evidence pending |
| Rocket League executable | No authorized installation available in this workspace |
| Free Play | Pending |
| Sustained gameplay | Pending |

The user supplied `pocket-diagnostic.json` and a screenshot from the installed app. They show `ARM64 AOT passed 125 cases`, `Metal triangle passed`, RGBA corner `0000ffff`, RGBA center `00ff00ff`, and Apple GPU family 8 support. The record reports iOS 27.3, available process memory of 2,190,408,056 bytes, thermal state 0, Metal allocation of 442,368 bytes, and GPU time of 0.187 ms for this single draw. The app records the generic device model `iPhone`, so the diagnostic file alone does not establish the hardware model. The reported phone is the standard iPhone 13.

The [DXMT workflow](https://github.com/SuperGumka/pocketleague-ios/actions/workflows/dxmt.yml) builds Madeira's pinned iOS Metal backend and adds its D3D11 frontend to a diagnostic build. The probe passes the local system Metal device to the pinned `D3D11CoreCreateDevice` through a minimal offscreen adapter. It verifies the returned device and context with DXMT's private interfaces, loads the exported DXBC, and checks the draw through a mapped D3D11 staging texture. The iPhone DXMT report still needs to be collected. Frame pacing, sustained thermal behavior, Free Play, and Rocket League executable compatibility are unmeasured.

The Windows Rocket League executable and game data were unavailable. Its current import graph, control-flow recovery, shader compatibility, officially supported offline startup and Free Play behavior are unknown. The synthetic runtime cannot load or launch the game.
