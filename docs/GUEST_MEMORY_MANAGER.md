# Guest memory manager

The shipped compact configuration reserves 256 MiB of guest address space plus a 256 MiB inaccessible guard. PE data maps at recorded guest bases. Windows-style 64 KiB reservation and 4 KiB guest-page bookkeeping sit above native Darwin or Linux mappings. The host allocation is demand-backed, and guest RX metadata does not grant host execute permission.

`VirtualAlloc` validates request flags, address bounds and size before reservation. A failed reserve-and-commit releases its reservation. Committing an existing page preserves its contents and protection. `VirtualFree` validates decommit ranges and rejects a nonzero release size. The allocator protects marked image reservations from release through guest `VirtualFree`. `VirtualProtect` checks its output pointer, range and supported protections. The existing heap is shared by the Windows heap and CRT handlers. The Win64 profile now exposes creation, size and destruction for independent heaps.

The native differential checks reserve, commit, protect, query, decommit, recommit and zero-fill, plus the nonzero release-size error and a private heap. These tests cover the compact layout. Guest guard-page flags, write-copy data, broader heap flags, and configurable larger usable arenas remain open. [API coverage](WINDOWS_API_COVERAGE.md)
