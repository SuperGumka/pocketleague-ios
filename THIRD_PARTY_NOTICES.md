# Third-party notices

Original project files are covered by [the MIT license](LICENSE). The fixture assembly, C and shader test sources were written for PocketLeague.

| Tool | Use | License |
| --- | --- | --- |
| [Capstone](https://github.com/capstone-engine/capstone/tree/5.0.6) | Host-side instruction decode | BSD-3-Clause and applicable component notices |
| [Zig](https://github.com/ziglang/zig/tree/0.15.2) | Host-side compilation and link driver | MIT with component notices |
| [LLVM and Clang/LLD](https://llvm.org/docs/DeveloperPolicy.html#copyright-license-and-patents) | Compilers and linkers in the toolchains | Apache-2.0 with LLVM exceptions |
| [Unicorn](https://github.com/unicorn-engine/unicorn/tree/2.1.4) | Optional ARM64 test execution on a development host | GPL-2.0 and applicable component notices |
| [Windows SDK](https://developer.microsoft.com/windows/downloads/windows-sdk/) and [Xcode](https://developer.apple.com/xcode/) | Local SDK and operating-system APIs | Microsoft and Apple terms, respectively |

These are installed separately. Retain the accompanying notices when distributing any third-party tool or redistributable runtime component. The review references in [DEPENDENCIES.md](DEPENDENCIES.md) informed the design. PocketLeague does not include their source code. Rocket League and its game content belong to their respective owners.

The [offline x86recomp evaluation](docs/X86RECOMP_INTEGRATION.md) builds the pinned upstream tool and its Zydis dependency in a runner checkout. The separate full-process diagnostic IPA statically links [x86recomp runtime code](https://github.com/Awis13/x86recomp/tree/1c90fe3a5dad37d0cca551fc9c8ab66a106ede1e) under MIT and [Berkeley SoftFloat](https://github.com/ucb-bar/berkeley-softfloat-3/tree/5c06db33fc1e2130f67c045327b0ec949032df1d) under BSD-3-Clause. It carries their license files alongside the original Windows fixture. [Source and license review](docs/THIRD_PARTY_RUNTIME_EVALUATION.md)

## DXMT diagnostic build

The optional iPhone DXMT build fetches [DXMT at 894091fc](https://github.com/camhoc/dxmt/tree/894091fc2525a7f3efb711a8f49a7ba0529c0d03) and [Madeira build sources at 34a2c9c](https://github.com/willfaust/Madeira/tree/34a2c9c2a8f7b9a4b19b4cd5fa70ac84d80fa9c8). It uses the forks' original license notices and LLVM 15.0.7. The IPA includes the DXMT notices under `DXMT-Licenses`. The pinned upstream revisions and this repository's build scripts identify the corresponding sources. The original PocketLeague code retains its MIT license.
