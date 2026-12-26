import struct
import unittest

from PocketRecompiler.abi_fixture import lift_abi_fixture
from PocketRecompiler.lift import LiftError
from PocketRecompiler.pe import PEError
from PocketRecompiler.rip_fixture import verify_rip_fixture
from tests.test_pe_loader import BASE, FixturePE


def fixture(call_slot=0x2008, scalar_slot=0x2000, relocation=0xa008, bad_target=False,
            base_displacement=None):
    pe = FixturePE()
    struct.pack_into("<H", pe.data, 0x86, 3)
    struct.pack_into("<I", pe.data, 0x98 + 56, 0x4000)
    table = 0x98 + 240 + 40
    struct.pack_into("<8sIIII12xI", pe.data, table,
                     b".rdata", 16, 0x2000, 0x200, 0x400, 0x40000040)
    struct.pack_into("<8sIIII12xI", pe.data, table + 40,
                     b".reloc", 12, 0x3000, 0x200, 0x600, 0x42000040)
    pe.directory("relocation", 0x3000, 12)
    code = bytearray.fromhex("48 83 ec 38")
    for source, slot in ((96, 32), (104, 40), (112, 48)):
        code.extend(bytes.fromhex("48 8b 44 24") + bytes([source]))
        code.extend(bytes.fromhex("48 89 44 24") + bytes([slot]))
    if base_displacement is None:
        code.extend(bytes.fromhex("ff 15"))
        code.extend(struct.pack("<i", call_slot - (0x1000 + len(code) + 4)))
    else:
        code.extend(bytes.fromhex("48 8d 05"))
        code.extend(struct.pack("<i", 0x2000 - (0x1000 + len(code) + 4)))
        code.extend(bytes.fromhex("ff 50") + bytes([base_displacement]))
    code.extend(bytes.fromhex("f2 48 0f 2c c0 48 03 05"))
    code.extend(struct.pack("<i", scalar_slot - (0x1000 + len(code) + 4)))
    code.extend(bytes.fromhex("48 83 c4 38 c3 c3"))
    pe.data[0x200:0x200 + len(code)] = code
    pe.put(0x2000, "<2Q", 9, BASE + 0x1000 + len(code) - 1 - int(bad_target))
    if bad_target:
        pe.data[0x200 + len(code) - 1] = 0x90
    struct.pack_into("<II2H", pe.data, 0x600, 0x2000, 12, relocation, 0)
    return pe.image()


class RIPFixtureTests(unittest.TestCase):
    def test_exact_slot_and_scalar(self):
        for displacement in (None, 8):
            proof = verify_rip_fixture(fixture(base_displacement=displacement))
            generated = lift_abi_fixture(proof.code, proof.callback_rva, scaled=True, rip_fixture=proof)
            self.assertIn("abi_service(g, sp - 8);", generated)
            self.assertIn("g->rax += UINT64_C(9);", generated)

    def test_rejects_unproven_call_and_scalar_slots(self):
        for kwargs, error in (({"call_slot": 0x2000}, "call slot"),
                               ({"scalar_slot": 0x2008}, "scalar slot"),
                               ({"base_displacement": 0}, "base-relative call slot")):
            proof = verify_rip_fixture(fixture(**kwargs))
            with self.subTest(kwargs=kwargs), self.assertRaisesRegex(LiftError, error):
                lift_abi_fixture(proof.code, proof.callback_rva, scaled=True, rip_fixture=proof)

    def test_rejects_bad_target_and_wrong_relocation(self):
        for kwargs, error in (({"bad_target": True}, "RET stub"),
                               ({"relocation": 0xa000}, "exactly the callback slot"),
                               ({"relocation": 0x3000}, "unsupported relocation type")):
            with self.subTest(kwargs=kwargs), self.assertRaisesRegex(PEError, error):
                verify_rip_fixture(fixture(**kwargs))
