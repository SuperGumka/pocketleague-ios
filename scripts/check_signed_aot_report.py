"""Check evidence from one linked AOT ABI app run."""

import argparse
import json
from pathlib import Path
import re


CASES = (
    (2, 5, 0, "000000000000013b"),
    (0, 5, -73, "ffffffffffffffb7"),
    (0, 6, -74, "ffffffffffffffb6"),
)


def validate(report, platform):
    if not isinstance(report, dict):
        raise ValueError("expected an object")
    for key, expected in {
        "schema_version": 1, "status": "passed", "execution": "linked-aot",
        "architecture": "arm64", "platform": platform,
        "jit_used": False,
        "dynamic_executable_mapping": False, "fallback_used": False,
    }.items():
        value = report.get(key)
        if type(value) is not type(expected) or value != expected:
            raise ValueError(f"unexpected {key}: {value!r}")
    # Foundation boxes C integer flags as JSON numbers on some targets.
    verified = report.get("identity_verified")
    if type(verified) not in (int, bool) or verified != 1:
        raise ValueError(f"unexpected identity_verified: {verified!r}")
    identity = report.get("fixture_sha256")
    if (not isinstance(identity, str) or not re.fullmatch(r"[a-f0-9]{64}", identity)
            or identity != report.get("expected_sha256")):
        raise ValueError("fixture identity mismatch")
    for key in ("hardware_model", "ios", "app_build", "source_revision", "sdk"):
        if not isinstance(report.get(key), str) or not report[key]:
            raise ValueError(f"missing {key}")
    cases = report.get("cases")
    if not isinstance(cases, list) or len(cases) != len(CASES):
        raise ValueError("incomplete bridge case results")
    for actual, (a, e, status, result) in zip(cases, CASES):
        expected = {"a": a, "b": 1.75, "d": 3, "e": e, "f": 8, "calls": 1,
                    "pointers_verified": True, "bridge_status": status, "result": result}
        if actual != expected or type(actual.get("pointers_verified")) not in (int, bool):
            raise ValueError(f"invalid bridge case for a={a}, e={e}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platform", choices=("iphoneos", "simulator"), default="iphoneos")
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    try:
        report = json.loads(args.report.read_text(encoding="utf-8-sig"))
        validate(report, args.platform)
    except (ValueError, OSError) as exc:
        parser.exit(1, f"Signed AOT report failed: {exc}\n")
    print(f"Linked AOT ABI verified on {report['platform']} ({report['hardware_model']})")


if __name__ == "__main__":
    main()
