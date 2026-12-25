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

## Build the iOS diagnostic app

On an Apple Silicon Mac with Xcode selected, run `bash scripts/build_ios.sh device` to build the unsigned iPhone app or `bash scripts/build_ios.sh simulator` for the ARM64 Simulator. Run `bash scripts/test_ios_simulator.sh` after the Simulator build to verify the CPU self-test. If Python 3.12 is available as `python`, set `POCKET_PYTHON=python`. The app statically links the guest lift and reports the CPU and direct Metal readback results. To build a development IPA on a Mac with a matching Apple signing identity and profile, set `POCKET_BUNDLE_ID`, `POCKET_SIGN_IDENTITY` and `POCKET_PROVISION_PROFILE`, then run `bash scripts/build_ios.sh ipa`. The output is `out/ios/ipa/PocketLeague.ipa`.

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
