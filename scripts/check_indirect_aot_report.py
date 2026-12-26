"""Verify linked indirect-call evidence from the intended iOS target."""

import argparse
import json
from pathlib import Path
import plistlib
import re
import zipfile


CASES = (
    ("rip-relative", "rip", 324, 0),
    ("base-displacement", "base", -64, -73),
)


def flag(value, expected):
    # Foundation may encode a boxed C flag as 0/1 rather than false/true.
    return type(value) in (bool, int) and value == expected


def integer(value, expected):
    return type(value) is int and value == expected


def validate(report, platform, manifest=None):
    if not isinstance(report, dict) or not integer(report.get("schema_version"), 1):
        raise ValueError("invalid indirect report schema")
    if (report.get("platform") != platform or report.get("architecture") != "arm64"
            or report.get("execution") != "linked-aot"):
        raise ValueError("wrong platform, architecture or execution mode")
    for key in ("jit_used", "dynamic_executable_mapping", "fallback_used"):
        if not flag(report.get(key), False):
            raise ValueError(f"{key} must be false")
    for key in ("hardware_model", "ios", "app_build", "source_revision", "sdk"):
        value = report.get(key)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"missing {key}")
    if platform == "iphoneos" and report["hardware_model"] != "iPhone14,5":
        raise ValueError("expected the standard iPhone 13")
    if not re.fullmatch(r"[0-9]+\.[0-9]+(?:\.[0-9]+)?", report["ios"]):
        raise ValueError("malformed iOS version")
    if not re.fullmatch(r"[0-9a-f]{40}", report["source_revision"]):
        raise ValueError("malformed source revision")
    sdk_prefix = "iphoneos " if platform == "iphoneos" else "iphonesimulator "
    if not report["sdk"].startswith(sdk_prefix):
        raise ValueError("SDK does not match platform")
    if manifest is not None:
        for field, key in (("app_build", "CFBundleVersion"), ("source_revision", "PocketSignedAOTSource"),
                           ("sdk", "PocketSignedAOTSDK")):
            if report[field] != manifest.get(key):
                raise ValueError(f"{field} differs from the app manifest")

    cases = report.get("cases")
    if not isinstance(cases, list) or len(cases) != len(CASES):
        raise ValueError("incomplete indirect results")
    identities = set()
    for case, (name, form, expected, bridge_status) in zip(cases, CASES):
        if not isinstance(case, dict) or case.get("name") != name or case.get("status") != "passed":
            raise ValueError(f"missing or failed case: {name}")
        identity = case.get("fixture_sha256")
        if (not isinstance(identity, str) or not re.fullmatch(r"[0-9a-f]{64}", identity)
                or identity != case.get("expected_sha256") or identity in identities
                or not flag(case.get("identity_verified"), True)
                or (manifest is not None and identity != manifest.get(f"PocketIndirectIdentity-{form}"))):
            raise ValueError(f"wrong identity for {name}")
        identities.add(identity)
        for field, value in (("expected_result", expected), ("observed_result", expected),
                             ("bridge_status", bridge_status), ("bridge_calls", 1)):
            if not integer(case.get(field), value):
                raise ValueError(f"wrong {field} for {name}")
        rva = case.get("target_rva")
        if type(rva) is not int or not 0 < rva < 0xffffffff:
            raise ValueError(f"malformed target for {name}")
        if not flag(case.get("entry_invoked"), True):
            raise ValueError(f"linked entry was not invoked for {name}")
        pointers = case.get("pointer_values")
        if (not flag(case.get("pointers_verified"), True) or not isinstance(pointers, list)
                or len(pointers) != 2 or not all(integer(x, y) for x, y in zip(pointers, (13, 17)))):
            raise ValueError(f"pointer checks failed for {name}")

    invalid = report.get("invalid_target")
    if (not isinstance(invalid, dict) or invalid.get("status") != "invalid-target"
            or not integer(invalid.get("requested_rva"), 0xffffffff)
            or not flag(invalid.get("entry_invoked"), False) or not integer(invalid.get("bridge_calls"), 0)):
        raise ValueError("invalid target was not rejected before dispatch")
    if report.get("status") != "passed" or report.get("errors") != []:
        raise ValueError("indirect probe reports errors")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platform", choices=("iphoneos", "simulator"), default="iphoneos")
    identity = parser.add_mutually_exclusive_group()
    identity.add_argument("--ipa", type=Path)
    identity.add_argument("--manifest", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    try:
        manifest = None
        if args.ipa:
            with zipfile.ZipFile(args.ipa) as archive:
                manifest = plistlib.loads(archive.read("Payload/PocketLeague.app/Info.plist"))
        elif args.manifest:
            manifest = plistlib.loads(args.manifest.read_bytes())
        if (args.ipa or args.manifest) and not isinstance(manifest, dict):
            raise ValueError("invalid app manifest")
        report = json.loads(args.report.read_text(encoding="utf-8-sig"))
        validate(report, args.platform, manifest)
    except (ValueError, OSError, KeyError, zipfile.BadZipFile, plistlib.InvalidFileException) as exc:
        parser.exit(1, f"Indirect AOT report failed: {exc}\n")
    print(f"Linked indirect AOT verified on {args.platform}: RIP 324, base −64, invalid target rejected")


if __name__ == "__main__":
    main()
