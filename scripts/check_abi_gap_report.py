"""Verify linked ABI gap results and the live ARM64 unwind evidence."""

import argparse
import json
from pathlib import Path
import plistlib
import re
import zipfile

from scripts.check_indirect_aot_report import flag, integer


FORMS = ("fp", "callback", "unwind")


def validate(report, platform, manifest=None):
    if not isinstance(report, dict) or not integer(report.get("schema_version"), 1):
        raise ValueError("invalid ABI gap report schema")
    for key, value in (("platform", platform), ("architecture", "arm64"),
                       ("optimization", "O2"), ("execution", "linked-aot")):
        if report.get(key) != value:
            raise ValueError(f"wrong {key}")
    for key in ("jit_used", "dynamic_executable_mapping", "fallback_used"):
        if not flag(report.get(key), False):
            raise ValueError(f"unexpected {key}")
    for key in ("hardware_model", "ios", "app_build", "source_revision", "sdk"):
        if not isinstance(report.get(key), str) or not report[key].strip():
            raise ValueError(f"missing {key}")
    if platform == "iphoneos" and report["hardware_model"] != "iPhone14,5":
        raise ValueError("expected the standard iPhone 13")
    if not re.fullmatch(r"\d+\.\d+(?:\.\d+)?", report["ios"]):
        raise ValueError("malformed iOS version")
    if not re.fullmatch(r"[a-f0-9]{40}", report["source_revision"]):
        raise ValueError("malformed source revision")
    prefix = "iphoneos " if platform == "iphoneos" else "iphonesimulator "
    if not report["sdk"].startswith(prefix):
        raise ValueError("SDK does not match platform")
    if manifest is not None:
        for field, key in (("app_build", "CFBundleVersion"), ("source_revision", "PocketSignedAOTSource"),
                           ("sdk", "PocketSignedAOTSDK")):
            if report[field] != manifest.get(key):
                raise ValueError(f"{field} differs from IPA manifest")

    identities = report.get("fixtures")
    if not isinstance(identities, dict) or set(identities) != set(FORMS):
        raise ValueError("missing fixture identity")
    for form, digest in identities.items():
        if (not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest)
                or (manifest is not None and digest != manifest.get(f"PocketGapIdentity-{form}"))):
            raise ValueError(f"wrong {form} fixture identity")
    if len(set(identities.values())) != len(FORMS):
        raise ValueError("duplicate fixture identities")

    fp = report.get("fp")
    if (not isinstance(fp, dict) or not integer(fp.get("bridge_calls"), 1)
            or not integer(fp.get("integer_argument"), 7) or not integer(fp.get("pointer_value"), 13)
            or fp.get("fp_argument_bits") != ["3ff0000000000001", "bfe0000000000000"]
            or fp.get("expected") != 5.25 or fp.get("observed") != 5.25):
        raise ValueError("floating-point ABI results mismatch")
    callback = report.get("callback")
    if not isinstance(callback, dict) or not integer(callback.get("guest_invocations"), 2):
        raise ValueError("missing or incorrect guest callback count")
    if not integer(callback.get("bridge_calls"), 2):
        raise ValueError("incorrect callback bridge count")
    for key, pair in (("seeds", (9, 0)), ("pointer_values", (17, 17)),
                      ("expected", (26, -81)), ("observed", (26, -81))):
        values = callback.get(key)
        if not isinstance(values, list) or len(values) != 2 or not all(
            integer(a, b) for a, b in zip(values, pair)
        ):
            raise ValueError(f"callback {key} mismatch")
    unwind = report.get("unwind")
    if not isinstance(unwind, dict) or unwind.get("format") != "UWOP_ALLOC_SMALL":
        raise ValueError("missing supported unwind evidence")
    for key, value in (("allocation_bytes", 40), ("expected_guest_rip", 0x1234), ("guest_rip", 0x1234),
                       ("expected_guest_rsp_offset", 64), ("guest_rsp_offset", 64), ("bridge_calls", 1)):
        if not integer(unwind.get(key), value):
            raise ValueError(f"guest unwind {key} mismatch")
    step = unwind.get("native_step_bytes")
    if (not flag(unwind.get("native_entry_seen"), True) or not flag(unwind.get("native_caller_seen"), True)
            or type(step) is not int or step <= 0 or step % 16):
        raise ValueError("live ARM64 unwind did not cross the generated frame "
                         f"(entry={unwind.get('native_entry_seen')!r}, "
                         f"caller={unwind.get('native_caller_seen')!r}, step_bytes={step!r})")
    if report.get("status") != "passed" or report.get("errors") != [] or report.get("unavailable") != []:
        raise ValueError("ABI gap report contains errors or unavailable results")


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
            raise ValueError("invalid IPA manifest")
        report = json.loads(args.report.read_text(encoding="utf-8-sig"))
        validate(report, args.platform, manifest)
    except (ValueError, KeyError, OSError, zipfile.BadZipFile, plistlib.InvalidFileException) as exc:
        parser.exit(1, f"ABI gap report failed: {exc}\n")
    print(f"Linked ABI gaps verified on {args.platform}: FP 5.25, callbacks 26/-81,"
          f" live ARM64 unwind ({report['unwind']['native_step_bytes']} bytes)")


if __name__ == "__main__":
    main()
