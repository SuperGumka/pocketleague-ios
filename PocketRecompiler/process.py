"""Construct an inert Windows x64 startup state for synthetic images."""

import struct
from dataclasses import dataclass
from enum import Enum

from .loader import PreparedImage, bind_delay_imports, prepare
from .pe import Image, PEError, Section


READ = 0x40000000
WRITE = 0x80000000
EXECUTE = 0x20000000
STACK_SIZE = 4096
RETURN_MARKER = 0


class EntryTransfer(Enum):
    UNSUPPORTED = "raw PE entry transfer is unsupported"


@dataclass(frozen=True)
class InitialThread:
    rip: int
    rsp: int
    stack_base: int
    stack: bytes
    rflags: int
    integer_arguments: tuple[int, int, int, int]
    tls: bytes

    def new_tls_block(self) -> bytearray:
        return bytearray(self.tls)


@dataclass(frozen=True)
class ProcessImage:
    prepared: PreparedImage
    sections: tuple[Section, ...]
    data: bytes
    thread: InitialThread

    def enter_image(self) -> EntryTransfer:
        """Report the raw-entry boundary without interpreting RIP as a host address."""
        return EntryTransfer.UNSUPPORTED


def initialize(data: bytes, base: int, symbols) -> ProcessImage:
    """Prepare a zero-argument synthetic entry with one explicitly allocated TLS slot."""
    image = Image(bytes(data))
    symbols = dict(symbols)
    if type(base) is not int or base < 0x10000 or base % 0x10000:
        raise PEError("invalid synthetic image base")
    for section in image.sections:
        access = section.flags & (READ | WRITE | EXECUTE)
        if not access & READ or access == (READ | WRITE | EXECUTE):
            raise PEError("invalid synthetic section permissions")
    if not any(section.flags & EXECUTE and
               section.rva <= image.entry < section.rva + section.mapped_size
               for section in image.sections):
        raise PEError("entry point must be backed by executable section data")

    prepared = prepare(image, base, symbols)
    if prepared.tls_index_rva is not None and any(
        prepared.tls_index_rva < slot + 8 and slot < prepared.tls_index_rva + 4
        for slot, _ in prepared.regular_imports + prepared.delay_imports
    ):
        raise PEError("TLS index overlaps an import slot")
    # This profile resolves all delay slots explicitly before handing off to AOT.
    mapped = bytearray(bind_delay_imports(prepared, symbols))
    if prepared.tls_index_rva is not None:
        struct.pack_into("<I", mapped, prepared.tls_index_rva, 0)
    # Use logical addresses and one unmapped page between image and modeled stack.
    stack_base = ((base + image.image_size + 4095) & ~4095) + 4096
    stack_top = stack_base + STACK_SIZE
    if stack_top >= 1 << 64:
        raise PEError("synthetic stack address overflow")
    rsp = stack_top - 40
    # The return marker and four shadow slots are initialized to zero.
    thread = InitialThread(base + image.entry, rsp, stack_base, bytes(STACK_SIZE),
                           0x202, (0, 0, 0, 0), prepared.tls_initial_data)
    return ProcessImage(prepared, tuple(image.sections), bytes(mapped), thread)
