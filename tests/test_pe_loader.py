import struct
import unittest

from PocketRecompiler.loader import bind_delay_imports, prepare, unwind_alloc_small_body
from PocketRecompiler.pe import DIRECTORIES, Image, PEError


BASE = 0x140000000


class FixturePE:
    """Original PE shell with independent metadata and code/data sections."""

    def __init__(self):
        self.data = bytearray(0x800)
        self.data[:2] = b"MZ"
        struct.pack_into("<I", self.data, 0x3c, 0x80)
        self.data[0x80:0x84] = b"PE\0\0"
        struct.pack_into("<HHIIIHH", self.data, 0x84, 0x8664, 2, 0, 0, 0, 240, 2)
        optional = 0x98
        struct.pack_into("<H", self.data, optional, 0x20b)
        struct.pack_into("<I", self.data, optional + 16, 0x1000)
        struct.pack_into("<QII", self.data, optional + 24, BASE, 0x1000, 0x200)
        struct.pack_into("<II", self.data, optional + 56, 0x3000, 0x200)
        struct.pack_into("<I", self.data, optional + 108, 16)
        table = optional + 240
        struct.pack_into("<8sIIII12xI", self.data, table,
                         b".text", 0x200, 0x1000, 0x200, 0x200, 0x60000020)
        struct.pack_into("<8sIIII12xI", self.data, table + 40,
                         b".data", 0x600, 0x2000, 0x400, 0x400, 0xc0000040)
        self.data[0x200] = 0xc3

    def directory(self, name, rva, size):
        struct.pack_into("<II", self.data, 0x98 + 112 + DIRECTORIES.index(name) * 8, rva, size)

    def put(self, rva, fmt, *values):
        struct.pack_into(fmt, self.data, rva - 0x2000 + 0x400, *values)

    def image(self):
        return Image(bytes(self.data))


def import_image(delay):
    pe = FixturePE()
    if delay:
        pe.directory("delay_import", 0x2000, 64)
        pe.put(0x2000, "<8I", 1, 0x2060, 0, 0x2090, 0x2080, 0, 0, 0)
    else:
        pe.directory("import", 0x2000, 40)
        pe.put(0x2000, "<5I", 0x2080, 0, 0, 0x2060, 0x2090)
    pe.put(0x2060, "<12s", b"HOST.dll")
    pe.put(0x2080, "<Q", 0x20a0)
    pe.put(0x2090, "<Q", 0x20a0)
    pe.put(0x20a0, "<H8s", 0, b"example")
    return pe


class LoaderTests(unittest.TestCase):
    def test_bad_header(self):
        with self.assertRaisesRegex(PEError, "truncated"):
            Image(FixturePE().data[:0x110])

    def test_rebase_at_two_bases(self):
        pe = FixturePE()
        pe.directory("relocation", 0x2000, 12)
        pe.put(0x2000, "<IIHH", 0x2000, 12, 0xa018, 0)
        pe.put(0x2018, "<Q", BASE + 0x1000)
        image = pe.image()
        for base in (BASE, BASE - 0x10000, BASE + 0x20000):
            with self.subTest(base=base):
                mapped = prepare(image, base).data
                self.assertEqual(struct.unpack_from("<Q", mapped, 0x2018)[0], base + 0x1000)
                self.assertEqual(mapped[0x2400:0x2600], bytes(0x200))

    def test_bad_relocation_target_and_type(self):
        for entry, message in ((0xa5fc, "relocation target"), (0x3018, "relocation type")):
            pe = FixturePE()
            pe.directory("relocation", 0x2000, 12)
            pe.put(0x2000, "<IIHH", 0x2000, 12, entry, 0)
            with self.subTest(entry=entry), self.assertRaisesRegex(PEError, message):
                prepare(pe.image(), BASE)

    def test_regular_import_success_and_failure(self):
        image = import_image(False).image()
        with self.assertRaisesRegex(PEError, "unresolved import"):
            prepare(image, BASE)
        mapped = prepare(image, BASE, {("host.dll", "example"): 0x12345678})
        self.assertEqual(struct.unpack_from("<Q", mapped.data, 0x2090)[0], 0x12345678)

    def test_delay_slot_changes_only_on_explicit_resolution(self):
        prepared = prepare(import_image(True).image(), BASE)
        with self.assertRaisesRegex(PEError, "unresolved import"):
            bind_delay_imports(prepared, {})
        self.assertEqual(struct.unpack_from("<Q", prepared.data, 0x2090)[0], 0x20a0)
        bound = bind_delay_imports(prepared, {("host.dll", "example"): 0x12345678})
        self.assertEqual(struct.unpack_from("<Q", bound, 0x2090)[0], 0x12345678)
        self.assertEqual(struct.unpack_from("<Q", prepared.data, 0x2090)[0], 0x20a0)

    def test_malformed_delay_descriptor(self):
        pe = import_image(True)
        pe.put(0x2000, "<I", 0)
        with self.assertRaisesRegex(PEError, "delay import descriptor"):
            prepare(pe.image(), BASE)

    def test_explicit_regular_and_delay_ordinals(self):
        ordinal = (1 << 63) | 17
        key = ("host.dll", 17)
        fake_target = 0x12345678
        for delay in (False, True):
            with self.subTest(delay=delay):
                pe = import_image(delay)
                pe.put(0x2080, "<Q", ordinal)
                pe.put(0x2090, "<Q", ordinal)
                symbols = {key: fake_target}
                if delay:
                    prepared = prepare(pe.image(), BASE, symbols)
                    self.assertEqual(prepared.delay_imports, ((0x2090, key),))
                    with self.assertRaisesRegex(PEError, "unresolved import"):
                        bind_delay_imports(prepared, {("host.dll", "17"): fake_target})
                    mapped = bind_delay_imports(prepared, symbols)
                    self.assertEqual(struct.unpack_from("<Q", prepared.data, 0x2090)[0], ordinal)
                else:
                    with self.assertRaisesRegex(PEError, "unresolved import"):
                        prepare(pe.image(), BASE, {("host.dll", "17"): fake_target})
                    prepared = prepare(pe.image(), BASE, symbols)
                    self.assertEqual(prepared.regular_imports, ((0x2090, key),))
                    mapped = prepared.data
                self.assertEqual(struct.unpack_from("<Q", mapped, 0x2090)[0], fake_target)

    def test_ordinal_reserved_bits_are_rejected(self):
        for delay in (False, True):
            with self.subTest(delay=delay):
                pe = import_image(delay)
                pe.put(0x2080, "<Q", (1 << 63) | (1 << 16) | 17)
                with self.assertRaisesRegex(PEError, "invalid import ordinal encoding"):
                    prepare(pe.image(), BASE)

    def test_tls_instances_and_invalid_template(self):
        pe = FixturePE()
        pe.directory("tls", 0x2000, 40)
        pe.put(0x2000, "<4Q2I", BASE + 0x2040, BASE + 0x2043, BASE + 0x2048, 0, 2, 0)
        pe.put(0x2040, "<3s", b"abc")
        prepared = prepare(pe.image(), BASE)
        first, second = prepared.new_tls_block(), prepared.new_tls_block()
        first[0] = 0
        self.assertEqual(second, b"abc\0\0")
        pe.put(0x2008, "<Q", BASE + 0x3000)
        with self.assertRaisesRegex(PEError, "TLS template"):
            prepare(pe.image(), BASE)

    def test_unwind_stack_allocation_record_and_corrupt_codes(self):
        pe = FixturePE()
        pe.data[0x200:0x20a] = bytes.fromhex("48 83 ec 28 90 48 83 c4 28 c3")
        pe.directory("exception", 0x2000, 12)
        pe.put(0x2000, "<III", 0x1000, 0x100a, 0x2020)
        pe.put(0x2020, "<8B", 1, 4, 1, 0, 4, 0x42, 0, 0)
        records = prepare(pe.image(), BASE).unwind_records
        self.assertEqual(records, ((0x1000, 0x100a, 40),))
        stack = bytearray(64)
        struct.pack_into("<Q", stack, 56, BASE + 0x1010)
        self.assertEqual(unwind_alloc_small_body(records[0], stack, 16), (BASE + 0x1010, 64))
        with self.assertRaisesRegex(PEError, "invalid allocated unwind frame"):
            unwind_alloc_small_body(records[0], stack, 8)
        with self.assertRaisesRegex(PEError, "outside guest stack"):
            unwind_alloc_small_body(records[0], stack[:56], 16)
        pe.put(0x2024, "<B", 5)
        with self.assertRaisesRegex(PEError, "unwind codes"):
            prepare(pe.image(), BASE)


if __name__ == "__main__":
    unittest.main()
