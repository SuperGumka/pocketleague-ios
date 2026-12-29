# Signed AOT module runtime

The PE loader verifies image headers, sections, data directory extents, import bounds, relocations and unwind-table entries. A failed mapping rolls back its guest pages. Export metadata retains ordinal-only entries, aliases, and forwarder strings. The linker seed writer feeds executable export RVAs to x86recomp and leaves forwarder strings as data.

Static imports resolve only to compiled targets. Packaged-module forwarders can resolve by name or ordinal, with a cycle and depth check. Dependency traversal handles revisits after IAT binding. The fixture checks name and ordinal lookup, a packaged forwarder alias, `GetModuleHandleExW` from an address, module path truncation, and a missing DLL or symbol. Full delay loading still needs a dedicated runtime service.

The late-load path is limited to already-bundled, statically linked independent DLLs without a static TLS template. It uses the same loader lock as startup and calls its guest entry point. References acquired through `LoadLibrary` can be released without detaching a startup dependency. The independent late-attach path, more complex cycles and late TLS require additional workload evidence. Windows search policy, general datafile flags and loading files outside the signed bundle are outside this profile.

The process IPA packages a validated runtime manifest with guest bases, file hashes, dependency names, arena size, resource root and enabled service profile. The launcher checks identities against its build oracle before passing the configured module list to the runtime. Missing compiled entry points fail package validation. [Architecture](WINDOWS_RUNTIME_ARCHITECTURE.md)
