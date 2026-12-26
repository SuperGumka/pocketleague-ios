import copy
import struct
import unittest

from PocketRecompiler.gap_fixture import lift_gap_fixture
from PocketRecompiler.lift import LiftError
from scripts.check_abi_gap_report import validate
from tests.test_pe_loader import FixturePE


def report_fixture():
    return {
        "schema_version": 1, "status": "passed", "errors": [], "unavailable": [],
        "platform": "iphoneos", "architecture": "arm64", "hardware_model": "iPhone14,5",
        "ios": "27.3", "app_build": "1", "source_revision": "a" * 40, "sdk": "iphoneos 27.3",
        "optimization": "O2", "execution": "linked-aot", "jit_used": False,
        "dynamic_executable_mapping": 0, "fallback_used": False,
        "fixtures": {"fp": "a" * 64, "callback": "b" * 64, "unwind": "c" * 64},
        "fp": {"integer_argument": 7, "pointer_value": 13, "fp_argument_bits": [
            "3ff0000000000001", "bfe0000000000000"], "expected": 5.25, "observed": 5.25, "bridge_calls": 1},
        "callback": {"seeds": [9, 0], "pointer_values": [17, 17], "expected": [26, -81],
                     "observed": [26, -81], "bridge_calls": 2, "guest_invocations": 2},
        "unwind": {"format": "UWOP_ALLOC_SMALL", "allocation_bytes": 40,
                   "expected_guest_rip": 0x1234, "guest_rip": 0x1234, "expected_guest_rsp_offset": 64,
                   "guest_rsp_offset": 64, "bridge_calls": 1, "native_entry_seen": True,
                   "native_caller_seen": 1, "native_step_bytes": 80},
    }


def manifest_fixture():
    return {
        "CFBundleVersion": "1", "PocketSignedAOTSource": "a" * 40, "PocketSignedAOTSDK": "iphoneos 27.3",
        "PocketGapIdentity-fp": "a" * 64, "PocketGapIdentity-callback": "b" * 64,
        "PocketGapIdentity-unwind": "c" * 64,
    }


class ReportTests(unittest.TestCase):
    def test_passing_report_matches_manifest(self):
        validate(report_fixture(), "iphoneos", manifest_fixture())

    def test_incorrect_result_and_argument_precision(self):
        for field, value in (("observed", 4.25), ("fp_argument_bits", ["3ff0000000000000", "bfe0000000000000"])):
            report = report_fixture()
            report["fp"][field] = value
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "floating-point"):
                validate(report, "iphoneos")

    def test_wrong_identity(self):
        manifest = {**manifest_fixture(), "PocketGapIdentity-callback": "e" * 64}
        with self.assertRaisesRegex(ValueError, "identity"):
            validate(report_fixture(), "iphoneos", manifest)

    def test_missing_callback_and_incorrect_call_count(self):
        for field in ("guest_invocations", "bridge_calls"):
            report = report_fixture()
            report["callback"][field] = 1
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "count"):
                validate(report, "iphoneos")

    def test_guest_and_live_unwind_mismatches(self):
        for field, value in (("guest_rsp_offset", 56), ("guest_rip", 0),
                             ("native_step_bytes", 0), ("native_caller_seen", False)):
            report = report_fixture()
            report["unwind"][field] = value
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "unwind"):
                validate(report, "iphoneos")

    def test_forbidden_execution_flags(self):
        for key in ("jit_used", "dynamic_executable_mapping", "fallback_used"):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                validate({**report_fixture(), key: True}, "iphoneos")

    def test_malformed_and_wrong_platform(self):
        incomplete = copy.deepcopy(report_fixture())
        del incomplete["callback"]
        for value in (None, {}, incomplete, {**report_fixture(), "platform": "simulator"},
                      {**report_fixture(), "hardware_model": ""}):
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate(value, "iphoneos")


class LiftTests(unittest.TestCase):
    def test_rejects_unproven_call_target(self):
        pe = FixturePE()
        code = bytes.fromhex("48 83 ec 28 e8 05 00 00 00 48 83 c4 28 c3 c3")
        struct.pack_into("<I", pe.data, 0x98 + 240 + 8, len(code))
        pe.data[0x200:0x200 + len(code)] = code
        self.assertIn("return pocket_gap_fp_bridge", lift_gap_fixture(pe.image(), "fp"))
        pe.data[0x205] = 0xfe
        with self.assertRaisesRegex(LiftError, "approved RET"):
            lift_gap_fixture(pe.image(), "fp")
