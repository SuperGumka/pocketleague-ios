# Integrated graphical runtime

For changes after the device-verified integration build, see the [Win64 runtime architecture](WINDOWS_RUNTIME_ARCHITECTURE.md) and [verification status](RUNTIME_COMPATIBILITY_READINESS.md).

Build `098bc44` passed hosted Windows WARP, Linux x64 and Linux ARM64 checks and produced an ARM64 iPhoneOS IPA on the `macos-26` runner with Xcode 26.6. Package verification matched the compiled guest entry, all embedded asset hashes, and the 32 MiB streaming fixture. [Download the verified integrated IPA](https://github.com/SuperGumka/pocketleague-ios/actions/runs/52392198230/artifacts/18092972438)

## iPhone 13 results

On iOS 27.3, the first interactive run recorded 221 guest camera updates, 332 accepted Presents, and 329 positive Metal display callbacks. The guest observed press and release for A, B, X and Y, plus both axes of the left stick. The video shows the matching run and camera movement from 0:46 to 0:51. The audio track contains five instances of the IPA's original PCM click, matching the five guest submissions and completions in the report. The guest stopped normally with exit code 0 and no forced COM releases.

A follow-up interactive report (`6B8629F8`) on the same IPA recorded one Data Frog X3 disconnect and reconnect during a single guest run. The native adapter recorded two connections and the guest confirmed both through successful XInput capability queries. The guest sampled both axes of both sticks and recorded 481 camera updates, 1,462 accepted Presents, and 1,457 positive Metal display callbacks. It exited normally and reclaimed its arena. The report aggregates input over the full run. D-pad, shoulder, and trigger samples remain open.

The separate on-device stress report passed all ten in-app restarts. Lifecycle recovery and sustained benchmarks still await device reports. [Restart results](RUNTIME_RESTART_VALIDATION.md)

PocketLeague Scene runs the same original x64 Windows fixture through statically linked x86recomp code and the existing DXMT-to-Metal surface. The interactive mode polls XInput using the selected iOS extended gamepad in slot 0. The guest applies its dead zone and moves the camera from the left stick. The right stick offsets the blue cube. The guest's A-button press sends the original mono PCM from `scene.pcm` to WinMM.

The WinMM subset supports one 16-bit mono stream at 16 or 48 kHz and one prepared `WAVEHDR`. Submission copies bounded PCM to a native WAV buffer and schedules `AVAudioPlayer` on the main queue. A ticket identifies the associated playback. The guest worker applies completion or interruption to the guest header. The audio report distinguishes submission, native play acceptance and delegate completion. Simultaneous sounds, looping, volume, and hardware underrun counts are outside this fixture profile.

Input timing uses the controller callback, guest polling and accepted Present. It measures the software path. Packet gaps can include axis changes. Native and guest button masks show which controls and transitions were observed. Disconnect and reconnect stay visible to the running guest.

1. Connect the Data Frog X3 and start screen recording with audio. Open **Interactive · controller + audio**. Move both sticks, press and release supported buttons, and tap A several times to trigger guest PCM. Disconnect and reconnect without leaving the app, then check control again. Tap **Stop** and share `pocket-full-graphical-interactive-report.json`.
2. Select **Run restart stress test** for ten reference executions. Share `pocket-graphical-restart-stress-report.json`. The benchmark and stress settings also offer 100 iterations.
3. Use **Run lifecycle recovery**, return to the iPhone Home Screen while the guest is running, then return to PocketLeague Scene and start **Run lifecycle recovery** again. After rendering, tap **Stop** and export `pocket-graphical-lifecycle-report.json` from the second run. It includes the previous lifecycle events and cleanup result.
4. Run the [A15 benchmark sequence](A15_SUSTAINED_PERFORMANCE.md). A system memory warning, serious thermal state, or an active scene losing focus requests guest shutdown.

```sh
python -m scripts.check_graphical_first_frame --ipa PocketLeague-Graphical-PE.ipa \
  --visual recording.MOV --audio-evidence recording.MOV pocket-full-graphical-interactive-report.json
```

Interactive acceptance requires physical movement and audible evidence in addition to the machine report. Keep device recordings and raw reports private. Sideload from the [graphical IPA workflow](https://github.com/SuperGumka/pocketleague-ios/actions/workflows/graphical-pe.yml). The [known-good first-frame build](https://github.com/SuperGumka/pocketleague-ios/actions/runs/52382848663) remains the reference for the earlier physical result. The IPA includes x86recomp, SoftFloat, DXMT, Madeira, LLVM, and PocketLeague notices. [Third-party notices](../THIRD_PARTY_NOTICES.md)
