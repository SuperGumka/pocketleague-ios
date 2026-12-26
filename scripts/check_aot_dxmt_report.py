"""Validate the combined AOT-to-DXMT device report."""

import json
from pathlib import Path
import sys


class ReportError(ValueError):
    pass


REQUIRED = {
    "schema_version", "app_build", "source_revision", "aot_fixture",
    "aot_fixture_identity", "aot_guest_sha256", "aot_pe_sha256", "device_model",
    "ios_version", "dxmt_revision", "status", "aot_arm64_executed", "bridge_calls",
    "bridge_arguments_verified", "bridge_return_value", "backend",
    "dxmt_metal_interface_verified", "fallback_attempted", "buffer_created_and_uploaded",
    "shaders_created_from_dxbc", "render_target_created", "render_target_draw_readback_passed",
    "readback_mapped", "expected_corner", "observed_corner", "expected_center",
    "observed_center", "pixel_tolerance", "errors",
}


def validate(report):
    if not isinstance(report, dict):
        raise ReportError("report must be a JSON object")
    missing = sorted(REQUIRED - report.keys())
    if missing:
        raise ReportError("missing fields: " + ", ".join(missing))
    if report["schema_version"] != 1:
        raise ReportError("unsupported schema_version")
    if report["status"] != "passed":
        raise ReportError(f"device run status is {report['status']!r}")
    if not report["aot_arm64_executed"] or not report["bridge_arguments_verified"]:
        raise ReportError("AOT execution or bridge arguments were not verified")
    if report["bridge_calls"] != 1 or report["bridge_return_value"] != 0:
        raise ReportError("bridge call count or returned HRESULT is invalid")
    if report["backend"] != "DXMT / Metal" or not report["dxmt_metal_interface_verified"]:
        raise ReportError("DXMT / Metal backend was not verified")
    if report["fallback_attempted"]:
        raise ReportError("a fallback was attempted")
    for field in ("buffer_created_and_uploaded", "shaders_created_from_dxbc",
                  "render_target_created", "render_target_draw_readback_passed", "readback_mapped"):
        if not report[field]:
            raise ReportError(f"{field} is false")
    if report["pixel_tolerance"] != 0:
        raise ReportError("pixel tolerance must be zero for exact comparison")
    for field in ("expected_corner", "observed_corner", "expected_center", "observed_center"):
        value = report[field]
        if not isinstance(value, str) or len(value) != 8:
            raise ReportError(f"{field} must be eight hexadecimal digits")
        try:
            bytes.fromhex(value)
        except ValueError as exc:
            raise ReportError(f"{field} is not hexadecimal") from exc
    if report["expected_corner"].lower() != report["observed_corner"].lower():
        raise ReportError("corner pixel mismatch")
    if report["expected_center"].lower() != report["observed_center"].lower():
        raise ReportError("center pixel mismatch")
    if report["errors"] != []:
        raise ReportError("report contains errors")
    for field in ("app_build", "source_revision", "aot_fixture_identity", "aot_guest_sha256",
                  "aot_pe_sha256", "device_model", "ios_version", "dxmt_revision"):
        if not isinstance(report[field], str) or not report[field] or report[field] == "unknown":
            raise ReportError(f"{field} is unavailable")
    return report


def load(path):
    try:
        report = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ReportError(f"cannot read report: {exc}") from exc
    return validate(report)


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        raise SystemExit("usage: python -m scripts.check_aot_dxmt_report REPORT.json")
    try:
        report = load(args[0])
    except ReportError as exc:
        raise SystemExit(f"AOT-to-DXMT report rejected: {exc}") from exc
    print(f"AOT-to-DXMT device report passed for {report['device_model']} / iOS {report['ios_version']}")


if __name__ == "__main__":
    main()
