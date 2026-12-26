import ctypes
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

from PocketRecompiler.lift import LiftError, lift
from PocketRecompiler.pe import Image, PEError
from scripts.build import GUEST, MAC, RUNTIME, WINDOWS, X64, host_library, oracle_library
from tests.vectors import cases, expected


def bind(path, symbol):
    function = getattr(ctypes.CDLL(str(path)), symbol)
    function.restype = ctypes.c_uint32
    function.argtypes = [ctypes.c_uint32, ctypes.c_uint32, ctypes.POINTER(ctypes.c_ubyte)]
    return function


def run(function, seed, bias, memory):
    # Guard bytes and a byte offset force unaligned guest memory.
    guarded = (ctypes.c_ubyte * (len(memory) + 2)).from_buffer_copy(b"!" + memory + b"?")
    pointer = ctypes.cast(ctypes.byref(guarded, 1), ctypes.POINTER(ctypes.c_ubyte))
    result = function(seed, bias, pointer)
    return result, bytes(guarded)


class SyntheticTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pe = GUEST.read_bytes()
        cls.image = Image(cls.pe)

    def patch_code(self, code):
        section = next(section for section in self.image.sections if section.rva == self.image.entry)
        patch = bytearray(self.pe)
        patch[section.raw_offset:section.raw_offset + len(code)] = code
        return Image(patch)

    def test_image_metadata_and_repeatable_lift(self):
        report = self.image.report()
        self.assertEqual(report["machine"], "x86-64")
        self.assertEqual(report["imports"], [])
        self.assertEqual(report["delay_imports"], [])
        self.assertEqual(lift(self.image), Path(GUEST.parent / "guest.c").read_text(encoding="utf-8"))

    def test_rejects_malformed_image(self):
        with self.assertRaises(PEError):
            Image(self.pe[:64])
        broken = bytearray(self.pe)
        header, = struct.unpack_from("<I", broken, 0x3C)
        struct.pack_into("<H", broken, header + 4, 0xAA64)
        with self.assertRaisesRegex(PEError, "x86-64"):
            Image(broken)

    def test_unsupported_image_directories_are_rejected(self):
        broken = bytearray(self.pe)
        header, = struct.unpack_from("<I", broken, 0x3C)
        struct.pack_into("<II", broken, header + 24 + 112 + 5 * 8, self.image.entry, 8)
        with self.assertRaisesRegex(PEError, "relocation"):
            lift(Image(broken))

    def test_unsupported_instruction_and_memory_range(self):
        with self.assertRaisesRegex(LiftError, "unsupported instruction"):
            lift(self.patch_code(bytes.fromhex("ff e0")))
        with self.assertRaisesRegex(LiftError, "unsupported instruction"):
            lift(self.patch_code(bytes.fromhex("41 03 40 21")))

    def test_invalid_or_overlapping_control_flow(self):
        for code, reason in [
            ("eb fe", "cyclic"),
            ("e9 00 20 00 00", "leaves"),
            ("85 c9 74 01 89 c8 c3", "overlapping"),
            ("e8 fb ff ff ff", "cyclic"),
        ]:
            with self.subTest(code=code), self.assertRaisesRegex(LiftError, reason):
                lift(self.patch_code(bytes.fromhex(code)))

    def test_undefined_state_is_rejected(self):
        for code in ("c3", "74 02 89 c8 c3", "89 c8 66 0f fe c1 c3"):
            with self.subTest(code=code), self.assertRaisesRegex(LiftError, "undefined"):
                lift(self.patch_code(bytes.fromhex(code)))

    def test_explicit_dxmt_bridge_mapping_and_host_abi(self):
        code = bytes.fromhex(
            "b9 01 00 00 00 ba 03 00 00 00 41 b8 11 d3 00 00 "
            "e8 01 00 00 00 c3 c3"
        )
        image = self.patch_code(code)
        base, _ = image.synthetic_code()
        generated = lift(image, bridge_rvas={base + 22})
        self.assertIn("pocket_dxmt_bridge(g->host_context, g->ecx, g->edx, g->r8d, g->buffer)", generated)

        class MockContext(ctypes.Structure):
            _fields_ = [("calls", ctypes.c_uint32), ("operation", ctypes.c_uint32),
                        ("vertex_count", ctypes.c_uint32), ("marker", ctypes.c_uint32),
                        ("return_value", ctypes.c_uint32), ("vertex_data", ctypes.c_size_t)]

        with tempfile.TemporaryDirectory() as directory:
            extension = ".dll" if WINDOWS else ".dylib" if MAC else ".so"
            library = Path(directory) / f"bridge{extension}"
            subprocess.run([
                sys.executable, "-m", "ziglang", "cc", "-shared", "-I", str(RUNTIME),
                "-x", "c", "-", str(Path(__file__).resolve().parents[1] / "fixtures" / "dxmt_bridge_mock.c"),
                "-o", str(library),
            ], input=generated, text=True, check=True)
            execute = ctypes.CDLL(str(library)).pocket_execute_dxmt
            execute.restype = ctypes.c_uint32
            execute.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ubyte)]
            context = MockContext(return_value=0x12345678)
            data = (ctypes.c_ubyte * 24)(*range(24))
            self.assertEqual(execute(ctypes.byref(context), data), 0x12345678)
            self.assertEqual((context.calls, context.operation, context.vertex_count, context.marker),
                             (1, 1, 3, 0xD311))
            self.assertEqual(context.vertex_data, ctypes.addressof(data))
            context.return_value = 0x8007000E
            self.assertEqual(execute(ctypes.byref(context), data), 0x8007000E)

    def test_native_lift_against_reference(self):
        lifted = bind(host_library("O2", False), "pocket_execute")
        for seed, bias, initial in cases():
            return_value, memory = expected(seed, bias, initial)
            self.assertEqual(run(lifted, seed, bias, initial), (return_value, b"!" + memory + b"?"))

    @unittest.skipUnless(X64, "native x86-64 comparator requires an x86-64 host")
    def test_native_x86_matches_pe_bytes_and_lift(self):
        original = bind(oracle_library(), "pocket_guest" if WINDOWS else "pocket_oracle")
        raw_function = original if WINDOWS else bind(oracle_library(), "pocket_guest")
        _, pe_code = self.image.synthetic_code()
        self.assertEqual(ctypes.string_at(raw_function, len(pe_code)), pe_code)
        lifted = bind(host_library("O2", False), "pocket_execute")
        for seed, bias, memory in cases():
            self.assertEqual(run(lifted, seed, bias, memory), run(original, seed, bias, memory))


if __name__ == "__main__":
    unittest.main()
