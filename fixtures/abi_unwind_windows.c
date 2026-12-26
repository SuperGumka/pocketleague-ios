#include <stdint.h>
#include <windows.h>

int main(void) {
    /* SUB RSP,40; NOP (body); ADD RSP,40; RET. The byte array stays inert. */
    const unsigned char image[] = {
        0x48, 0x83, 0xec, 0x28, 0x90, 0x48, 0x83, 0xc4, 0x28, 0xc3, 0, 0,
        1, 4, 1, 0, 4, 0x42, 0, 0, /* Version 1, UWOP_ALLOC_SMALL, 40 bytes. */
    };
    RUNTIME_FUNCTION function = {0, 10, 12};
    _Alignas(16) DWORD64 stack[8] = {0};
    CONTEXT context = {0};
    PVOID handler_data = NULL;
    DWORD64 frame = 0;
    const DWORD64 base = (DWORD64)(ULONG_PTR)image;
    stack[7] = UINT64_C(0x140001010);
    context.Rsp = (DWORD64)(ULONG_PTR)&stack[2];
    context.Rip = base + 4;
    RtlVirtualUnwind(UNW_FLAG_NHANDLER, base, context.Rip, &function,
        &context, &handler_data, &frame, NULL);
    return context.Rip != stack[7] || context.Rsp != (DWORD64)(ULONG_PTR)(stack + 8);
}
