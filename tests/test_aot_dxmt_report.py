import tempfile
import unittest
from pathlib import Path

from scripts.check_aot_dxmt_report import ReportError, load, validate


def passing_report():
    return {
        "schema_version": 1,
        "app_build": "1",
        "source_revision": "0123456789abcdef",
        "aot_fixture": "fixtures/dxmt_guest.S",
        "aot_fixture_identity": "synthetic-dxmt-call-v1",
        "aot_guest_sha256": "a" * 64,
        "aot_pe_sha256": "b" * 64,
        "device_model": "iPhone14,5",
        "ios_version": "27.3",
        "dxmt_revision": "894091fc2525a7f3efb711a8f49a7ba0529c0d03",
        "status": "passed",
        "aot_arm64_executed": True,
        "bridge_calls": 1,
        "bridge_arguments_verified": True,
        "bridge_return_value": 0,
        "backend": "DXMT / Metal",
        "dxmt_metal_interface_verified": True,
        "fallback_attempted": False,
        "buffer_created_and_uploaded": True,
        "shaders_created_from_dxbc": True,
        "render_target_created": True,
        "render_target_draw_readback_passed": True,
        "readback_mapped": True,
        "expected_corner": "0000ffff",
        "observed_corner": "0000ffff",
        "expected_center": "00ff00ff",
        "observed_center": "00ff00ff",
        "pixel_tolerance": 0,
        "errors": [],
    }


class AOTDXMTReportTests(unittest.TestCase):
    def test_passing_report(self):
        self.assertEqual(validate(passing_report())["status"], "passed")

    def test_missing_field_rejected(self):
        report = passing_report()
        del report["aot_pe_sha256"]
        with self.assertRaisesRegex(ReportError, "missing fields"):
            validate(report)

    def test_wrong_backend_rejected(self):
        report = passing_report()
        report["backend"] = "WARP"
        with self.assertRaisesRegex(ReportError, "backend"):
            validate(report)

    def test_fallback_rejected(self):
        report = passing_report()
        report["fallback_attempted"] = True
        with self.assertRaisesRegex(ReportError, "fallback"):
            validate(report)

    def test_bridge_count_and_result_rejected(self):
        report = passing_report()
        report["bridge_calls"] = 0
        with self.assertRaisesRegex(ReportError, "bridge call"):
            validate(report)

    def test_buffer_or_shader_failure_rejected(self):
        for field in ("buffer_created_and_uploaded", "shaders_created_from_dxbc"):
            report = passing_report()
            report[field] = False
            with self.subTest(field=field), self.assertRaisesRegex(ReportError, field):
                validate(report)

    def test_wrong_pixels_and_tolerance_rejected(self):
        report = passing_report()
        report["observed_center"] = "ffffffff"
        with self.assertRaisesRegex(ReportError, "center pixel"):
            validate(report)
        report = passing_report()
        report["pixel_tolerance"] = 1
        with self.assertRaisesRegex(ReportError, "tolerance"):
            validate(report)

    def test_malformed_report_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "report.json"
            path.write_text("{broken", encoding="utf-8")
            with self.assertRaisesRegex(ReportError, "cannot read report"):
                load(path)

    def test_failed_setup_report_not_misreported_as_pass(self):
        report = passing_report()
        report["status"] = "failed"
        report["stage"] = "create vertex shader"
        report["errors"] = ["HRESULT 0x8007000e"]
        with self.assertRaisesRegex(ReportError, "device run status"):
            validate(report)


if __name__ == "__main__":
    unittest.main()
