# Runtime restart validation

The in-app stress mode runs the original 12-frame reference in a fresh guest arena ten times by default, with a 100-run option. Before the next execution it waits for guest workers to quiesce, drains the previous DXMT session, clears window state and process-owned runtime records, and releases the previous reservation. A process that cannot be reclaimed blocks relaunch.

The hosted Linux regression passed 100 runs of the compact EXE and DLL in one process. It verified 50 normal exits against the Windows oracle and all loader events, 25 controlled initialization failures, and 25 controlled worker failures. The trace recorded 100 reclaimed arenas. Controlled failure injection currently covers the host EXE and DLL fixture. [Hosted trace](https://github.com/SuperGumka/pocketleague-ios/actions/runs/52390266093/artifacts/18088288841)

Each graphical iteration records draw and Present counts, forced interface releases, cleanup details and before/after process footprint. The physical gate needs the iPhone report for ten successful runs and a review of the memory samples. A higher post-run footprint alone is insufficient to distinguish a leak from Metal or allocator caches.
