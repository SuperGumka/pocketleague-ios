# Performance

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

No combined-path timing or device result is recorded yet. The code and host ABI/report tests are implemented, but the Xcode runner build and iPhone 13 report have not been independently observed in this workspace. The earlier direct DXMT test and sustained runs do not establish this combined path.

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
