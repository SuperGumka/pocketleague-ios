"""Translate the finite instruction sequences of the three ABI gap fixtures."""

import hashlib
import struct

from .lift import LiftError
from .loader import prepare


PROLOG = bytes.fromhex("48 83 ec 28")
EPILOG = bytes.fromhex("48 83 c4 28 c3")
LEAF = bytes.fromhex("48 ff 42 08 48 85 c9 75 08 48 c7 c0 af ff ff ff c3 48 89 c8 48 03 02 c3")


def lift_gap_fixture(image, form):
    if form not in ("fp", "callback", "unwind"):
        raise LiftError("unknown ABI gap fixture")
    if not image.flags & 2 or image.flags & 0x2000:
        raise LiftError("expected an executable ABI gap fixture")
    active = {name for name, pair in image.directories.items() if any(pair)}
    if active != ({"exception"} if form == "unwind" else set()):
        raise LiftError("unexpected ABI gap fixture metadata")
    sections = [s for s in image.sections if s.flags & 0x20000000]
    if (len(sections) != 1 or sections[0].flags & 0x80000000
            or sections[0].rva != image.entry or not 15 <= sections[0].mapped_size <= 256):
        raise LiftError("invalid ABI gap text section")
    code = image.at_rva(image.entry, sections[0].mapped_size)
    if code[:5] != PROLOG + b"\xe8" or code[9:14] != EPILOG:
        raise LiftError("unsupported ABI gap prolog, CALL, or epilog")
    displacement, = struct.unpack_from("<i", code, 5)
    if 9 + displacement != 14 or code[14] != 0xc3:
        raise LiftError("ABI gap call does not target the approved RET stub")
    tail = LEAF if form == "callback" else b""
    if code[15:15 + len(tail)] != tail or any(x not in (0, 0xcc) for x in code[15 + len(tail):]):
        raise LiftError("invalid ABI gap guest callback body or text padding")
    if form == "unwind":
        records = prepare(image, image.image_base).unwind_records
        if records != ((image.entry, image.entry + 14, 40),):
            raise LiftError("unwind record does not match the ABI gap prolog")

    identity = hashlib.sha256(image.data).hexdigest()
    prefix = f'#include "gap_probe.h"\nconst char pocket_gap_{form}_identity[] = "{identity}";\n'
    if form == "fp":
        return prefix + """
double pocket_gap_fp_entry(uint64_t a, double b, GapInput *p, double d) {
    return pocket_gap_fp_bridge(a, b, p, d);
}
"""
    if form == "callback":
        return prefix + """
int64_t pocket_gap_guest_entry(uint64_t a, GapInput *p) {
    ++p->guest_hits;
    if (!a) return -81;
    return (int64_t)(a + p->value);
}

int64_t pocket_gap_callback_entry(uint64_t a, GapInput *p) {
    return pocket_gap_callback_bridge(a, p);
}
"""
    return prefix + """
__attribute__((noinline))
unsigned pocket_gap_unwind_entry(PocketGapResult *result, uint64_t caller) {
    // Guest call's return word follows the allocation described by the PE.
    uint64_t stack[8] = {0};
    stack[7] = caller;
    uintptr_t caller_ip = 0;
#if defined(__APPLE__) && defined(__aarch64__)
    caller_ip = (uintptr_t)__builtin_extract_return_addr(__builtin_return_address(0));
#endif
    return pocket_gap_unwind_bridge(result, stack, 64, 16, 40, caller_ip);
}
"""
