"""Verify the larger linked fixture report, explicitly scoped to iPhone or Simulator."""

import argparse
import json
import math
from pathlib import Path
import re


def validate(report, platform):
    if not isinstance(report, dict):
        raise ValueError("expected an object")
    if (report.get("schema_version") != 1 or report.get("status") != "passed"
            or report.get("platform") != platform):
        raise ValueError("unexpected report platform, schema or status")
    if any(report.get(k) is not False for k in ("jit_used", "dynamic_executable_mapping", "fallback_used")):
        raise ValueError("unexpected execution mode")
    identity = report.get("fixture_sha256")
    if (not isinstance(identity, str) or not re.fullmatch(r"[a-f0-9]{64}", identity)
            or identity != report.get("expected_sha256")):
        raise ValueError("fixture identity mismatch")
    n = report.get("workers")
    if (type(n) is not int or not 1 <= n <= 64 or report.get("calls") != 2 * n
            or report.get("checksum") != 316 * n + n * (n - 1) // 2):
        raise ValueError("worker count, calls or checksum mismatch")
    duration = report.get("execution_ms")
    if type(duration) not in (int, float) or not math.isfinite(duration) or duration < 0:
        raise ValueError("invalid execution time")
    for key in ("hardware_model", "ios", "app_build", "source_revision", "sdk"):
        if not isinstance(report.get(key), str) or not report[key]:
            raise ValueError(f"missing {key}")
    for key in ("footprint_before", "footprint_after"):
        value = report.get(key)
        if key not in report or (value is not None and (type(value) is not int or value < 0)):
            raise ValueError(f"invalid {key}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platform", choices=("iphoneos", "simulator"), default="iphoneos")
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    try:
        report = json.loads(args.report.read_text(encoding="utf-8-sig"))
        validate(report, args.platform)
    except (ValueError, OSError) as exc:
        parser.exit(1, f"Large AOT report failed: {exc}\n")
    print(f"Large linked AOT verified on {args.platform}: {report['workers']} workers, checksum {report['checksum']}")


if __name__ == "__main__":
    main()
