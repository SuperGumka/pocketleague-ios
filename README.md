# PocketLeague iOS

PocketLeague is an AOT binary compatibility experiment for running an authorized Windows x86-64 build of Rocket League locally on ARM64 iOS. The present build runs an original synthetic guest. The initial gameplay target is 30 FPS in offline Free Play on the standard iPhone 13 at about 720p internal resolution.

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

The DXMT report requires Direct3D feature level 11.0, DXMT's private Metal device and immediate-context interfaces, and byte-exact RGBA `0000ffff` at the corner and `00ff00ff` at the center. Check a returned file with `python -m scripts.check_dxmt_report <path-to-json>`. The original diagnostic still records the independent direct Metal control in `pocket-diagnostic.json`.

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
