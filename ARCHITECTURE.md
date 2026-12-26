# Architecture

```mermaid
flowchart LR
    P[Windows x86-64 PE] --> L[PocketRecompiler]
    L --> C[Versioned lift in C]
    C --> A[ARM64 compilation and linking]
    A --> R[PocketRuntime]
    R --> G[PocketGraphics]
    G --> M[Metal]
    S[PocketLauncher] --> R
    D[Local user assets] --> B[PocketAssets]
    B --> R
    U[PocketUpdater] --> B
```

## Execution and ABI

The validated slice reads PE32+ headers, maps the file-backed executable section and uses Capstone to decode reachable x86-64 instructions. It recovers direct calls and jumps by RVA, validates instruction boundaries, and tracks guest state required at every control-flow join and return. The generated C emits native-call candidates for direct guest calls and ordinary labels for branches. Clang can inline functions and eliminate redundant register stores and unused flags. The launcher links the result at build time.

The fixture entry follows a small Microsoft x64 contract. ECX and EDX supply unsigned 32-bit operands, R8 points to a 36-byte little-endian buffer, and EAX holds the result. The contract exposes integer arithmetic, ZF-dependent branches, direct calls and returns, bounded unaligned memory, and SSE2 integer lane operations mapped to NEON on little-endian ARM64. Guest stack instructions and return-address observation are outside the profile. The emitter rejects undefined register and flag reads, cycles, overlapping function or instruction boundaries, unsupported encodings and active PE data directories. The profile uses a single file-backed executable section. PE inspection also reports imports, delay imports, exception, relocation, TLS and other directories for triage.

For general PE support, establish inter-module import and relocation semantics, Windows TLS templates and callbacks, guest unwind metadata and SEH, control-flow recovery for address-taken functions and bounded indirect-call resolution. Build tests for callee-saved registers, x64 shadow space and stack alignment, aggregates and variadic calls, callbacks, exception crossing and return values. Cover SSE/AVX lane and upper-half semantics, MXCSR rounding and denormals, and x86 ordering with additional atomic litmus tests on ARM64. Probe the title's requirements before choosing coverage.

## Runtime and graphics

The synthetic runtime contains only the ABI boundary, byte access and SIMD helpers. For Windows services, start with the actual import graph and call traces. Compare a native HLE shim for narrow services with reusing Wine implementation for complex semantics, particularly loader state, synchronization, waits, handles, time, files, audio and input. Record ownership across process, thread, event and graphics interfaces.

The D3D11 triangle reference builds DXBC and verifies pixels after a render-target copy and staging map. The Metal control draws the same geometry and verifies the same pixels through a private render target and bounded shared readback. A DXMT adapter needs a native ABI boundary for COM vtables and callbacks, an ownership model for D3D resource handles, and replacement window/swapchain hooks for a CAMetalLayer or offscreen test target. Establish DXMT's device/context creation, DXBC translation and resource lifetimes before adding presentation. Use Metal pipeline archives only for cacheable combinations of shader, pipeline, formats, adapter and SDK. Bound compilation concurrency and cache memory, and require measured improvements before enabling memoryless attachments or dynamic resolution.

## Data and updates

PocketAssets inventories authorized local source files. A future importer should place originals and saves under separate Application Support directories, and prepared textures and shader caches under versioned, purgeable cache directories. The initial cache key should include source hash, encoder version, texture format, dimensions, transfer function and mip layout. An ASTC sidecar needs runtime lookup at a texture resource boundary that preserves dimensions, mips, alpha, color space and normal-map reconstruction. Test unsupported and HDR formats explicitly. Prioritize a correct consumer before converting bulk data.

PocketUpdater is a deferred component. Asset updates can stage an immutable generation, verify hashes then atomically switch the active manifest, with rollback to the previous generation. Saves have their own schema. Executable updates require an eligible, signed app update. Keep game hashes, manifests, build intermediates, generated code and private assets on authorized local systems. [Apple platform code signing](https://support.apple.com/guide/security/app-code-signing-process-sec7c917bf14/web)

## Build separation

Portable preparation uses pinned packages and records content hashes for incremental outputs under `out/synthetic-v1`. Its closed inputs for CI are checked-in synthetic sources. macOS compiles with the Apple SDK and creates the signed local package when an identity and provisioning profile are supplied. Keep private reports under the ignored `private/` directory. Benchmarks and diagnostic captures should contain aggregate timings and resource measurements with local paths and game identifiers removed before sharing.
# AOT-to-DXMT test bridge

The combined diagnostic keeps its x86-64 PE fixture in `fixtures/dxmt_guest.S` and lifts it to `out/synthetic-v1/dxmt-guest.c`. The fixture's direct call target is an explicit test service RVA (the one-byte `ret` thunk at code RVA + 22). `PocketRecompiler.lift(..., bridge_rvas=...)` emits that call as a call to the native symbol `pocket_dxmt_bridge`; all other direct calls retain their existing lifted function behavior. This is a fixture-specific static mapping, not PE import support or a general Windows ABI.

The generated entry `pocket_execute_dxmt(context, vertex_data)` initializes the test state and runs the lifted guest on ARM64. At the call site, the guest passes ECX (operation), EDX (vertex count), R8D (marker), and its R9-style pointer argument as the fifth bridge argument. The host bridge signature is `uint32_t pocket_dxmt_bridge(void *context, uint32_t operation, uint32_t vertex_count, uint32_t marker, uint8_t *vertex_data)`. Its return value is the HRESULT-shaped 32-bit result copied to guest EAX and returned to the iOS caller.

The Objective-C host supplies an opaque context containing the system Metal device and bundled DXBC shader bytes. The bridge validates the synthetic arguments and calls the existing DXMT D3D11 probe. That probe creates the DXMT device/context, shader objects, vertex input layout, D3D11 vertex buffer initialized from the pointer passed by the guest, render target and staging texture; it draws, maps readback and checks the blue corner and green center. It does not initialize WARP or choose a fallback. The standard AOT, direct Metal, Windows WARP, standalone DXMT and sustained DXMT tests remain separate controls.

Host-side integration tests link the generated guest against a mock bridge to check the argument layout, pointer, return value and nonzero error propagation. They do not prove iPhone execution. The phone report is written to `pocket-aot-dxmt-report.json`; validate a returned file with `python -m scripts.check_aot_dxmt_report <path>`. The report records device fields from iOS, source revision, AOT PE and generated-C hashes, bridge result, backend and exact pixels.
