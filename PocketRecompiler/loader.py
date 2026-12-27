"""Prepare a small synthetic PE as inert bytes. Never execute or load host DLLs."""

import struct
from dataclasses import dataclass

from .pe import PEError


@dataclass(frozen=True)
class PreparedImage:
    data: bytes
    base: int
    tls_initial_data: bytes
    unwind_records: tuple
    delay_imports: tuple
    regular_imports: tuple
    tls_index_rva: int | None

    def new_tls_block(self):
        return bytearray(self.tls_initial_data)


def prepare(image, base, symbols=None):
    """Map a synthetic image and bind explicit (lowercase DLL, name or ordinal) symbols.

    Addresses are guest integers. Delay imports are validated and listed, but
    their slots remain untouched until the caller explicitly resolves them.
    """
    symbols = {} if symbols is None else symbols
    if not 0 < image.image_size <= 1024 * 1024 or not 0 <= base <= (1 << 64) - image.image_size:
        raise PEError("image or base outside synthetic loader limits")
    if not image.flags & 2 or image.flags & 0x2000:
        raise PEError("expected a synthetic executable image")
    supported = {"relocation", "import", "delay_import", "iat", "tls", "exception"}
    for name, directory in image.directories.items():
        if any(directory) and name not in supported:
            raise PEError(f"unsupported loader directory: {name}")
    mapped = bytearray(image.image_size)
    mapped[:image.header_size] = image.read(0, image.header_size)
    for section in image.sections:
        size = section.mapped_size
        mapped[section.rva:section.rva + size] = image.read(section.raw_offset, size)

    def section_range(rva, size, flags=0):
        return any(
            section.rva <= rva <= section.rva + (section.virtual_size or section.raw_size) - size
            and section.flags & flags == flags
            for section in image.sections
        )

    def directory(name):
        rva, size = image.directories.get(name, (0, 0))
        if not (rva or size):
            return b""
        if not rva or not size:
            raise PEError(f"invalid {name} directory")
        return image.at_rva(rva, size)

    directory("iat")
    delta = base - image.image_base
    relocations = directory("relocation")
    if delta and not relocations:
        raise PEError("rebasing requires a relocation directory")
    offset = 0
    relocated = set()
    while offset < len(relocations):
        remaining = len(relocations) - offset
        if remaining < 8:
            raise PEError("truncated relocation block")
        page, size = struct.unpack_from("<II", relocations, offset)
        if page & 0xfff or size < 8 or size > remaining or size % 4:
            raise PEError("invalid relocation block")
        for (entry,) in struct.iter_unpack("<H", relocations[offset + 8:offset + size]):
            kind, within_page = entry >> 12, entry & 0xfff
            if kind == 0:
                continue
            if kind != 10:
                raise PEError("unsupported relocation type")
            target = page + within_page
            if not section_range(target, 8) or any(byte in relocated for byte in range(target, target + 8)):
                raise PEError("invalid or overlapping relocation target")
            relocated.update(range(target, target + 8))
            value, = struct.unpack_from("<Q", mapped, target)
            if not 0 <= value + delta < 1 << 64:
                raise PEError("relocation value overflow")
            struct.pack_into("<Q", mapped, target, value + delta)
        offset += size

    def name_at(rva):
        file_offset, available = image.backing(rva)
        value, sep, _ = image.read(file_offset, min(available, 512)).partition(b"\0")
        if not value or not sep or not value.isascii():
            raise PEError("invalid import name")
        return value.decode("ascii")

    delayed = []
    regular = []
    import_slots = set()
    for directory_name, layout in (("import", "<5I"), ("delay_import", "<8I")):
        raw = directory(directory_name)
        if not raw:
            continue
        width = struct.calcsize(layout)
        if len(raw) % width:
            raise PEError(f"invalid {directory_name} descriptor size")
        for fields in struct.iter_unpack(layout, raw):
            if not any(fields):
                break
            delay = directory_name == "delay_import"
            if delay:
                attributes, dll_rva, _, iat, lookup, *_ = fields
                if attributes != 1:
                    raise PEError("unsupported delay import descriptor")
            else:
                lookup, timestamp, _, dll_rva, iat = fields
                if timestamp:
                    raise PEError("unsupported bound imports")
                lookup = lookup or iat
            if not (dll_rva and iat and lookup) or iat % 8 or lookup % 8:
                raise PEError("missing or unaligned import table")
            dll = name_at(dll_rva).lower()
            _, available = image.backing(lookup)
            for index in range(0, available - 7, 8):
                thunk, = struct.unpack("<Q", image.at_rva(lookup + index, 8))
                if not section_range(iat + index, 8, 0x80000000):
                    raise PEError("invalid import address slot")
                if not thunk:
                    break
                ordinal_flag = 1 << 63
                if thunk & ordinal_flag:
                    if thunk & ~(ordinal_flag | 0xffff):
                        raise PEError("invalid import ordinal encoding")
                    key = (dll, thunk & 0xffff)
                else:
                    if thunk >= 1 << 32:
                        raise PEError("invalid import name RVA")
                    image.at_rva(thunk, 2)
                    key = (dll, name_at(thunk + 2))
                slot = iat + index
                if slot in import_slots:
                    raise PEError("duplicate import address slot")
                import_slots.add(slot)
                if delay:
                    delayed.append((slot, key))
                else:
                    struct.pack_into("<Q", mapped, slot, resolve_symbol(symbols, key))
                    regular.append((slot, key))
            else:
                raise PEError("unterminated import lookup table")
        else:
            raise PEError(f"unterminated {directory_name} descriptors")

    tls = directory("tls")
    template = b""
    tls_index_rva = None
    if tls:
        if len(tls) != 40:
            raise PEError("invalid TLS descriptor size")
        tls_rva, _ = image.directories["tls"]
        start, end, index, callbacks, zero_fill, _ = struct.unpack_from("<4Q2I", mapped, tls_rva)
        start, end, index = start - base, end - base, index - base
        if not (0 <= start <= end and section_range(start, end - start)
                and section_range(index, 4, 0x80000000) and end - start + zero_fill <= 4096):
            raise PEError("invalid TLS template or index")
        if callbacks:
            if not section_range(callbacks - base, 8):
                raise PEError("invalid TLS callback array")
            if struct.unpack_from("<Q", mapped, callbacks - base)[0]:
                raise PEError("unsupported TLS callbacks")
        template = bytes(mapped[start:end]) + bytes(zero_fill)
        tls_index_rva = index

    unwind = directory("exception")
    if len(unwind) % 12:
        raise PEError("invalid unwind table size")
    records = []
    last_end = 0
    for start, end, info in struct.iter_unpack("<III", unwind):
        if not (last_end <= start < end and section_range(start, end - start, 0x20000000)
                and info % 4 == 0 and section_range(info, 4)):
            raise PEError("invalid unwind record")
        version_flags, prolog, slots, frame = image.at_rva(info, 4)
        if version_flags != 1 or frame or prolog > end - start:
            raise PEError("unsupported or invalid unwind header")
        codes = image.at_rva(info + 4, ((slots + 1) & ~1) * 2)
        if slots != 1 or not 0 < codes[0] <= prolog or codes[1] & 15 != 2:
            raise PEError("unsupported or invalid unwind codes")
        records.append((start, end, (codes[1] >> 4) * 8 + 8))
        last_end = end
    return PreparedImage(bytes(mapped), base, template, tuple(records), tuple(delayed),
                         tuple(regular), tls_index_rva)


def resolve_symbol(symbols, key):
    address = symbols.get(key)
    if type(address) is not int or not 0 < address < 1 << 64:
        raise PEError(f"unresolved import: {key[0]}!{key[1]}")
    return address


def bind_delay_imports(prepared, symbols):
    data = bytearray(prepared.data)
    for slot, key in prepared.delay_imports:
        struct.pack_into("<Q", data, slot, resolve_symbol(symbols, key))
    return bytes(data)


def unwind_alloc_small_body(record, stack, rsp):
    """Recover (return address, caller RSP) for a known full allocation.

    rsp is an aligned offset in the supplied guest stack snapshot. The caller
    must establish that execution is in the function body, past the prolog
    and before the epilog. This operation does not dispatch exceptions.
    """
    _, _, allocation = record
    if allocation not in range(8, 129, 8) or rsp < 0 or rsp % 16:
        raise PEError("invalid allocated unwind frame")
    slot = rsp + allocation
    if slot + 8 > len(stack):
        raise PEError("unwind return address outside guest stack")
    return struct.unpack_from("<Q", stack, slot)[0], slot + 8
