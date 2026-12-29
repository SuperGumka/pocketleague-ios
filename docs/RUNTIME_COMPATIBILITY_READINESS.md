# Runtime compatibility readiness

The proven iPhone scope covers the original compact EXE/DLL lifecycle and original graphical PE. The latter renders through DXMT and Metal, accepts guest controller input after an in-run reconnect, plays guest-triggered PCM, and has completed ten same-app graphical restarts. These results belong to the previously verified IPA. [Integrated device results](INTEGRATED_RUNTIME.md)

| Area | This increment | Open work |
| --- | --- | --- |
| PE and module loader | Bounds validation, signed export forwarding and name/ordinal lookup, module and filename APIs | Delay imports, late TLS and dependency tests, downstream loader requirements |
| Memory and process | Heap and private VM differential, TEB last-error correction, environment and wide path APIs | Larger useful address layouts, guard flags, full Unicode, general filesystem sharing and mappings |
| Synchronization and SEH | InitOnce retry, recursive mutex and wait differential, one-frame unwind and software-exception test | Broad SEH/C++ cases, SRW edge cases, FLS, cancellation and abandoned-object semantics |
| Graphics, controller and audio | Prior fixture path retained | More COM methods, broader audio APIs, remaining controls and lifecycle verification |
| Sustained A15 behavior | Existing A15 benchmark modes retained | Validated 1-, 5-, and 20-minute reports, higher settings, and measured optimization deltas |

Prioritize the first reached failure from authorized metadata. Registry and networking remain secondary pending a demonstrated Windows application need. The original fixture evidence does not establish Rocket League startup or gameplay compatibility. [Executable audit](EXECUTABLE_AUDIT.md), [Runtime API database](WINDOWS_API_COVERAGE.json)
