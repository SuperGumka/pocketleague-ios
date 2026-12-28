# A15 performance baseline

The compact CPU process ran once in 23.76 ms on iPhone 13. Physical footprint measured 6.49 MiB before and 8.85 MiB after the run. The separate 20-minute offscreen DXMT triangle run completed 59,730 frames in 1,200.013 s, about 49.77 completed frames per second. It called the DXMT idle wait after each frame and had no swap chain. The approximately 20.6 ms median frame-start interval is evidence about the diagnostic scheduler and workload together. [Prior measurements](../PERFORMANCE.md)

The old loop sleeps until each frame start plus its 16.67 ms budget. The report's measured work completion missed zero deadlines, while the frame start intervals exceeded the budget. The updated offscreen diagnostic records wake lateness and elapsed time from wake to the next frame start as separate sample groups. Each group reports its sample count and P50/P95. A new device run is needed to attribute the earlier cadence shortfall.

For the full graphical PE, measure guest updates, submissions, GPU completions and drawable presentation separately. Elapsed time in the submission path includes CPU-side waits. The Metal presented handler supplies display timestamps for drawables that reach the display. P95 and P99 use the measured intervals for the named time series. Define 1% low FPS as the reciprocal of the mean of the slowest 1% of valid displayed-frame intervals, converted to seconds.

The first baseline needs a visible guest loop and smoke run. Profile O2, O3 and ThinLTO against the same source, shader and asset hashes after rendering matches the reference. The integrated scene has no A15 frame-rate, sustained thermal or peak memory results yet.
