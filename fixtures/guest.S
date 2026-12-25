.intel_syntax noprefix
.text
.globl pocket_guest
pocket_guest:
    mov eax, ecx
    add eax, dword ptr [r8]
    test ecx, ecx
    jz guest_zero
    call guest_mix
    jmp guest_vector
guest_zero:
    xor eax, edx
guest_vector:
    movd xmm0, eax
    pshufd xmm0, xmm0, 0
    movdqu xmm1, xmmword ptr [r8 + 4]
    paddd xmm1, xmm0
    movdqu xmmword ptr [r8 + 20], xmm1
    movd eax, xmm1
    ret
guest_mix:
    xor eax, edx
    add eax, ecx
    ret
