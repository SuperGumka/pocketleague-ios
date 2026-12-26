"""Read-only PE32+ metadata and file-backed RVA mapping."""

import struct
from dataclasses import dataclass


class PEError(ValueError):
    pass


DIRECTORIES = (
    "export", "import", "resource", "exception", "security", "relocation",
    "debug", "architecture", "global_pointer", "tls", "load_config",
    "bound_import", "iat", "delay_import", "clr", "reserved",
)


@dataclass(frozen=True)
class Section:
    name: str
    rva: int
    virtual_size: int
    raw_offset: int
    raw_size: int
    flags: int

    @property
    def mapped_size(self):
        return min(self.virtual_size or self.raw_size, self.raw_size)


class Image:
    def __init__(self, data):
        self.data = data
        if self.read(0, 2) != b"MZ":
            raise PEError("invalid DOS signature")
        pe_offset, = self.unpack("<I", 0x3C)
        if pe_offset < 64 or self.read(pe_offset, 4) != b"PE\0\0":
            raise PEError("invalid PE signature")
        machine, count, _, _, _, optional_size, self.flags = self.unpack(
            "<HHIIIHH", pe_offset + 4
        )
        if machine != 0x8664 or not 1 <= count <= 96:
            raise PEError("expected an x86-64 PE image with 1 to 96 sections")
        optional = pe_offset + 24
        self.read(optional, optional_size)
        if optional_size < 112 or self.unpack("<H", optional)[0] != 0x20B:
            raise PEError("expected a PE32+ optional header")
        self.entry, = self.unpack("<I", optional + 16)
        self.image_base, = self.unpack("<Q", optional + 24)
        image_size, self.header_size = self.unpack("<II", optional + 56)
        self.image_size = image_size
        directory_count, = self.unpack("<I", optional + 108)
        if directory_count > (optional_size - 112) // 8:
            raise PEError("truncated PE data directories")
        self.directories = {
            DIRECTORIES[i] if i < len(DIRECTORIES) else str(i):
            self.unpack("<II", optional + 112 + i * 8)
            for i in range(directory_count)
        }

        table = optional + optional_size
        if not table + count * 40 <= self.header_size <= min(len(data), image_size):
            raise PEError("invalid PE header extent")
        self.sections = []
        raw_ranges = []
        virtual_ranges = []
        for i in range(count):
            name, size, rva, raw_size, raw, flags = self.unpack(
                "<8sIIII12xI", table + i * 40
            )
            if raw_size:
                if not self.header_size <= raw <= len(data) - raw_size:
                    raise PEError("section data is outside the file")
                raw_ranges.append((raw, raw + raw_size))
            extent = size or raw_size
            if extent:
                if not self.header_size <= rva <= image_size - extent:
                    raise PEError("section RVA is outside the image")
                virtual_ranges.append((rva, rva + extent))
            self.sections.append(Section(
                name.rstrip(b"\0").decode("ascii", "replace"),
                rva, size, raw, raw_size, flags,
            ))
        for ranges in (raw_ranges, virtual_ranges):
            ranges.sort()
            if any(left[1] > right[0] for left, right in zip(ranges, ranges[1:])):
                raise PEError("overlapping PE sections")

    def read(self, offset, size):
        if not 0 <= offset <= len(self.data) - size:
            raise PEError("truncated PE data")
        return self.data[offset:offset + size]

    def unpack(self, layout, offset):
        return struct.unpack(layout, self.read(offset, struct.calcsize(layout)))

    def backing(self, rva):
        if 0 <= rva < self.header_size:
            return rva, self.header_size - rva
        for section in self.sections:
            offset = rva - section.rva
            if 0 <= offset < section.mapped_size:
                return section.raw_offset + offset, section.mapped_size - offset
        raise PEError(f"RVA 0x{rva:x} has no file backing")

    def at_rva(self, rva, size):
        offset, available = self.backing(rva)
        if size > available:
            raise PEError(f"RVA range at 0x{rva:x} exceeds its backing")
        return self.read(offset, size)

    def module_names(self, directory="import"):
        rva, size = self.directories.get(directory, (0, 0))
        if (rva, size) == (0, 0):
            return []
        delay = directory == "delay_import"
        count = 8 if delay else 5
        width = count * 4
        if not rva or not width <= size <= width * 4096:
            raise PEError(f"invalid {directory} directory extent")
        result = []
        for offset in range(0, size - width + 1, width):
            fields = struct.unpack(f"<{count}I", self.at_rva(rva + offset, width))
            if not any(fields):
                return result
            name_rva = fields[1] if delay else fields[3]
            if delay and not fields[0] & 1:
                name_rva -= self.image_base
            file_offset, available = self.backing(name_rva)
            name, end, _ = self.read(file_offset, min(available, 1024)).partition(b"\0")
            if not name or not end or not name.isascii():
                raise PEError(f"invalid {directory} module name")
            result.append(name.decode("ascii"))
        raise PEError(f"unterminated {directory} table")

    def synthetic_code(self):
        if not self.flags & 2 or self.flags & 0x2000:
            raise PEError("expected an executable synthetic guest image")
        active = [name for name, value in self.directories.items() if any(value)]
        if active:
            raise PEError("unsupported synthetic image directories: " + ", ".join(active))
        executable = [section for section in self.sections if section.flags & 0x20000000]
        if len(executable) != 1:
            raise PEError("the synthetic profile requires a single executable section")
        section = executable[0]
        if (section.flags & 0x80000000 or not 0 < section.mapped_size <= 4096
                or not section.rva <= self.entry < section.rva + section.mapped_size):
            raise PEError("invalid synthetic code section or entry point")
        return section.rva, self.read(section.raw_offset, section.mapped_size)

    def report(self):
        return {
            "format": "PE32+",
            "machine": "x86-64",
            "image_base": self.image_base,
            "entry_rva": self.entry,
            "directories": {key: value for key, value in self.directories.items() if any(value)},
            "sections": [vars(section) for section in self.sections],
            "imports": self.module_names(),
            "delay_imports": self.module_names("delay_import"),
        }
