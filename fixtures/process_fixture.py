"""Original PE32+ fixture with regular, delay, TLS, and relocation data."""

import struct

from PocketRecompiler.pe import DIRECTORIES


BASE = 0x140000000
ENTRY = 0x1000
REGULAR_SLOT = 0x20A0
DELAY_SLOT = 0x20B0
RELOCATED_POINTER = 0x21B0
TLS_INDEX = 0x2188
SYMBOLS = {("fixture.dll", "ReadValue"): 0x101, ("fixture.dll", "Finish"): 0x102}
FINISH_ORDINAL = 17


def build_image(*, ordinal_delay=False):
    data = bytearray(0x800)
    data[:2] = b"MZ"
    struct.pack_into("<I", data, 0x3C, 0x80)
    struct.pack_into("<4sHHIIIHH", data, 0x80, b"PE\0\0", 0x8664, 2, 0, 0, 0, 240, 2)
    optional = 0x98
    struct.pack_into("<H", data, optional, 0x20B)
    struct.pack_into("<I", data, optional + 16, ENTRY)
    struct.pack_into("<QII", data, optional + 24, BASE, 0x1000, 0x200)
    struct.pack_into("<II", data, optional + 56, 0x3000, 0x200)
    struct.pack_into("<H", data, optional + 68, 3)
    struct.pack_into("<QQQQII", data, optional + 72, 0x100000, 0x1000, 0x100000, 0x1000, 0, 16)
    table = optional + 240
    struct.pack_into("<8sIIII12xI", data, table, b".text", 0x200, ENTRY, 0x200, 0x200, 0x60000020)
    struct.pack_into("<8sIIII12xI", data, table + 40, b".data", 0x600, 0x2000, 0x400, 0x400, 0xC0000040)

    def directory(name, rva, size):
        struct.pack_into("<II", data, optional + 112 + DIRECTORIES.index(name) * 8, rva, size)

    def put(rva, fmt, *values):
        struct.pack_into(fmt, data, rva - 0x2000 + 0x400, *values)

    # sub rsp,40; call [ReadValue]; mov ecx,eax; call [Finish]; add rsp,40; ret
    struct.pack_into("<6si4si5s", data, 0x200, b"\x48\x83\xec\x28\xff\x15",
                     REGULAR_SLOT - ENTRY - 10, b"\x89\xc1\xff\x15", DELAY_SLOT - ENTRY - 18,
                     b"\x48\x83\xc4\x28\xc3")
    directory("import", 0x2000, 40)
    put(0x2000, "<5I", 0x2080, 0, 0, 0x2068, REGULAR_SLOT)
    directory("delay_import", 0x2028, 64)
    put(0x2028, "<8I", 1, 0x2068, 0, DELAY_SLOT, 0x2090, 0, 0, 0)
    put(0x2068, "<12s", b"fixture.dll")
    put(0x2080, "<Q", 0x20C0)
    finish_thunk = (1 << 63) | FINISH_ORDINAL if ordinal_delay else 0x20D0
    put(0x2090, "<Q", finish_thunk)
    put(REGULAR_SLOT, "<Q", 0x20C0)
    put(DELAY_SLOT, "<Q", finish_thunk)
    put(0x20C0, "<H10s", 0, b"ReadValue")
    put(0x20D0, "<H7s", 0, b"Finish")
    directory("tls", 0x2140, 40)
    put(0x2140, "<4Q2I", BASE + 0x2180, BASE + 0x2181, BASE + TLS_INDEX, 0, 3, 0)
    put(0x2180, "<B", 7)
    put(TLS_INDEX, "<I", 0xFFFFFFFF)
    put(RELOCATED_POINTER, "<Q", BASE + ENTRY)
    directory("relocation", 0x2100, 28)
    put(0x2100, "<II4H", 0x2000, 16, 0xA140, 0xA148, 0xA150, 0xA1B0)
    put(0x2110, "<II2H", 0x2000, 12, 0, 0)
    return bytes(data)


if __name__ == "__main__":
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--ordinal-delay", action="store_true")
    args = parser.parse_args()
    args.output.write_bytes(build_image(ordinal_delay=args.ordinal_delay))
