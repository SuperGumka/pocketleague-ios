.intel_syntax noprefix
.text
#if defined(POCKET_GAP_FP)
.globl gap_fp_original
gap_fp_original:
    sub rsp, 40
    call gap_service
    add rsp, 40
    ret
gap_service:
#ifdef POCKET_GAP_NATIVE
    jmp pocket_gap_fp_bridge
#else
    ret
#endif
#elif defined(POCKET_GAP_CALLBACK)
.globl gap_callback_original
gap_callback_original:
    sub rsp, 40
    call gap_service
    add rsp, 40
    ret
gap_service:
#ifdef POCKET_GAP_NATIVE
    jmp pocket_gap_callback_bridge
#else
    ret
#endif
.globl gap_guest_original
gap_guest_original:
    # INC QWORD PTR [RDX+8] records entry in the shared fixture input.
    .byte 0x48,0xff,0x42,0x08
    # TEST RCX,RCX; JNE success; MOV RAX,-81; RET.
    .byte 0x48,0x85,0xc9,0x75,0x08,0x48,0xc7,0xc0,0xaf,0xff,0xff,0xff,0xc3
    # success: MOV RAX,RCX; ADD RAX,[RDX]; RET.
    .byte 0x48,0x89,0xc8,0x48,0x03,0x02,0xc3
#elif defined(POCKET_GAP_UNWIND)
.globl gap_unwind_original
.seh_proc gap_unwind_original
gap_unwind_original:
    sub rsp, 40
    .seh_stackalloc 40
    .seh_endprologue
    call gap_service
    add rsp, 40
    ret
.seh_endproc
gap_service:
#ifdef POCKET_GAP_NATIVE
    jmp pocket_gap_windows_reference
#else
    ret
#endif
#endif
