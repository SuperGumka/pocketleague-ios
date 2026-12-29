# Runtime compatibility readiness

The proven iPhone scope covers the original compact EXE/DLL lifecycle and original graphical PE. The latter renders through DXMT and Metal, accepts guest controller input after an in-run reconnect, plays guest-triggered PCM, and has completed ten same-app graphical restarts. These results belong to the previously verified IPA. [Integrated device results](INTEGRATED_RUNTIME.md)

Native Windows and the linked Linux x64 and ARM64 runtimes passed the expanded compact fixture at `b04d48d`. The executable checks module references, export names and ordinals, a forwarded export, memory protection and decommit, process environment, wide paths, synchronization, one-frame unwind and a handled software exception. Both Linux hosts passed the two controlled startup failures, rejected three truncated images without leaving committed pages, and reclaimed the arena after each of 100 process starts. [Windows and Linux CI results](https://github.com/SuperGumka/pocketleague-ios/actions/runs/52439546371)

The synthetic Windows and Ubuntu jobs passed. The hosted iPhone Simulator passed its CPU, signed and indirect AOT, ABI, synthetic process and larger-fixture checks. [Synthetic and simulator CI results](https://github.com/SuperGumka/pocketleague-ios/actions/runs/52439637283)

The graphical workflow passed the Windows reference and linked Linux x64 and ARM64 tests. GitHub built and packaged the graphical IPA for physical ARM64 iPhones. The downloaded bundle matches revision `b04d48d` and the Windows reference assets, including the streaming fixture. It awaits physical testing. [Graphical CI results](https://github.com/SuperGumka/pocketleague-ios/actions/runs/52439546497), [Graphical IPA](https://github.com/SuperGumka/pocketleague-ios/actions/runs/52439546497/artifacts/18111810610)

| Area | This increment | Open work |
| --- | --- | --- |
| PE and module loader | Bounds validation, signed export forwarding and name/ordinal lookup, module and filename APIs | Delay imports, late TLS and dependency tests, downstream loader requirements |
| Memory and process | Heap and private VM differential, TEB last-error correction, environment and wide path APIs | Larger useful address layouts, guard flags, full Unicode, general filesystem sharing and mappings |
| Synchronization and SEH | InitOnce retry, recursive mutex and wait differential, one-frame unwind and software-exception test | Broad SEH/C++ cases, SRW edge cases, FLS, cancellation and abandoned-object semantics |
| Graphics, controller and audio | Prior fixture path retained | More COM methods, broader audio APIs, remaining controls and lifecycle verification |
| Sustained A15 behavior | Existing A15 benchmark modes retained | Validated 1-, 5-, and 20-minute reports, higher settings, and measured optimization deltas |

For the compact process IPA, choose **Run once** and export `pocket-full-x86recomp-process-report.json`. This mode reaches the new module, memory, synchronization and exception checks. A passing report should show **Sum 94**, exit status 0 and the same 24 lifecycle events as the Windows reference. For the graphical IPA, prioritize the unverified controls, one background and foreground cycle, and the 1-minute benchmark before the longer runs. [Report checks and modes](FULL_PE_RUNTIME.md), [Graphical integration](INTEGRATED_RUNTIME.md)

Prioritize the first reached failure from authorized metadata. Registry and networking remain secondary pending a demonstrated Windows application need. The original fixture evidence does not establish Rocket League startup or gameplay compatibility. [Executable audit](EXECUTABLE_AUDIT.md), [Runtime API database](WINDOWS_API_COVERAGE.json)
