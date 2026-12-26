import struct
import unittest

from PocketRecompiler.abi_fixture import lift_abi_fixture
from PocketRecompiler.large_fixture import MAGIC, STEP, verify_table
from PocketRecompiler.lift import LiftError
from PocketRecompiler.pe import Image, PEError
from scripts.check_large_aot_report import validate
from tests.test_abi_fixture import CALLBACK, fixture
from tests.test_pe_loader import BASE, FixturePE


def image_with_table(entry=BASE + 0x1000, first=0xa010, last=0xa020):
    pe = FixturePE()
    struct.pack_into("<H", pe.data, 0x86, 3)
    struct.pack_into("<I", pe.data, 0x98 + 56, 0x4000)
    table = 0x98 + 240 + 40
    struct.pack_into("<8sIIII12xI", pe.data, table,
                     b".rdata", 40, 0x2000, 0x200, 0x400, 0x40000040)
    struct.pack_into("<8sIIII12xI", pe.data, table + 40,
                     b".reloc", 16, 0x3000, 0x200, 0x600, 0x42000040)
    pe.directory("relocation", 0x3000, 16)
    pe.data[0x200:0x202] = b"\x90\xc3"
    pe.put(0x2000, "<8sII3Q", MAGIC, 1, 0, entry, BASE + 0x1001, BASE + 0x1002)
    struct.pack_into("<II4H", pe.data, 0x600, 0x2000, 16, first, 0xa018, last, 0)
    return Image(bytes(pe.data))


class LargeAOTTests(unittest.TestCase):
    def test_exact_rebased_table(self):
        base, rows = verify_table(image_with_table())
        self.assertEqual(len(rows), 1)
        worker, callback, preferred, rebased = rows[0]
        self.assertEqual((worker.entry, callback, preferred, rebased),
                         (0x1000, 0x1001, base + 0x1000, base + STEP + 0x1000))

    def test_rejects_relocation_and_invalid_references(self):
        for kwargs, error in (
            ({"first": 0x3010}, "unsupported relocation type"),
            ({"last": 0xa028}, "relocation target"),
            ({"last": 0}, "exactly the scaled table"),
            ({"entry": BASE + 0x3000}, "worker target"),
        ):
            with self.subTest(kwargs=kwargs), self.assertRaisesRegex(PEError, error):
                verify_table(image_with_table(**kwargs))

    def test_rejects_unresolved_call(self):
        with self.assertRaisesRegex(LiftError, "invalid ABI indirect target"):
            lift_abi_fixture(fixture(target=0x3000), CALLBACK, scaled=True)

    def test_report_rejects_identity_and_output_mismatch(self):
        report = {
            "schema_version": 1, "status": "passed", "platform": "simulator",
            "jit_used": False, "dynamic_executable_mapping": False, "fallback_used": False,
            "fixture_sha256": "a" * 64, "expected_sha256": "a" * 64,
            "workers": 4, "calls": 8, "checksum": 1270, "execution_ms": 1.0,
            "hardware_model": "arm64", "ios": "27.3", "app_build": "1",
            "source_revision": "example", "sdk": "iphonesimulator 27.3",
            "footprint_before": None, "footprint_after": 15_000_000,
        }
        validate(report, "simulator")
        for changes, error in (({"expected_sha256": "b" * 64}, "identity"),
                               ({"checksum": 0}, "checksum"), ({"jit_used": True}, "execution mode")):
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, error):
                validate({**report, **changes}, "simulator")
