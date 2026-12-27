import struct
import unittest

from fixtures import process_fixture as fixture
from PocketRecompiler.pe import PEError
from PocketRecompiler.process import EntryTransfer, initialize
from scripts.check_process import lower
from scripts.check_process_report import validate


class ProcessTests(unittest.TestCase):
    def setUp(self):
        self.data = fixture.build_image()

    def mutate(self, offset, fmt, value):
        changed = bytearray(self.data)
        struct.pack_into(fmt, changed, offset, value)
        return bytes(changed)

    def test_inert_sections_and_two_bases_with_absolute_padding(self):
        for base in (fixture.BASE, fixture.BASE + 0x20000):
            with self.subTest(base=base):
                result = initialize(self.data, base, fixture.SYMBOLS)
                self.assertEqual(result.data[0x1000:0x1017], self.data[0x200:0x217])
                self.assertEqual(result.data[0x2400:0x2600], bytes(0x200))
                self.assertEqual(struct.unpack_from("<Q", result.data, fixture.RELOCATED_POINTER)[0],
                                 base + fixture.ENTRY)
                self.assertEqual(result.data[0x2000:0x2008], self.data[0x400:0x408])

    def test_imports_are_opaque_and_delay_binding_is_explicit(self):
        result = initialize(self.data, fixture.BASE, fixture.SYMBOLS)
        for slot, token in ((fixture.REGULAR_SLOT, 0x101), (fixture.DELAY_SLOT, 0x102)):
            self.assertEqual(struct.unpack_from("<Q", result.data, slot)[0], token)
        self.assertEqual(struct.unpack_from("<Q", result.prepared.data, fixture.DELAY_SLOT)[0], 0x20D0)
        for key in fixture.SYMBOLS:
            with self.subTest(key=key), self.assertRaisesRegex(PEError, "unresolved import"):
                initialize(self.data, fixture.BASE, {k: v for k, v in fixture.SYMBOLS.items() if k != key})

    def test_initial_thread_stack_tls_and_raw_execution_boundary(self):
        process = initialize(self.data, fixture.BASE, fixture.SYMBOLS)
        thread = process.thread
        self.assertEqual(thread.rip, fixture.BASE + fixture.ENTRY)
        self.assertEqual(thread.rsp % 16, 8)
        self.assertEqual(thread.rflags, 0x202)
        self.assertEqual(thread.integer_arguments, (0, 0, 0, 0))
        self.assertEqual(thread.stack[thread.rsp - thread.stack_base:], bytes(40))
        self.assertEqual(struct.unpack_from("<I", process.data, fixture.TLS_INDEX)[0], 0)
        first = thread.new_tls_block()
        first[0] = 9
        self.assertEqual(thread.new_tls_block(), b"\x07\0\0\0")
        self.assertEqual(process.enter_image(), EntryTransfer.UNSUPPORTED)

    def test_invalid_headers_and_overlapping_sections(self):
        for offset, fmt, value, message in (
            (0, "<H", 0, "DOS signature"), (0x84, "<H", 0x14C, "x86-64"),
            (0x98 + 240 + 40 + 12, "<I", 0x1000, "overlapping PE sections"),
            (0x98 + 240 + 40 + 20, "<I", 0x200, "overlapping PE sections"),
        ):
            with self.subTest(offset=offset), self.assertRaisesRegex(PEError, message):
                initialize(self.mutate(offset, fmt, value), fixture.BASE, fixture.SYMBOLS)

    def test_invalid_entry_and_section_permissions(self):
        for entry in (0, 0x999, 0x2000, 0x2600):
            with self.subTest(entry=entry), self.assertRaisesRegex(PEError, "entry point"):
                initialize(self.mutate(0x98 + 16, "<I", entry), fixture.BASE, fixture.SYMBOLS)
        with self.assertRaisesRegex(PEError, "entry point"):
            empty_text = self.mutate(0x98 + 240 + 16, "<I", 0)
            initialize(empty_text, fixture.BASE, fixture.SYMBOLS)
        for flags in (0xE0000020, 0x20000020):
            with self.subTest(flags=flags), self.assertRaisesRegex(PEError, "section permissions"):
                initialize(self.mutate(0x98 + 240 + 36, "<I", flags), fixture.BASE, fixture.SYMBOLS)

    def test_invalid_relocation_tls_and_base(self):
        for offset, fmt, value, message in (
            (0x508, "<H", 0x3140, "unsupported relocation type"),
            (0x548, "<Q", fixture.BASE + 0x3000, "TLS template"),
            (0x550, "<Q", fixture.BASE + fixture.DELAY_SLOT, "TLS index overlaps"),
        ):
            with self.subTest(offset=offset), self.assertRaisesRegex(PEError, message):
                initialize(self.mutate(offset, fmt, value), fixture.BASE, fixture.SYMBOLS)
        for base in (1, fixture.BASE + 1):
            with self.subTest(base=base), self.assertRaisesRegex(PEError, "image base"):
                initialize(self.data, base, fixture.SYMBOLS)

    def test_static_lowering_rejects_modified_entry_or_import_target(self):
        source = lower(self.data)
        self.assertIn("pocket_process_read_value(context)", source)
        self.assertIn("pocket_process_finish(context, value)", source)
        with self.assertRaisesRegex(PEError, "unsupported synthetic process entry"):
            lower(self.mutate(0x200, "<B", 0x90))
        with self.assertRaisesRegex(PEError, "approved synthetic import"):
            lower(self.mutate(0x206, "<i", fixture.DELAY_SLOT - fixture.ENTRY - 10))

    def test_device_report_checks_identity_error_and_entry_boundary(self):
        manifest = {"PocketSignedAOTSource": "a" * 40, "PocketProcessIdentity": "b" * 64,
                    "PocketSignedAOTSDK": "iphoneos 27.3"}
        normal = {"exit_code": 42, "regular_calls": 1, "delay_calls": 1, "finish_argument": 7}
        report = {"schema_version": 1, "status": "passed", "platform": "iphoneos",
                  "execution": "linked-aot", "raw_pe_transfer": "unsupported",
                  "jit_used": False, "dynamic_executable_mapping": 0, "fallback_used": False,
                  "source_revision": "a" * 40, "fixture_identity": "b" * 64, "sdk": "iphoneos 27.3",
                  "ios": "27.3", "hardware_model": "iPhone14,5", "normal": normal, "repeat": normal,
                  "error": {**normal, "exit_code": -23, "finish_argument": -23}}
        validate(report, "iphoneos", manifest)
        for key, value in (("fixture_identity", "c" * 64), ("raw_pe_transfer", "performed"),
                           ("error", normal), ("repeat", {**normal, "regular_calls": True})):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                validate({**report, key: value}, "iphoneos", manifest)

        rejected = {"exit_code": -25, "regular_calls": 0, "delay_calls": 0, "finish_argument": 0}
        manifest_v2 = {**manifest, "PocketProcessReportVersion": 2, "CFBundleVersion": "1"}
        report_v2 = {**report, "schema_version": 2, "app_build": "1",
                     "inert_request": rejected, "external_request": rejected}
        validate(report_v2, "iphoneos", manifest_v2)
        for key, value in (("inert_request", None), ("external_request", normal),
                           ("external_request", {**rejected, "regular_calls": 1}),
                           ("app_build", "2"), ("schema_version", 1)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate({**report_v2, key: value}, "iphoneos", manifest_v2)
