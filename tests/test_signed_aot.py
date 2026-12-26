import os
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest

from scripts.build import CLANG, ROOT, WINDOWS
from scripts.check_abi import prepare_fixture
from scripts.check_signed_aot_report import CASES, validate
from scripts.signed_aot import verify_header, verify_symbols


class SignedAotTests(unittest.TestCase):
    def test_missing_object_and_wrong_architecture(self):
        with tempfile.TemporaryDirectory() as temp:
            obj = Path(temp) / "guest.o"
            with self.assertRaises(FileNotFoundError):
                verify_header(obj, 1)
            obj.write_bytes(struct.pack("<8I", 0xfeedfacf, 0x01000007, 0, 1, 0, 0, 0, 0))
            with self.assertRaisesRegex(ValueError, "ARM64"):
                verify_header(obj, 1)
            obj.write_bytes(struct.pack("<8I", 0xfeedfacf, 0x0100000c, 0, 1, 0, 0, 0, 0))
            verify_header(obj, 1)

    def test_missing_entry_point(self):
        with self.assertRaisesRegex(ValueError, "_pocket_abi_lifted"):
            verify_symbols("0000000 S _pocket_signed_aot_identity\n")

    def test_host_probe_and_required_link_input(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            _, generated = prepare_fixture(directory, signed_identity=True)
            fixtures = ROOT / "fixtures"
            runtime = ROOT / "PocketRuntime"
            executable = directory / ("probe.exe" if WINDOWS else "probe")
            command = [*CLANG, "-O2", "-I", fixtures, "-I", runtime,
                       fixtures / "signed_probe_host.c", runtime / "signed_probe.c"]
            subprocess.run([*command, generated, "-o", executable], check=True)
            subprocess.run([executable], check=True)
            failure = subprocess.run([*command, "-o", executable], capture_output=True, text=True)
            self.assertNotEqual(failure.returncode, 0)
            self.assertIn("pocket_abi_lifted", failure.stderr)

    def test_report_scope_and_identity(self):
        report = {
            "schema_version": 1, "status": "passed", "execution": "linked-aot",
            "architecture": "arm64", "platform": "simulator", "identity_verified": True,
            "jit_used": False, "dynamic_executable_mapping": False, "fallback_used": False,
            "fixture_sha256": "a" * 64, "expected_sha256": "a" * 64,
            "hardware_model": "arm64", "ios": "27.3", "app_build": "1",
            "source_revision": "example", "sdk": "iphonesimulator 27.3",
            "cases": [{"a": a, "b": 1.75, "d": 3, "e": e, "f": 8, "calls": 1,
                       "pointers_verified": True, "bridge_status": status, "result": result}
                      for a, e, status, result in CASES],
        }
        validate(report, "simulator")
        numeric = {**report, "identity_verified": 1,
                   "cases": [{**case, "pointers_verified": 1} for case in report["cases"]]}
        validate(numeric, "simulator")
        with self.assertRaisesRegex(ValueError, "identity_verified"):
            validate({**numeric, "identity_verified": 2}, "simulator")
        with self.assertRaisesRegex(ValueError, "platform"):
            validate(report, "iphoneos")
        with self.assertRaisesRegex(ValueError, "identity"):
            validate({**report, "expected_sha256": "b" * 64}, "simulator")
        with self.assertRaisesRegex(ValueError, "dynamic_executable_mapping"):
            validate({**report, "dynamic_executable_mapping": True}, "simulator")
