# Runtime diagnostics

The compact dispatcher writes `PL_DIAG` JSON records for an unimplemented import, a legacy-only handler reached by x64 code, or a lifted instruction failure. The record includes the subsystem, DLL or COM slot, export or instruction name, guest module, guest PC, thread ID and reason. Existing `PL_ERROR`, loader events and HRESULT traces remain available. The graphical reporter retains at most 64 distinct diagnostic objects and includes the reached gate.

For triage, reproduce with the exact IPA and fixture identities, identify the first diagnostic, and add an oracle for its expected behavior. Missing imports and unsupported instructions terminate with an explicit result. Diagnostic records carry no raw PE bytes, credentials, or account data. Production telemetry remains limited to reached failures and the existing run counters.
