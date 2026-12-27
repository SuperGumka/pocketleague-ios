.intel_syntax noprefix
.text
.globl pocket_peripheral_guest
pocket_peripheral_guest:
    xor ecx, ecx
    add ecx, [r9]
    xor edx, edx
    add edx, [r9 + 4]
    mov r8d, 0x50455249
    call peripheral_bridge
    ret
peripheral_bridge:
    ret
