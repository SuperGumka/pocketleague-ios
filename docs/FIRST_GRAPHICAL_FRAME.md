# Full Graphical PE — First Frame

The first sideload IPA was built on GitHub Actions at `563487b`. The hosted Windows reference and both Linux linked-runtime checks passed. The downloaded ARM64 IPA passed archive validation and contained all eight files from the exact Windows fixture artifact. [Hosted build and artifacts](https://github.com/SuperGumka/pocketleague-ios/actions/runs/52382848663)

Download `PocketLeague-Graphical-PE-IPA` from the [graphical PE workflow](https://github.com/SuperGumka/pocketleague-ios/actions/workflows/graphical-pe.yml), extract the IPA, and sideload it from Windows using the same workflow as earlier PocketLeague diagnostics. Open **PocketLeague Scene**. Start an iPhone screen recording before tapping **Run 12-frame reference**. Save the report after the run with **Share report**. The report and the visible app include a matching run ID. The 12-frame run can finish quickly, so a recording helps capture the rendered frames and the counter. If the run reports an error, the JSON includes the reached gate and trace.

Relaunch the app to test **Run 10-second scene**. Record the two textured rotating cubes and the advancing draw and display counters. Save that run's report separately. The Stop button requests an early exit from the guest loop. Backgrounding or serious thermal pressure stops an active run.

```sh
python -m scripts.check_graphical_first_frame --ipa PocketLeague-Graphical-PE.ipa \
  --visual screen-recording.MOV pocket-full-graphical-pe-first-frame-report.json
```

The checker matches the report to the IPA and Windows artifact, including the EXE, original DXBC files, and asset hashes. The reference must complete 12 frames, 24 indexed draws, and a pixel readback. The tolerances are exact alpha, up to 4 code values per RGB channel on the clear pixel, and up to 16 on the lit pixel to account for WARP and Metal rounding and interpolation. Visual review also verifies the textured cubes and matching run ID. The accepted Present count and display callbacks are separate checks. `--report-only` checks telemetry while visual evidence is pending. A passing on-device report and visual evidence are pending.

First accepted Present and first display callback cover startup and first use. The report separately times the two synchronous DXMT shader creation calls. Deferred Metal pipeline compilation can contribute to first-frame latency. The current report does not isolate a separate Metal compile interval or collect steady-state frame percentiles.
