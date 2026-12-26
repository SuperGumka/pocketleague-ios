.intel_syntax noprefix
.text
.globl pocket_abi_entry
pocket_abi_entry:
    push rbx
    sub rsp, 64
    mov rbx, rcx
    mov rax, [rsp + 112]
    mov [rsp + 32], rax
    mov rax, [rsp + 120]
    mov [rsp + 40], rax
    mov rax, [rsp + 128]
    mov [rsp + 48], rax
#if defined(POCKET_SCALE_TWEAK) || defined(POCKET_RIP_DISPATCH)
    call abi_nested
#else
    lea rax, [rip + abi_nested]
    call rax
#endif
    cvttsd2si rax, xmm0
    add rax, rbx
#ifdef POCKET_RIP_DISPATCH
    add rax, qword ptr [rip + pocket_rip_scalar]
#endif
#ifdef POCKET_SCALE_TWEAK
    add rax, POCKET_SCALE_TWEAK
#endif
    add rsp, 64
    pop rbx
    ret

abi_nested:
    sub rsp, 56
    mov rax, [rsp + 96]
    mov [rsp + 32], rax
    mov rax, [rsp + 104]
    mov [rsp + 40], rax
    mov rax, [rsp + 112]
    mov [rsp + 48], rax
#ifdef POCKET_RIP_DISPATCH
#ifdef POCKET_BASE_DISPATCH
    lea rax, [rip + pocket_rip_scalar]
    call qword ptr [rax + 8]
#else
    call qword ptr [rip + pocket_rip_slot]
#endif
#else
    lea rax, [rip + abi_service]
    call rax
#endif
    add rsp, 56
    ret

#if defined(POCKET_SCALE_TWEAK) || defined(POCKET_RIP_DISPATCH)
.globl abi_service
#endif
abi_service:
#ifdef POCKET_NATIVE_REFERENCE
    mov r10, rsp
    and r10d, 15
    cmp r10d, 8
    jne abi_bad_alignment
    mov [rsp + 8], rcx
    mov [rsp + 32], r9
    jmp pocket_abi_callback
abi_bad_alignment:
    pxor xmm0, xmm0
#endif
    ret
#ifdef POCKET_SCALE_TWEAK
.globl abi_end
abi_end:
#endif
