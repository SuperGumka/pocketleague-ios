# Status

## Verified on Windows x64

- The synthetic PE has 53 bytes of x86-64 code and an empty directory table. Its native oracle has byte-identical guest code.
- Eight tests passed, including 1,149 differential vectors for both native x86-64 and lifted host code. Vectors cover both branch paths, integer wraparound, SIMD lane results and unaligned read/write guards.
- The freestanding A15-targeted ARM64 ELF passed the same 1,149 cases through Unicorn. See [performance results](PERFORMANCE.md) for the separate host benchmark.
- The A15 lift also cross-compiled to an iOS ARM64 Mach-O object. The object header was verified.
- The D3D11 reference compiled HLSL to DXBC and passed the WARP triangle pixel readback.
- The workspace started empty with no Git metadata or NxNative checkout. The AOT work has its own local repository.
- Eight report-checker tests pass locally on Windows with Python 3.12.10. They cover numeric Objective-C flags, invalid JSON/shapes, wrong backend, fallback, absent samples, non-finite timing and incomplete runs.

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
| DXMT IPA | Built and linked for ARM64 with Xcode 27.3, iPhoneOS SDK 27.3, and iOS 18.0 deployment target. The sustained-load IPA validated at 4,823,294 bytes. [GitHub run](https://github.com/SuperGumka/pocketleague-ios/actions/runs/51955429452) |
| DXMT device on iPhone | Passed on the user's iPhone 13, iOS 27.3, Apple A15 GPU; DXMT private Metal device/context interfaces verified |
| DXMT to Metal pixel readback on iPhone | Passed with DXMT feature level 11.0, DXBC shaders, mapped readback, and exact corner `0000ffff` / center `00ff00ff` pixels at zero tolerance; fallback was not attempted |
| DXMT sustained-load IPA | GitHub Xcode 27.3 build, link and package passed. Artifact source revision is `33d3b79be3e061483b067ddf50243f6776112334`; local IPA validation passed |
| DXMT 1 / 5 / 20 minute device runs | All three completed on `iPhone14,5` (Apple A15 GPU), iOS 27.3. All reports passed the v2 checker; measured results are in [PERFORMANCE.md](PERFORMANCE.md) |
| Combined AOT-to-DXMT synthetic integration | Implementation and host-side ABI/report tests added. The GitHub Xcode build and iPhone 13 run are pending; no integrated device pass is claimed yet |
| DXMT GPU timing and actual presents | Unavailable in this offscreen probe; Metal System Trace requires a Mac, and there is no DXMT swap chain or present call |
| Rocket League executable | No authorized installation available in this workspace |
| Free Play | Pending |
| Sustained gameplay | Pending |

The user supplied `pocket-diagnostic.json` and a screenshot from the installed app. They show `ARM64 AOT passed 125 cases`, `Metal triangle passed`, RGBA corner `0000ffff`, RGBA center `00ff00ff`, and Apple GPU family 8 support. The record reports iOS 27.3, available process memory of 2,190,408,056 bytes, thermal state 0, Metal allocation of 442,368 bytes, and GPU time of 0.187 ms for this single draw. The app records the generic device model `iPhone`, so the diagnostic file alone does not establish the hardware model. The reported phone is the standard iPhone 13.

The [DXMT workflow](https://github.com/SuperGumka/pocketleague-ios/actions/workflows/dxmt.yml) builds Madeira's pinned iOS Metal backend and adds its D3D11 frontend to a diagnostic build. The probe passes the local system Metal device to the pinned `D3D11CoreCreateDevice` through a minimal offscreen adapter. It verifies the returned device and context with DXMT's private interfaces, loads the exported DXBC, and checks the draw through a mapped D3D11 staging texture. The user supplied a passing report from source revision `b0aae30a16c65801e7b6f7a8da4fabe1b56c279b` with HRESULT `0x00000000`, DXMT revision `894091fc2525a7f3efb711a8f49a7ba0529c0d03`, 5,193,728 Metal allocation bytes, 10,520,224 process footprint bytes, and thermal state 0 at capture. The report's model string is generic (`iPhone`); the user identifies the device as iPhone 13. This validates the diagnostic D3D11-to-DXMT-to-Metal triangle path on the phone.

The new app revision retains that pixel test and adds foreground-only 1, 5 and 20 minute runs. Each uses one verified DXMT device/context, a stable 512 × 512 offscreen target, eight draws per frame, and a 60 Hz target. It samples CPU submission time, DXMT `WaitUntilGPUIdle` duration, offscreen frame intervals, completion deadline misses, allocation, process footprint, thermal state, UIKit memory warnings and UI display-link callback gaps every five seconds. The stop button and app lifecycle observer end the run after the current frame and write a version 2 report. The timing checker has eight local passing cases. GitHub Xcode build and IPA validation passed, and the user supplied completed reports for all three durations. They measured 49.6–49.8 completed frames per second with median five-second-window frame intervals near 20.6 ms, despite the 60 Hz target; there were zero over-budget render-to-idle work events. All samples stayed at thermal state 0, with no memory warnings, lifecycle interruptions, or DXMT errors. See [PERFORMANCE.md](PERFORMANCE.md) for per-run memory and timing. GPU-only frame time is unavailable without an Xcode Metal System Trace on a Mac; actual DXMT presented/dropped counts are not applicable because this offscreen diagnostic has no swap chain. Free Play and Rocket League executable compatibility remain unmeasured.

The combined integration's device report is separate from the direct DXMT and sustained reports. After installing the new IPA, retrieve `pocket-aot-dxmt-report.json` from the app's Files container and run `python -m scripts.check_aot_dxmt_report pocket-aot-dxmt-report.json`. Return that report and a screenshot showing the combined status. The device test can pass only if the generated guest makes one verified bridge call, DXMT reports its Metal interfaces, no fallback was attempted, and mapped pixels match exactly.

The Windows Rocket League executable and game data were unavailable. Its current import graph, control-flow recovery, shader compatibility, officially supported offline startup and Free Play behavior are unknown. The synthetic runtime cannot load or launch the game.
