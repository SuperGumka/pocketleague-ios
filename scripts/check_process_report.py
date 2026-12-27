"""Verify linked synthetic startup diagnostics against an Apple bundle manifest."""

import argparse
import json
import plistlib
from pathlib import Path
import re
import zipfile

from scripts.check_indirect_aot_report import flag, integer


def validate(report, platform, manifest):
    schema = manifest.get("PocketProcessReportVersion", 1)
    if (not isinstance(report, dict) or type(schema) is not int or schema not in (1, 2)
            or not integer(report.get("schema_version"), schema)):
        raise ValueError("invalid process report schema")
    for key, expected in (("platform", platform), ("status", "passed"),
                          ("execution", "linked-aot"), ("raw_pe_transfer", "unsupported")):
        if report.get(key) != expected:
            raise ValueError(f"unexpected {key}")
    for key in ("jit_used", "dynamic_executable_mapping", "fallback_used"):
        if not flag(report.get(key), False):
            raise ValueError(f"unexpected {key}")
    for key, manifest_key, pattern in (
        ("source_revision", "PocketSignedAOTSource", r"[a-f0-9]{40}"),
        ("sdk", "PocketSignedAOTSDK", rf"{'iphoneos' if platform == 'iphoneos' else 'iphonesimulator'} \d+\.\d+(?:\.\d+)?"),
        ("fixture_identity", "PocketProcessIdentity", r"[a-f0-9]{64}"),
    ):
        value = report.get(key)
        if not isinstance(value, str) or not re.fullmatch(pattern, value) or value != manifest.get(manifest_key):
            raise ValueError(f"{key} does not match the bundle manifest")
    ios = report.get("ios")
    model = report.get("hardware_model")
    if not isinstance(ios, str) or not re.fullmatch(r"\d+\.\d+(?:\.\d+)?", ios):
        raise ValueError("missing or malformed iOS version")
    if not isinstance(model, str) or not model.strip() or (platform == "iphoneos" and model != "iPhone14,5"):
        raise ValueError("unexpected device model")
    for case, code, argument in (("normal", 42, 7), ("repeat", 42, 7), ("error", -23, -23)):
        values = report.get(case)
        fields = {"exit_code": code, "regular_calls": 1, "delay_calls": 1, "finish_argument": argument}
        if not isinstance(values, dict) or any(not integer(values.get(k), v) for k, v in fields.items()):
            raise ValueError(f"{case} startup or termination result mismatch")
    if schema == 2:
        build = report.get("app_build")
        if not isinstance(build, str) or not build or build != manifest.get("CFBundleVersion"):
            raise ValueError("app_build does not match the bundle manifest")
        for case in ("inert_request", "external_request"):
            values = report.get(case)
            fields = {"exit_code": -25, "regular_calls": 0, "delay_calls": 0, "finish_argument": 0}
            if not isinstance(values, dict) or any(not integer(values.get(k), v) for k, v in fields.items()):
                raise ValueError(f"{case} must be rejected before the linked entry")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platform", choices=("iphoneos", "simulator"), default="iphoneos")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--ipa", type=Path)
    source.add_argument("--manifest", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    try:
        if args.ipa:
            with zipfile.ZipFile(args.ipa) as archive:
                manifest = plistlib.loads(archive.read("Payload/PocketLeague.app/Info.plist"))
        else:
            manifest = plistlib.loads(args.manifest.read_bytes())
        if not isinstance(manifest, dict):
            raise ValueError("invalid bundle manifest")
        validate(json.loads(args.report.read_text(encoding="utf-8-sig")), args.platform, manifest)
    except (ValueError, KeyError, OSError, zipfile.BadZipFile, plistlib.InvalidFileException) as exc:
        parser.exit(1, f"Process report failed: {exc}\n")
    print(f"Linked startup passed on {args.platform}: exit 42, repeat 42, propagated error -23")
    if manifest.get("PocketProcessReportVersion") == 2:
        print("Inert and external requests rejected before entry")


if __name__ == "__main__":
    main()
