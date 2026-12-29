# Apple A15 runtime optimization

The runtime builds lifted code with Clang O2 and targets Apple A15 for iPhoneOS. Keep the existing graphical fixture and compare the same IPA profile, resolution, frame target, and device thermal state for any change. Measure the input-to-poll and poll-to-Present software timings, display intervals, guest commitment, process footprint and sampled Metal allocations separately.

The prior verified 640 × 360 scene averaged 59.6 display callbacks per second. Ten graphical restarts increased post-run footprint from 20.08 to 20.28 MiB between the first and tenth completed iterations. Those are historical device baselines. This runtime increment has no new physical performance measurements. O3, ThinLTO, NEON lowering, driver cache and pipeline compilation changes require controlled measurements before adoption. [A15 benchmarks](A15_SUSTAINED_PERFORMANCE.md), [Verified graphical baseline](FIRST_GRAPHICAL_FRAME.md)
