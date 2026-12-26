import struct
import unittest

from PocketRecompiler.abi_fixture import lift_abi_fixture
from PocketRecompiler.lift import LiftError
from tests.test_pe_loader import FixturePE


ENTRY = 0x1000
CALLBACK = 0x1080


def fixture(reservation=56, restore=56, target=CALLBACK, first_source=None, first_slot=32,
            after_call=b""):
    pe = FixturePE()
    code = bytearray.fromhex("48 83 ec") + bytes([reservation])
    for source, slot in ((first_source or reservation + 40, first_slot),
                         (reservation + 48, 40), (reservation + 56, 48)):
        code.extend(bytes.fromhex("48 8b 44 24") + bytes([source]))
        code.extend(bytes.fromhex("48 89 44 24") + bytes([slot]))
    code.extend(bytes.fromhex("48 8d 05"))
    code.extend(struct.pack("<i", target - (ENTRY + len(code) + 4)))
    code.extend(bytes.fromhex("ff d0") + after_call)
    code.extend(bytes.fromhex("f2 48 0f 2c c0 48 83 c4") + bytes([restore]) + b"\xc3")
    pe.data[0x200:0x200 + len(code)] = code
    pe.data[0x280] = 0xc3
    return pe.image()


class AbiFixtureTests(unittest.TestCase):
    def test_lifts_restricted_call_and_stack_slots(self):
        source = lift_abi_fixture(fixture(), CALLBACK)
        self.assertIn("abi_service(g, sp - 8);", source)
        self.assertIn("g->stack[sp + (-3)] = g->rax;", source)

    def test_rejects_misaligned_call_and_unbalanced_frame(self):
        with self.assertRaisesRegex(LiftError, "call alignment"):
            lift_abi_fixture(fixture(reservation=64), CALLBACK)
        with self.assertRaisesRegex(LiftError, "invalid ABI stack adjustment"):
            lift_abi_fixture(fixture(restore=48), CALLBACK)

    def test_rejects_shadow_space_write_and_mismatched_argument_types(self):
        for kwargs in ({"first_slot": 24}, {"first_source": 112}):
            with self.subTest(kwargs=kwargs), self.assertRaisesRegex(LiftError, "outgoing stack slot"):
                lift_abi_fixture(fixture(**kwargs), CALLBACK)

    def test_rejects_bad_callback_metadata_or_target(self):
        with self.assertRaisesRegex(LiftError, "callback metadata"):
            lift_abi_fixture(fixture(), CALLBACK + 1)
        with self.assertRaisesRegex(LiftError, "invalid ABI indirect target"):
            lift_abi_fixture(fixture(target=0x3000), CALLBACK)
        with self.assertRaisesRegex(LiftError, "distinct acyclic call targets"):
            lift_abi_fixture(fixture(target=ENTRY), CALLBACK)

    def test_rejects_volatile_argument_reuse_after_call(self):
        image = fixture(after_call=bytes.fromhex("48 89 cb"))  # MOV RBX, RCX
        with self.assertRaisesRegex(LiftError, "unsupported ABI instruction or state"):
            lift_abi_fixture(image, CALLBACK)
