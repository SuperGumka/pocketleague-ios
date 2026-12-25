# Status

## Verified on Windows x64

- The synthetic PE has 53 bytes of x86-64 code and an empty directory table. Its native oracle has byte-identical guest code.
- Eight tests passed, including 1,149 differential vectors for both native x86-64 and lifted host code. Vectors cover both branch paths, integer wraparound, SIMD lane results and unaligned read/write guards.
- The freestanding A15-targeted ARM64 ELF passed the same 1,149 cases through Unicorn. See [performance results](PERFORMANCE.md) for the separate host benchmark.
- The A15 lift also cross-compiled to an iOS ARM64 Mach-O object. The object header was verified.
- The D3D11 reference compiled HLSL to DXBC and passed the WARP triangle pixel readback.
- The workspace started empty with no Git metadata or NxNative checkout. The AOT work has its own local repository.

## Remaining verification

The Apple SDK compile and link, signed IPA, ARM64 iOS execution, DXMT-to-Metal readback, and all iPhone measurements are pending. The current environment provides Windows x64 and no configured Mac runner or physical iPhone test connection. The GitHub Actions workflow is checked in locally and has no run result yet.

The Windows Rocket League executable and game data were unavailable. Its current import graph, control-flow recovery, shader compatibility, officially supported offline startup and Free Play behavior are unknown. The synthetic runtime cannot load or launch the game.
