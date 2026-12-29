# Windows API coverage

The [machine-readable inventory](WINDOWS_API_COVERAGE.json) covers the compact CMake target and graphical HLE dispatch. It records exported names, patched implementation locations, argument and return semantics where reviewed, known limitations, and separate host, ARM64 and iPhone evidence. It includes a list of requested services missing from that target. Win64 registration indicates a callable ABI entry; only a reviewed behavior or test establishes coverage.

Regenerate against a clean pinned x86recomp checkout after applying the PocketLeague overlays.

```sh
python -m experiments.pe_runtime.apply_process_overlay path/to/x86recomp
python -m scripts.runtime_api_inventory path/to/x86recomp
```

Lifetime rules and ownership can differ between a working fixture and broader API use. For example, `VirtualLock` has a legacy success stub outside the compact x64 profile. `TranslateMessage` handles the fixture queue with no keyboard messages. `DisableThreadLibraryCalls` requires an audit before claiming Windows semantics. Registry, Winsock, XAudio2 and DirectSound still lack this target's host services. [Readiness and limits](RUNTIME_COMPATIBILITY_READINESS.md)
