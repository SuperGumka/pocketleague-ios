"""Verify the read-only slot used by the original RIP-relative ABI fixture."""

import struct
from dataclasses import dataclass

from .large_fixture import STEP, WorkerCode
from .loader import prepare
from .pe import PEError


@dataclass(frozen=True)
class RIPFixture:
    code: WorkerCode
    callback_rva: int
    call_slot_rva: int
    scalar_rva: int
    scalar: int


def verify_rip_fixture(image):
    if {name for name, pair in image.directories.items() if any(pair)} != {"relocation"}:
        raise PEError("RIP fixture requires only the relocation directory")
    tables = [s for s in image.sections if s.name == ".rdata" and not s.flags & 0xa0000000]
    texts = [s for s in image.sections if s.flags & 0x20000000 and not s.flags & 0x80000000]
    if (len(tables) != 1 or len(texts) != 1 or tables[0].mapped_size != 16
            or not 1 < texts[0].mapped_size <= 512 or image.entry != texts[0].rva):
        raise PEError("invalid code or read-only data section for RIP fixture")
    text, table = texts[0], tables[0]
    code = image.at_rva(text.rva, text.mapped_size)
    base = image.image_base
    scalar, address = struct.unpack("<2Q", image.at_rva(table.rva, 16))
    callback = address - base
    offset = callback - text.rva
    if not 0 < offset < len(code) or code[offset] != 0xc3 or any(
        byte not in (0, 0xcc) for byte in code[offset + 1:]
    ):
        raise PEError("RIP fixture callback slot does not identify its RET stub")
    preferred = prepare(image, base).data
    rebased = prepare(image, base + STEP).data
    expected = bytearray(preferred)
    struct.pack_into("<Q", expected, table.rva + 8, address + STEP)
    if rebased != expected:
        raise PEError("RIP fixture relocation must update exactly the callback slot")
    return RIPFixture(WorkerCode(image.entry, code[:offset + 1]), callback, table.rva + 8, table.rva, scalar)
