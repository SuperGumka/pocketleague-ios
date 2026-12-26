# PocketLeague iOS

PocketLeague is an AOT binary compatibility experiment for running an authorized Windows x86-64 build of Rocket League locally on ARM64 iOS. The present build runs an original synthetic guest. The initial gameplay target is 30 FPS in offline Free Play on the standard iPhone 13 at about 720p internal resolution.

The synthetic milestone set includes separate AOT, direct Metal, Windows WARP and DXMT controls, plus a combined AOT-to-DXMT diagnostic. The combined path lifts a small original PE fixture, calls a documented test-only C bridge, uploads its vertex data through D3D11/DXMT, and validates Metal-backed readback. A passing build is not yet a Rocket League execution or benchmark. See [STATUS.md](STATUS.md), [PERFORMANCE.md](PERFORMANCE.md), and [ARCHITECTURE.md](ARCHITECTURE.md) for what has and has not been validated.

## Run the synthetic pipeline

Use Python 3.12 on Windows x64, Ubuntu x64 or Apple Silicon macOS. Run these commands from the repository root.

```sh
python -m pip install --only-binary=:all: -r requirements-build.txt
python -m scripts.build host
python -m unittest -v
python -m scripts.benchmark
```

The build assembles the x86-64 fixture, links a PE32+ image, recovers control flow and emits C from the executable bytes. It compiles the result into a native shared library. On an x86-64 host, the tests compare it with a natively executed copy of the exact PE code bytes. Every host also compares against an independent reference model.

Cross-compile the lift for A15 from Windows or Ubuntu and verify the resulting ARM64 ELF with the optional test emulator.

```sh
python -m pip install --only-binary=:all: unicorn==2.1.4
python -m scripts.build arm64 --cpu apple-a15
python -m scripts.check_arm64 out/synthetic-v1/O2/arm64-apple-a15.elf
python -m scripts.build ios-object
```

On Windows with Visual Studio C++ Build Tools and a Windows SDK, run the windowless D3D11 reference.

```sh
python -m scripts.build_d3d11
```

## Build on GitHub and install from Windows

1. Open [PocketLeague synthetic tests](https://github.com/SuperGumka/pocketleague-ios/actions/workflows/synthetic.yml) and select the latest run on `main`. Use **Run workflow** if you need a fresh build. The **Build iPhone IPA** job uses a GitHub Xcode 27 runner.
2. Download **PocketLeague-iPhone** from the run's **Artifacts** section and extract `PocketLeague.ipa` from the ZIP. GitHub builds the IPA for Apple ARM64. A Windows sideloading tool signs it with your Apple account before installation. [GitHub artifact downloads](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/download-workflow-artifacts)
3. Use your existing Windows sideloading tool, or install AltStore Classic using AltServer on Windows. Transfer the IPA to the iPhone, then open **AltStore → My Apps → +** and select it. Follow the tool's prompts for Apple signing and Developer Mode. [AltStore setup on Windows](https://faq.altstore.io/altstore-classic/how-to-install-altstore-windows)
4. Open PocketLeague on your iPhone 13 and check for **ARM64 AOT passed 125 cases** and **Metal triangle passed**. Take a screenshot and save `pocket-diagnostic.json` from **Files → On My iPhone → PocketLeague**. Include the iOS version and the GitHub run link. [Device checklist](docs/IPHONE_13.md)

For manual builds on a Mac, `bash scripts/build_ios.sh sideload` produces the same IPA layout. The `ipa` mode signs locally using `POCKET_BUNDLE_ID`, `POCKET_SIGN_IDENTITY`, and `POCKET_PROVISION_PROFILE`.

## DXMT iPhone diagnostic

The [DXMT workflow](https://github.com/SuperGumka/pocketleague-ios/actions/workflows/dxmt.yml) exports the triangle's DXBC shaders on Windows and attempts the native DXMT build on Xcode. A completed upload appears as **PocketLeague-DXMT-iPhone**. Follow the Windows sideloading steps above with that IPA. Send the run link, a screenshot, and **Files → On My iPhone → PocketLeague → pocket-dxmt-diagnostic.json**. If the app exits during DXMT startup, return an available report with status `started` and the iOS crash log.

The DXMT report requires Direct3D feature level 11.0, DXMT's private Metal device and immediate-context interfaces, and byte-exact RGBA `0000ffff` at the corner and `00ff00ff` at the center. Check the correctness report with `python -m scripts.check_dxmt_report <path-to-json>`. The original diagnostic still records the independent direct Metal control in `pocket-diagnostic.json`.

### AOT-to-DXMT integration

The DXMT IPA now also runs the synthetic AOT guest through the test bridge and writes `pocket-aot-dxmt-report.json`. Download the latest **PocketLeague-DXMT-iPhone** artifact from the DXMT Actions workflow, then install it on Windows with the same AltStore sideload steps above. Open the app and check for **AOT → DXMT → Metal passed**. In **Files → On My iPhone → PocketLeague**, save `pocket-aot-dxmt-report.json` and the app screenshot. Validate the report on the PC with `python -m scripts.check_aot_dxmt_report pocket-aot-dxmt-report.json`, then return both files and the GitHub Actions run link. A report that says `failed`, is missing, or does not pass validation means this milestone remains unverified.

### DXMT frame pacing and sustained load

The DXMT IPA keeps the exact-pixel triangle check separate, then offers **Run 1 minute**, **Run 5 minutes**, and **Run 20 minutes**. Each run uses a stable 512 × 512 offscreen target, eight triangle draw calls per frame and a 60 Hz pacing target. DXMT flushes and waits for its GPU queue after each frame, checks device removal, samples every five seconds, and releases its resources when the run ends. **Stop load** ends after the current frame. The app also stops and records an interruption when iOS makes it inactive; keep it open in the foreground for a full run.

Build the latest **PocketLeague-DXMT-iPhone** artifact from the [DXMT GitHub Actions workflow](https://github.com/SuperGumka/pocketleague-ios/actions/workflows/dxmt.yml), then sideload it from Windows using the steps above. Open the app and confirm **DXMT / Metal triangle passed** before starting each duration. The app keeps the screen awake while a run is active. Collect each JSON file from **Files → On My iPhone → PocketLeague**:

- `pocket-dxmt-load-1m.json`
- `pocket-dxmt-load-5m.json`
- `pocket-dxmt-load-20m.json`

These version 2 reports include the app and DXMT revisions, device identifier, exact triangle result, workload settings, five-second CPU submission and DXMT completion-wait percentiles, offscreen frame intervals, 60 Hz work-deadline misses, Metal allocation, process footprint and five-second sampled peaks, thermal state, UIKit memory-warning count, UI `CADisplayLink` callback-gap estimate, lifecycle interruptions, and completion status. Validate completed runs on Windows with `python -m scripts.check_dxmt_report <path-to-json>`. The checker rejects incomplete runs by default; interrupted reports remain useful for diagnosis but do not pass acceptance.

`completion_wait_ms` includes DXMT synchronization overhead and is not GPU-only time. GPU frame time is marked unavailable because the current D3D11 context does not expose a matching per-frame Metal command-buffer interval. On a Mac, capture the iPhone with Xcode Instruments **Metal System Trace**, select the PocketLeague process, record the run, and inspect each command buffer's GPU start/end interval. The user has no Mac, so this trace cannot be captured in the current setup. The diagnostic has no DXMT swap chain or present call; it cannot report presented or dropped DXMT frames. Its display-link count and missed-callback estimate describe the app UI only.

## Inspect an authorized local installation

Keep the game installation and private outputs out of the public build. Create a local `private/` directory, then run these commands against files you have permission to use.

```sh
python -m PocketRecompiler inspect "<authorized-executable.exe>" > private/pe-report.json
python -m PocketAssets.inventory "<authorized-installation>" --output private/assets-v1.json
```

The PE report describes the executable format, ABI-relevant directory presence and imported module names. The inventory records relative data paths, sizes and hashes. The game build needs a wider lifting and runtime interface before it can produce a game IPA. Keep executable input, generated game code, assets, saves and credentials local.

- [Status and verification](STATUS.md)
- [Architecture](ARCHITECTURE.md) and [recompiler evaluation](docs/RECOMPILER_EVALUATION.md)
- [Device compatibility](docs/IPHONE_13.md) and [performance](PERFORMANCE.md)
- [Dependencies](DEPENDENCIES.md), [licenses](THIRD_PARTY_NOTICES.md) and [roadmap](ROADMAP.md)
