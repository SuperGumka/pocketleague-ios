"""Check evidence from the PocketLeague iPhone DXMT diagnostic."""

import argparse
import json
from pathlib import Path
import re


def check(report):
    boolean_flags = {
        "dxmt_metal_interface_verified",
        "fallback_attempted",
        "shaders_created_from_dxbc",
        "pipeline_and_draw_verified_by_pixels",
        "readback_mapped",
    }
    expected = {
        "schema_version": 1,
        "status": "passed",
        "stage": "passed",
        "hresult": "0x00000000",
        "backend": "DXMT / Metal",
        "feature_level": 0xB000,
        "dxmt_metal_interface_verified": True,
        "fallback_attempted": False,
        "shaders_created_from_dxbc": True,
        "pipeline_and_draw_verified_by_pixels": True,
        "readback_mapped": True,
        "pixel_tolerance": 0,
        "expected_corner": "0000ffff",
        "expected_center": "00ff00ff",
        "observed_corner": "0000ffff",
        "observed_center": "00ff00ff",
    }
    for key, value in expected.items():
        actual = report.get(key)
        if key in boolean_flags and type(actual) is int and actual in (0, 1):
            actual = bool(actual)
        if type(actual) is not type(value) or actual != value:
            raise ValueError(f"{key} must be {value!r} (observed {actual!r})")
    if not re.fullmatch(r"[a-f0-9]{40}", report.get("source_revision", "")):
        raise ValueError("missing app source revision")
    if not report.get("metal_device") or not report.get("ios_version"):
        raise ValueError("missing Metal device or iOS version")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    try:
        report = json.loads(args.report.read_text(encoding="utf-8"))
        if not isinstance(report, dict):
            raise ValueError("expected a JSON object")
        check(report)
    except (OSError, ValueError, TypeError) as exc:
        parser.exit(1, f"DXMT diagnostic did not pass: {exc}\n")
    print(f"DXMT pixel and backend checks passed on iOS {report['ios_version']}")


if __name__ == "__main__":
    main()
