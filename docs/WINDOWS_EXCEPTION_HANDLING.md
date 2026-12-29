# Windows x64 exception handling

The PE mapper validates the range of `.pdata` function entries and the referenced `.xdata` headers. The runtime uses those tables to reconstruct the Windows guest context. Clang's native unwinding provides control transfer for lifted functions and does not replace the guest's Windows unwind rules.

`RtlCaptureContext`, `RtlLookupFunctionEntry` and `RtlVirtualUnwind` check guest outputs and validate the supplied runtime function against the mapped image. The compact import resolver binds the equivalent `ntdll` unwind exports to the existing compiled handlers. It also binds `__C_specific_handler` to the existing x86recomp scope-table handler. `RaiseException` bounds the parameter count and checks the guest input range.

The original differential fixture captures and unwinds one frame and raises a handled software exception. Native Windows passed both. Check the [runtime readiness results](RUNTIME_COMPATIBILITY_READINESS.md) for linked execution evidence. Hardware faults, arbitrary vectored exception dispatch, context-pointer outputs, general C++ exception behavior and unsupported unwind variants remain separate cases.
