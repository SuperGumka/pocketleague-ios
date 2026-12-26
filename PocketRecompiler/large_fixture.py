"""Verify the DIR64 table for the original scaled ABI fixture."""

import struct
from dataclasses import dataclass

from .loader import prepare
from .pe import PEError


MAGIC = b"PKSCALE1"
STEP = 0x200000
LIMIT = 64


@dataclass(frozen=True)
class WorkerCode:
    entry: int
    code: bytes

    def synthetic_code(self):
        return self.entry, self.code


def verify_table(image):
    active = {name for name, pair in image.directories.items() if any(pair)}
    if active != {"relocation"}:
        raise PEError("scaled fixture requires only the relocation directory")
    tables = [s for s in image.sections if s.name == ".rdata" and not s.flags & 0xa0000000]
    text = [s for s in image.sections if s.name == ".text" and s.flags & 0x20000000
            and not s.flags & 0x80000000]
    if len(tables) != 1 or len(text) != 1:
        raise PEError("scaled fixture requires a read-only table and executable text")
    table, code = tables[0], text[0]
    header = image.at_rva(table.rva, 16)
    magic, count, reserved = struct.unpack("<8sII", header)
    if (magic != MAGIC or reserved or not 1 <= count <= LIMIT
            or table.mapped_size != 16 + 24 * count):
        raise PEError("malformed scaled fixture table")

    base = image.image_base
    preferred = prepare(image, base).data
    rebased = prepare(image, base + STEP).data
    expected_rebase = bytearray(preferred)
    rows = []
    previous_end = code.rva
    for i in range(count):
        offset = table.rva + 16 + i * 24
        absolute = struct.unpack_from("<3Q", preferred, offset)
        entry, callback, end = (address - base for address in absolute)
        if (not previous_end <= entry < callback < end <= code.rva + code.mapped_size
                or end - callback != 1 or image.at_rva(callback, 1) != b"\xc3"
                or end - entry > 512):
            raise PEError(f"invalid or overlapping scaled worker target {i}")
        if i == 0 and entry != image.entry:
            raise PEError("scaled fixture PE entry differs from its first worker")
        previous_end = end
        struct.pack_into("<3Q", expected_rebase, offset, *(value + STEP for value in absolute))
        relocated_entry, = struct.unpack_from("<Q", rebased, offset)
        rows.append((WorkerCode(entry, image.at_rva(entry, end - entry)), callback, absolute[0], relocated_entry))
    if rebased != expected_rebase:
        raise PEError("DIR64 relocations did not update exactly the scaled table")
    return base, rows
