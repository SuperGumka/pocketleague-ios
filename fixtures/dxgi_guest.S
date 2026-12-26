.intel_syntax noprefix
.text
.globl pocket_dxgi_guest
pocket_dxgi_guest:
    mov ecx, 2
    mov edx, 0
    mov r8d, 0xD612
    call guest_present_bridge
    ret
guest_present_bridge:
    ret
