.intel_syntax noprefix
.text
.globl pocket_dxmt_guest
pocket_dxmt_guest:
    mov ecx, 1
    mov edx, 3
    mov r8d, 0xD311
    call guest_dxmt_bridge
    ret
guest_dxmt_bridge:
    ret
