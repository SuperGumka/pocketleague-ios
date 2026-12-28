# Full Graphical PE — First Frame

For subsequent interactive and restart builds, use the [integrated runtime test instructions](INTEGRATED_RUNTIME.md).

The first sideload IPA was built on GitHub Actions at `563487b`. The hosted Windows reference and both Linux linked-runtime checks passed. The downloaded ARM64 IPA passed archive validation and contained all eight files from the exact Windows fixture artifact. [Hosted build and artifacts](https://github.com/SuperGumka/pocketleague-ios/actions/runs/52382848663)

## Verified on iPhone 13

Both reports from iOS 27.3 matched that IPA, the pinned DXMT and x86recomp revisions, and all eight fixture files. Both runs completed at 640 × 360 with two original DXBC shaders, exit code 0, and zero forced COM releases. Neither run used JIT, an interpreter, or a fallback.

| Mode | Guest frames | Indexed draws | Accepted Presents | Display callbacks | First display callback |
| --- | ---: | ---: | ---: | ---: | ---: |
| 12-frame reference | 12 | 24 | 12 | 8 | 134.2 ms |
| 10-second scene | 605 | 1,210 | 605 | 602 | 103.9 ms |

The reference readback matched Windows WARP exactly for both sampled pixels, `ffc27532` on the cube and `ff09121c` on the background. The screen recording shows the orange and blue checkerboard cubes with the completed reference run ID `19127BF5` at 0:03.2. The cubes rotate and the counter advances in smoke run `028FF0DD` from 0:16.1 through 0:22.6. At 0:24.6, the app shows that run's final counts. The 10-second report provides frame counts across the run. Frame intervals, longer thermal behavior, controller input, guest audio, and repeated execution within one app launch remain to be tested.

## Reproduce the test

Download `PocketLeague-Graphical-PE-IPA` from the [graphical PE workflow](https://github.com/SuperGumka/pocketleague-ios/actions/workflows/graphical-pe.yml), extract the IPA, and sideload it from Windows using the same workflow as earlier PocketLeague diagnostics. Open **PocketLeague Scene**. Start an iPhone screen recording before tapping **Run 12-frame reference**. Save the report after the run with **Share report**. The report and the visible app include a matching run ID. The 12-frame run can finish quickly, so a recording helps capture the rendered frames and the counter. If the run reports an error, the JSON includes the reached gate and trace.

Relaunch the app to test **Run 10-second scene**. Record the two textured rotating cubes and the advancing draw and display counters. Save that run's report separately. The Stop button requests an early exit from the guest loop. Backgrounding or serious thermal pressure stops an active run.

```sh
python -m scripts.check_graphical_first_frame --ipa PocketLeague-Graphical-PE.ipa \
  --visual screen-recording.MOV pocket-full-graphical-pe-first-frame-report.json
```

The checker matches the report to the IPA and Windows artifact, including the EXE, original DXBC files, and asset hashes. The reference must complete 12 frames, 24 indexed draws, and a pixel readback. The tolerances are exact alpha, up to 4 code values per RGB channel on the clear pixel, and up to 16 on the lit pixel to account for WARP and Metal rounding and interpolation. Visual review also verifies the textured cubes and matching run ID. The accepted Present count and display callbacks are separate checks. `--report-only` checks telemetry while visual evidence is pending.

First accepted Present and first display callback cover startup and first use. The report separately times the two synchronous DXMT shader creation calls. Deferred Metal pipeline compilation can contribute to first-frame latency. The current report does not isolate a separate Metal compile interval or collect steady-state frame percentiles.
