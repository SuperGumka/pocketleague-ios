# PE process stress test

The compact diagnostic passed a normal run and both controlled failure paths on iPhone 13. Each test ran in a separate app launch. In-app restart needs ownership and teardown at the guest process boundary.

The current x86recomp overlay retains a process pointer and an arena, thread objects and dispatch tables, Win32 heaps and synchronization registries, and CRT stream and environment state. Reset requires joining the host workers after guest detach, closing owned streams and handles, clearing per-process registries and cached guest addresses, and unmapping both the guest arena and its guard. The statically linked translation table can be reused after rebuilding per-process address dispatch.

After teardown is host-tested, the stress checker should validate every successful result and normalized 24-event trace, and check cleanup after alternating initialization and thread failures. The 10-, 100-, and 1,000-run reports should include execution times, physical footprint samples and resource counts between runs. Live resource counts can identify retained guest resources even when allocator caches retain resident pages.
