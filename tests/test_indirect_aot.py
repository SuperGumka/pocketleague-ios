import copy
from pathlib import Path
import subprocess
import tempfile
import unittest

from scripts.build import CLANG, ROOT, WINDOWS
from scripts.check_abi import prepare_fixture
from scripts.check_indirect_aot_report import CASES, validate
from scripts.check_rip_dispatch import prepare


def fixture_report():
    cases = []
    for (name, _, result, status), digit in zip(CASES, "ab"):
        cases.append({
            "name": name, "status": "passed", "fixture_sha256": digit * 64, "expected_sha256": digit * 64,
            "expected_result": result, "observed_result": result, "target_rva": 4208,
            "entry_invoked": 1, "identity_verified": True, "bridge_calls": 1,
            "bridge_status": status, "pointers_verified": 1, "pointer_values": [13, 17],
        })
    return {
        "schema_version": 1, "platform": "iphoneos", "architecture": "arm64", "execution": "linked-aot",
        "hardware_model": "iPhone14,5", "ios": "27.3", "app_build": "1",
        "source_revision": "e" * 40, "sdk": "iphoneos 27.3", "status": "passed", "errors": [],
        "jit_used": False, "dynamic_executable_mapping": 0, "fallback_used": False,
        "cases": cases, "invalid_target": {"status": "invalid-target", "requested_rva": 0xffffffff,
                                           "entry_invoked": 0, "bridge_calls": 0},
    }


class IndirectAOTTests(unittest.TestCase):
    def test_both_results_and_manifest(self):
        report = fixture_report()
        manifest = {"CFBundleVersion": "1", "PocketSignedAOTSource": "e" * 40,
                    "PocketSignedAOTSDK": "iphoneos 27.3",
                    "PocketIndirectIdentity-rip": "a" * 64, "PocketIndirectIdentity-base": "b" * 64}
        validate(report, "iphoneos", manifest)
        with self.assertRaisesRegex(ValueError, "identity"):
            validate(report, "iphoneos", {**manifest, "PocketIndirectIdentity-base": "c" * 64})
        report["cases"][1]["observed_result"] = 324
        with self.assertRaisesRegex(ValueError, "observed_result"):
            validate(report, "iphoneos", manifest)

    def test_wrong_device_or_missing_information(self):
        report = fixture_report()
        for changes in ({"platform": "simulator"}, {"hardware_model": "iPhone15,4"}, {"ios": None}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate({**report, **changes}, "iphoneos")

    def test_rejects_bad_identity_and_missing_bridge_call(self):
        for changes, error in (({"fixture_sha256": "c" * 64}, "identity"),
                               ({"bridge_calls": 0}, "bridge_calls"),
                               ({"pointers_verified": 0}, "pointer")):
            report = fixture_report()
            report["cases"][0].update(changes)
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, error):
                validate(report, "iphoneos")

    def test_invalid_target_requires_no_invocation_or_bridge_call(self):
        for changes in ({"entry_invoked": True}, {"bridge_calls": 1}, {"status": "passed"}):
            report = fixture_report()
            report["invalid_target"].update(changes)
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, "invalid target"):
                validate(report, "iphoneos")

    def test_rejects_unexpected_execution_modes(self):
        for field in ("jit_used", "dynamic_executable_mapping", "fallback_used"):
            report = fixture_report()
            report[field] = 1
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, field):
                validate(report, "iphoneos")

    def test_rejects_malformed_or_incomplete_report(self):
        valid = fixture_report()
        incomplete = copy.deepcopy(valid)
        incomplete["cases"].pop()
        for report in (None, {}, incomplete, {**valid, "errors": None}, {**valid, "schema_version": True}):
            with self.subTest(report=report), self.assertRaises(ValueError):
                validate(report, "iphoneos")

    def test_host_links_both_generated_entries(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            _, signed = prepare_fixture(directory / "signed", signed_identity=True)
            sources = [prepare(form, directory / form, linked=True)[0] for form in ("rip", "base")]
            fixtures, runtime = ROOT / "fixtures", ROOT / "PocketRuntime"
            executable = directory / ("linked.exe" if WINDOWS else "linked")
            subprocess.run([
                *CLANG, "-O2", "-I", fixtures, "-I", runtime, signed, *sources,
                runtime / "signed_probe.c", runtime / "indirect_probe.c",
                fixtures / "indirect_probe_host.c", "-o", executable,
            ], check=True)
            subprocess.run([executable], check=True)
