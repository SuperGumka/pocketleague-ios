# Dependencies

## Used by the synthetic build

| Dependency | Pin | Role |
| --- | --- | --- |
| CPython | 3.12.10 in CI | PE tooling, build, verification and reporting |
| Capstone | 5.0.6 | x86-64 instruction decoding on the build host |
| Zig | 0.15.2 | Packaged Clang and LLD for COFF, PE, native hosts and ARM64 ELF |
| Unicorn | 2.1.4, optional | ARM64 execution in a test harness |
| Visual Studio and Windows SDK | 2022 v17.14.36 used locally | Native D3D11 reference with HLSL compiler and WARP |
| Apple SDK | Xcode 27 preferred where installed | Native iOS ARM64 compile, SDK link and local signing |

Dependency versions are in [requirements-build.txt](requirements-build.txt) and [the CI workflow](.github/workflows/synthetic.yml). The workflow uses `macos-26`, checks for a usable Xcode 27 installation and otherwise uses that runner's selected Xcode. Exact Xcode availability and SDK versions depend on the assigned image. The build prints the selected version. [GitHub runner images and labels](https://github.com/actions/runner-images), [macOS image release notes](https://github.com/actions/runner-images/releases)

## Reviewed upstream revisions

These are inspection references resolved from upstream HEAD. Only the packages in the build instructions are installed for the synthetic pipeline.

| Reference | Expected platform and dependencies | License at component level |
| --- | --- | --- |
| [BareMetalVI at 0e40aee](https://github.com/BareMetalVI/BareMetalVI/tree/0e40aeeebc7a0094ad0b3fd22d5a93e740b4a496) | Apple Silicon macOS 15+, Rust, Xcode tools, Metal Shader Converter 3+ for its title. The C emitter uses iced-x86. | GPL-3.0 repository |
| [Remill at 66c488c](https://github.com/lifting-bits/remill/tree/66c488c9911fd9b368e4d0c9647d74239f8bba8b) | Ubuntu 22.04 tested, macOS supported, Windows experimental. CMake 3.21+, Ninja, LLVM and Clang 15+, Intel XED, gflags, glog and Python. | Apache-2.0 |
| [LLVM at 751af27](https://github.com/llvm/llvm-project/tree/751af27684094d3c5a88b8b335296d515c2d9297) | Linux, Windows and macOS toolchains. CMake, supported host compiler, optional Ninja. Target SDK needed for iOS app linking. | Apache-2.0 with LLVM exceptions |
| [rev.ng at 2fa00ca](https://github.com/revng/revng/tree/2fa00cad77b2b466acebdb4a47e8b8ea57c7e849) | Linux x86-64, also hosted in WSL or Docker. Orchestra build distribution, LLVM and a QEMU lifter. | Mixed MIT and GPL-2.0 components |
| [DXMT at f9bff57](https://github.com/3Shain/dxmt/tree/f9bff574266e135291e00099de2268738b1f72ce) | macOS Metal. Meson 1.3+, Clang and native LLVM. The PE frontend build also needs Wine artifacts and Windows cross tools. | Mixed MIT and LGPL-2.1-or-later code, with component notices |
| [Madeira at 34a2c9c](https://github.com/willfaust/Madeira/tree/34a2c9c2a8f7b9a4b19b4cd5fa70ac84d80fa9c8) | iOS host built on macOS with Xcode, LLVM/MinGW, Ninja/Meson plus forks of Wine, FEX and DXMT. Reviewed [DXMT fork at 894091f](https://github.com/camhoc/dxmt/tree/894091fc2525a7f3efb711a8f49a7ba0529c0d03). | GPL-3.0-or-later Madeira modifications with per-author exceptions, licensed upstream components |
| [FEX at 1a5f14a](https://github.com/FEX-Emu/FEX/tree/1a5f14aa06f4afc078faaf7ac24455f6da3680b3) | ARM64 Linux upstream. CMake/Ninja, Clang and a guest root filesystem for typical Linux use. Reference baseline. | MIT with component notices |
| [Wine at 4b6832c](https://github.com/wine-mirror/wine/tree/4b6832c74120862389b8a273a68a00efd1fbc288) | Unix-like hosts. Configure/make, native C compiler and optional libraries for graphics, audio and input. iOS adaptation is separate. | LGPL-2.1-or-later |
| [astcenc at 506714d](https://github.com/ARM-software/astc-encoder/tree/506714d329c53eeb0904fa1cfb41910e184f4a99) | Offline Windows, macOS and Linux encoding. CMake 3.21 and C++20 at this revision. | Apache-2.0 |
| [bcdec at 80859ed](https://github.com/iOrange/bcdec/tree/80859ed3b7afb1c527a2a99d70c61457bea72d0c) | Portable header-only C BC decoder. No platform libraries needed for the decoder. | MIT or Unlicense |
| [Legendary at 170964e](https://github.com/legendary-gl/legendary/tree/170964e75affc0c04be467ec2b12879376738ef5) | Windows, Linux and macOS tooling. Python 3.10+ and dependencies in its lockfile. | GPL-3.0-or-later |
| [Heroic at c0b7c4c](https://github.com/Heroic-Games-Launcher/HeroicGamesLauncher/tree/c0b7c4cb6947eb79bd0c651dbbcbdd646f6c41f6) | Windows, Linux and macOS. Electron, Node 22+ and pnpm 12.5.1 pinned by the project. | GPL-3.0-only |
