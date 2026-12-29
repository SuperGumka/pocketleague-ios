# Performance

The runtime foundations increment keeps the O2 A15 baseline. Compare it with the same fixture and benchmark configuration before selecting code-generation or runtime optimizations. [A15 runtime optimization](docs/A15_RUNTIME_OPTIMIZATION.md)

The full-process x86recomp run generated 1,062 entries covering 67,473 instructions. The compact fixture matched the Windows result and loader events on iPhone 13 with iOS 27.3. The single run took 23.76 ms. Physical process footprint measured 6.49 MiB before and 8.85 MiB after the run. Thermal state was 0 at both samples. Peak footprint, startup time in isolation, and repeated execution remain unmeasured. [A15 measurement plan](docs/A15_OPTIMIZATION.md)

The [DXGI presentation diagnostic](docs/DXGI_PRESENTATION.md) records accepted DXGI submissions and Metal display intervals separately for a short, paced color-clear fixture. On iPhone 13, the 10-second run recorded 97 successful `Present` calls and 96 positive Metal display timestamps; the 95 measured intervals had a 100.06 ms median and 103.05 ms mean. Thermal state remained 0 at both endpoints. The [A15 performance baseline](docs/A15_PERFORMANCE_BASELINE.md) tracks these separate diagnostics and the missing measurements for integrated guest rendering.

On iPhone 13, the 500 ms audio fixture logged 558 ms between the player start and completion events. The controller report logged 375 events after reconnecting. Both diagnostics timestamp app events against system uptime. Audio and input latency remain unmeasured.

The two fixed indirect-call cases are correctness diagnostics. Their return values, bridge-call checks, and invalid-target rejection provide no device timing or peak memory measurements.

The linked floating-point, callback and unwind cases check correctness. The unwind report gives the native stack-pointer advance in bytes.

## Larger linked AOT fixture

Original PE workers were generated in 4, 12 and 24 separate translation units. Each has one direct nested call and one statically recovered indirect bridge call. The PE relocation pass verified exactly three DIR64 entries per worker at the preferred base and at a base 2 MiB higher. The linked test checked both table views, rejected an altered target, and called the native-linked worker for a positive and deliberate negative result.

Single runs on Windows x64 with Python 3.12.10, Capstone 5.0.6, Zig 0.15.2 and Unicorn 2.1.4. Times are wall clock. Lift includes PE validation, two inert preparations and C output. Compile is the sum of separate ARM64 compiler invocations. Link is a separate ELF link. The emulator test includes setup, and the native test includes child process startup. Peak build memory was not collected.

| Workers | Opt | PE bytes | C bytes | Lift ms | ARM64 compile s | Link s | Object bytes | ELF bytes | ELF text bytes | Emulated test ms | Native test ms |
| ---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 4 | O0 | 2560 | 6514 | 5.56 | 0.837 | 0.138 | 42232 | 1004872 | 126848 | 7.07 | 38.58 |
| 4 | O2 | 2560 | 6514 | 5.26 | 0.634 | 0.136 | 39336 | 19072 | 996 | 1.85 | 20.42 |
| 12 | O0 | 3584 | 18992 | 14.26 | 1.988 | 0.183 | 100728 | 1034632 | 135200 | 10.84 | 38.23 |
| 12 | O2 | 3584 | 18992 | 13.45 | 2.059 | 0.178 | 91448 | 41632 | 1604 | 2.42 | 38.53 |
| 24 | O0 | 5632 | 37760 | 26.91 | 3.864 | 0.231 | 188512 | 1079304 | 147728 | 18.62 | 39.81 |
| 24 | O2 | 5632 | 37760 | 26.19 | 4.128 | 0.222 | 169624 | 75504 | 2516 | 2.87 | 38.35 |
| 24 | O2 ThinLTO | 5632 | 37760 | 27.91 | 3.119 | 0.182 | 346068 | 78064 | 3612 | 5.31 | 37.52 |

All rows passed. The O0 ELF sizes include compiler runtime and debug sections. The ThinLTO object column counts intermediate bitcode containers. The fixtures repeat one bounded pattern, so these numbers do not estimate game build sizes or runtime performance. Reproduce with `python -m scripts.large_aot benchmark` and `python -m scripts.large_aot benchmark --count 24 --opt O2 --thin-lto`.

### Xcode IPA size comparison

GitHub [run 51986442213](https://github.com/SuperGumka/pocketleague-ios/actions/runs/51986442213) used Xcode 27.3 (27C47), iPhoneOS SDK 27.3, ARM64 and iOS 17.0 deployment. The same runner built a 17,731-byte baseline IPA with the larger fixture feature disabled. The table changes the optimization setting only for the larger fixture objects. The final app link invocation also compiles two Objective-C sources, so its time includes that work. These are single cold/warm runner observations, not stable timing estimates.

| Workers | Opt | Lift ms | Fixture compile s | App link invocation s | Fixture Mach-O objects, B | App executable, B | IPA, B | IPA delta, B |
| ---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 4 | O0 | 14.59 | 0.255 | 0.874 | 12072 | 97320 | 21044 | +3313 |
| 4 | O2 | 3.90 | 0.235 | 0.910 | 5848 | 96872 | 20034 | +2303 |
| 12 | O0 | 8.77 | 1.077 | 1.217 | 28728 | 114488 | 21760 | +4029 |
| 12 | O2 | 7.84 | 0.544 | 0.854 | 11432 | 97176 | 20340 | +2609 |
| 24 | O0 | 86.30 | 6.364 | 3.334 | 53728 | 115680 | 22627 | +4896 |
| 24 | O2 | 18.24 | 1.299 | 1.147 | 19824 | 97624 | 20738 | +3007 |

The standard 12-worker O2 package passed IPA validation. The corresponding ad hoc signed ARM64 Simulator app reported 24 calls and checksum 3858. A user-supplied iPhone 13 (`iPhone14,5`) report on iOS 27.3 matched build `803c16f` and the IPA's fixture identity. It recorded the same 24 calls and checksum 3858. The single fixture run took about 1.17 µs. Process footprint was 5,244,504 bytes at both the before and after samples. These are one elapsed-time measurement and two whole-process memory samples. They do not measure peak memory or sustained workload performance.

## Synthetic baseline on Windows x64

Local run on 2026-12-26 using Python 3.12.10 and Zig 0.15.2. Each variant ran one warmup, then 21 timed batches of 250,000 native C iterations with a checksum of 3. An iteration includes input variation, the lifted guest and a read of its output. Timing is wall-clock and includes native loop overhead. Binary size is the full host DLL, including compiler-generated sections and alignment.

| Build | p50 ns/iteration | p95 ns/iteration | DLL bytes |
| --- | ---: | ---: | ---: |
| O0 | 172.810 | 176.842 | 574,464 |
| O2 | 6.974 | 7.151 | 12,800 |
| O3 | 6.978 | 7.139 | 12,800 |
| Os | 13.012 | 13.207 | 9,728 |
| O2 + ThinLTO | 1.399 | 1.402 | 12,288 |

ThinLTO can inline across the tiny generated function and benchmark harness, changing how much work is optimized into the loop. The samples measure this fixture only. In one local build the lift took about 7 ms, and the A15-targeted ARM64 O2 ELF linked in approximately 2.43 seconds with a cold target cache. The O2 ELF was 4,176 bytes and the O2 ThinLTO ELF was 4,184 bytes. Both passed 1,149 vectors in the optional emulation harness. Process memory, native A15 timing and Remill comparison remain unmeasured.

Retain O2 as the baseline. Compare O2, O3, size optimization and ThinLTO on-device across interleaved runs. Probe PGO with representative profiles after capturing a stable gameplay workload and report profile coverage and object size. Keep floating-point behavior strict and verify sign, NaN, rounding and underflow before allowing any local math transformations. [Clang ThinLTO](https://clang.llvm.org/docs/ThinLTO.html), [Clang PGO](https://clang.llvm.org/docs/UsersManual.html#profile-guided-optimization)

## Device acceptance

The user-supplied iOS 27.3 diagnostic reports one 64 × 64 direct Metal draw with a 0.187 ms GPU command-buffer interval and 442,368 bytes of Metal allocation. It reports 2,190,408,056 bytes of available process memory and thermal state 0. These are point samples from the diagnostic app. The record has no process footprint, repeated frame timing, or DXMT workload.

The user's iPhone 13 report confirms DXMT device/context interfaces, DXBC shader creation, mapped staging readback, and exact corner `0000ffff` / center `00ff00ff` pixels at zero channel tolerance on iOS 27.3 and an Apple A15 GPU. At that capture, it reported 5,193,728 Metal allocation bytes, 10,520,224 process footprint bytes, and thermal state 0. This is a single diagnostic draw and memory snapshot; it contains no repeated frame timing or sustained thermal measurement.

## DXMT repeated offscreen diagnostic

## Combined AOT-to-DXMT integration

The combined test is a correctness gate, not a performance benchmark. Its original fixture is statically lifted from x86-64 PE to C and compiled into the iPhone ARM64 app. It calls a fixture-mapped C bridge with an operation, vertex count, marker, and pointer to vertex data. The bridge passes that data to `ID3D11Device::CreateBuffer`, creates DXBC shaders and a render target through the pinned DXMT D3D11 frontend, and validates mapped pixel readback. The app writes `pocket-aot-dxmt-report.json`; host-side report validation is available through `python -m scripts.check_aot_dxmt_report REPORT.json`.

The user-supplied combined report for `d2f43f7` passed the local checker on iPhone 13 / iOS 27.3. It recorded exact readback without fallback and 5,193,728 bytes of Metal allocation. The report contains no frame timing. The [executable audit](docs/EXECUTABLE_AUDIT.md) records the current unknowns for game IPA size and iPhone memory.

The new DXMT load control uses a 512 × 512 RGBA8 target, one stable triangle pipeline, eight triangle draws per frame, a 60 Hz target cadence, and 1, 5 or 20 minute durations. DXMT flushes and waits for its GPU queue after each frame, then waits out the remainder of the 16.67 ms target interval. A missed deadline means the measured offscreen work from frame start through DXMT idle completion exceeded 16.67 ms; it does not mean a presented frame was dropped. `frame_interval` is the steady-clock start-to-start interval and includes the pacing wait.

Five-second report samples contain p50/p95 CPU submission time around clear, eight D3D11 draw calls and flush; p50/p95 duration of `IMTLD3D11DeviceContext::WaitUntilGPUIdle`; and p50/p95/p99 offscreen frame intervals. The wait includes synchronization overhead, so it is not GPU-only time. The app samples `MTLDevice.currentAllocatedSize`, `TASK_VM_INFO.phys_footprint`, `NSProcessInfo.thermalState`, UIKit memory-warning notifications, and `CADisplayLink` callbacks. It reports five-second sampled peaks for Metal allocation and process footprint. Display callback gaps are estimates for the app UI and are not DXMT presentation measurements.

### User-supplied iPhone 13 sustained runs

All three version 2 reports passed `python -m scripts.check_dxmt_report`. They identify hardware `iPhone14,5`, Apple A15 GPU, iOS 27.3, source revision `33d3b79be3e061483b067ddf50243f6776112334`, DXMT revision `894091fc2525a7f3efb711a8f49a7ba0529c0d03`, verified DXMT/Metal interfaces, no fallback, and the exact triangle pixel check. Frame rate below is completed frames divided by the report's actual workload duration. Frame-interval values are the medians across the five-second-window p50 and p95 summaries, not pooled raw-frame percentiles.

| Requested duration | Actual duration | Completed frames | Average completed FPS | Median window p50 interval | Median window p95 interval | Peak sampled Metal allocation | Peak sampled process footprint |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 min | 60.008 s | 2,982 | 49.693 | 20.603 ms | 20.672 ms | 6,193,152 B | 18,613,920 B |
| 5 min | 300.002 s | 14,894 | 49.646 | 20.607 ms | 20.672 ms | 5,849,088 B | 21,087,904 B |
| 20 min | 1,200.013 s | 59,730 | 49.774 | 20.609 ms | 20.672 ms | 5,849,088 B | 21,513,888 B |

Across the three runs, median five-second-window CPU submission p50 was 0.0150–0.0161 ms and DXMT completion-wait p50 was 1.0473–1.0556 ms. Maximum reported five-second-window frame-interval p99 was 20.769 ms. Each run recorded zero work-completion deadline overruns, zero UIKit memory warnings, zero lifecycle interruptions, no DXMT errors, thermal state 0 throughout, and no thermal transitions. The display-link callback-gap estimates were 2, 8 and 15 for the 1, 5 and 20 minute runs.

The requested 60 Hz cadence was not reached: completed-frame throughput was about 49.6–49.8 FPS and median window frame intervals were about 20.6 ms. Zero work-completion deadline overruns means each measured D3D11 submission through DXMT idle wait finished within 16.67 ms; it does not mean the frame-start cadence met 60 Hz. GPU-only frame time remains unavailable because the D3D11 context does not expose a matching per-command-buffer Metal interval. DXMT presented/dropped counts are not applicable because this diagnostic is offscreen and has no swap chain. These results describe only this fixed triangle workload, not gameplay.

- Initial goal is stable 30 FPS offline Free Play at roughly 1280 × 720 internal resolution, correct audio, physics and controller behavior, and no memory termination over 30 minutes. Frame budget is about 33.3 ms.
- Long-term goal is sustained 60 FPS with acceptable quality and thermal behavior. Frame budget is about 16.7 ms.
- Capture average FPS, p50/p95/p99 frame times, CPU and GPU time, peak footprint, Metal allocations and thermal transitions. Note OS, build, render scale, device preset, ambient temperature and whether the shader cache was cold.
- Use Instruments with Game Performance, Metal System Trace and memory profiling. Test memory pressure with bounded caches, on-demand data, short-lived intermediate texture allocations and limited shader compilation concurrency. Record pressure warnings and jetsam diagnostics where available.

For a frame CSV capture, `python -m scripts.summarize_frames private/run.csv` calculates throughput and percentiles. Use `frame_ms` per frame and optional `cpu_ms`, `gpu_ms`, `footprint_bytes`, `metal_bytes` and `thermal_state` columns.
## Graphical PE first-frame instrumentation

The integrated interactive run recorded 329 positive Metal display callbacks in 5.62 seconds and a sampled peak process footprint of 70.86 MiB. The ten-run graphical restart test sampled a 75.35 MiB peak. Post-run footprint moved from 20.08 MiB after the first restart to 20.28 MiB after the tenth. These runs cover interactive operation and short restart behavior. [Device results](docs/INTEGRATED_RUNTIME.md), [Restart evidence](docs/RUNTIME_RESTART_VALIDATION.md)

The [A15 sustained benchmark](docs/A15_SUSTAINED_PERFORMANCE.md) adds configurable duration, resolution, frame targets, and display-interval statistics. The longer physical tests are pending.

On iPhone 13 running iOS 27.3, the 640 × 360 reference recorded a first accepted Present at 31.8 ms and its first positive Metal display callback at 134.2 ms. Peak sampled process footprint was 64.1 MiB. The continuous run recorded 605 accepted Presents and 602 display callbacks over 10.10 seconds of app elapsed time, approximately 59.6 callbacks per second. Its first display callback arrived at 103.9 ms and peak sampled footprint was 63.5 MiB. The reference and continuous runs spent 0.205 ms and 0.411 ms, respectively, in synchronous shader creation calls. Deferred Metal pipeline compilation and frame interval percentiles remain unmeasured. [First-frame diagnostic](docs/FIRST_GRAPHICAL_FRAME.md)
