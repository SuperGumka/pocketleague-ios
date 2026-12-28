# Runtime restart validation

The in-app stress mode runs the original 12-frame reference in a fresh guest arena ten times by default, with a 100-run option. Before the next execution it waits for guest workers to quiesce, drains the previous DXMT session, clears window state and process-owned runtime records, and releases the previous reservation. A process that cannot be reclaimed blocks relaunch.

The host regression runs the compact EXE and DLL 100 times in one host process, alternating normal completion, rejected initialization and rejected worker creation. Each successful run must match the Windows oracle and all loader events. All runs must release the arena. Controlled failure injection currently covers the host EXE and DLL fixture.

Each graphical iteration records draw and Present counts, forced interface releases, cleanup details and before/after process footprint. The physical gate needs the iPhone report for ten successful runs and a review of the memory samples. A higher post-run footprint alone is insufficient to distinguish a leak from Metal or allocator caches.
