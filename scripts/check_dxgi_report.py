"""Verify linked DXGI telemetry against the IPA and require external visual evidence."""

import argparse
import json
import math
from pathlib import Path
import plistlib
import re
import zipfile

from scripts.check_indirect_aot_report import flag, integer


def count(report, key):
    value = report.get(key)
    if type(value) is not int or value < 0:
        raise ValueError(f"invalid {key}")
    return value


def validate(report, manifest):
    if not isinstance(report, dict) or not integer(report.get("schema_version"), 1):
        raise ValueError("invalid DXGI report schema")
    for key, field, pattern in (
        ("app_build", "CFBundleVersion", r"\d+(?:\.\d+)*"),
        ("source_revision", "PocketSignedAOTSource", r"[a-f0-9]{40}"),
        ("sdk", "PocketSignedAOTSDK", r"iphoneos \d+\.\d+(?:\.\d+)?"),
        ("fixture_identity", "PocketDXGIIdentity", r"[a-f0-9]{64}"),
        ("dxmt_revision", "PocketDXMTRevision", r"[a-f0-9]{40}"),
    ):
        value = report.get(key)
        if not isinstance(value, str) or not re.fullmatch(pattern, value) or value != manifest.get(field):
            raise ValueError(f"{key} does not match the IPA")
    hardware, ios, metal = (report.get(k) for k in ("hardware_model", "ios", "metal_device"))
    if hardware != "iPhone14,5" or not isinstance(ios, str) or not re.fullmatch(r"\d+\.\d+(?:\.\d+)?", ios):
        raise ValueError("missing iPhone 13 identity or iOS version")
    if report.get("backend") != "DXMT / Metal" or metal != "Apple A15 GPU":
        raise ValueError("wrong DXMT / Metal backend or GPU")
    for key in ("fallback_attempted", "jit_used", "dynamic_executable_mapping"):
        if not flag(report.get(key), False):
            raise ValueError(f"unexpected {key}")
    for key in ("layer_bound", "swap_chain_created"):
        if not flag(report.get(key), True):
            raise ValueError(f"missing {key}")
    if (report.get("status") != "display_callbacks_passed" or report.get("completion") != "duration_elapsed"
            or report.get("hresult") != "0x00000000" or report.get("stage") != "IDXGISwapChain::Present"):
        raise ValueError("presentation did not complete successfully")
    attempts = count(report, "present_attempts")
    if (count(report, "present_s_ok") != attempts or count(report, "present_errors") != 0
            or count(report, "aot_calls") != attempts or count(report, "bridge_calls") != attempts
            or count(report, "submitted_color_mask") != 7):
        raise ValueError("inconsistent AOT, DXGI, or pattern counts")
    displayed = count(report, "metal_presented_frames")
    acquired = count(report, "drawables_acquired")
    zero = count(report, "zero_timestamp_callbacks")
    if not 15 <= displayed <= acquired <= attempts or displayed + zero > acquired:
        raise ValueError("missing or inconsistent Metal display evidence")
    duration = count(report, "requested_seconds")
    elapsed = report.get("elapsed_seconds")
    if duration not in (5, 10, 20) or type(elapsed) not in (int, float) or not duration <= elapsed <= duration + 10:
        raise ValueError("invalid completed duration")
    intervals = report.get("presented_intervals_ms")
    if (not isinstance(intervals, list) or len(intervals) != displayed - 1
            or any(type(ms) not in (int, float) or not 0 < ms <= elapsed * 1000 for ms in intervals)
            or math.fsum(intervals) > (elapsed + 1) * 1000):
        raise ValueError("invalid displayed frame intervals")
    for key in ("thermal_start", "thermal_end"):
        if count(report, key) > 3:
            raise ValueError(f"invalid {key}")
    for key in ("metal_peak_bytes", "available_process_bytes"):
        count(report, key)
    run_id = report.get("run_id")
    evidence = report.get("visual_evidence")
    if (not isinstance(run_id, str) or not re.fullmatch(r"[A-F0-9]{8}", run_id)
            or not isinstance(evidence, dict) or not flag(evidence.get("required"), True)
            or evidence.get("kind") != "screen_recording_or_two_screenshots"
            or evidence.get("run_id") != run_id or evidence.get("pattern") != "red_green_blue"):
        raise ValueError("missing or inconsistent visual evidence metadata")


def check_visual(paths):
    resolved = {path.resolve() for path in paths}
    if not paths or len(resolved) != len(paths):
        raise ValueError("supply one screen recording or two distinct screenshots")
    kinds = []
    for path in paths:
        with path.open("rb") as stream:
            header = stream.read(16)
        if len(header) >= 12 and header[4:8] == b"ftyp" and path.suffix.lower() in {".mov", ".mp4"}:
            kinds.append("video")
        elif header.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")):
            kinds.append("image")
        else:
            raise ValueError("provide a MOV/MP4 recording or PNG/JPEG screenshots")
        if path.stat().st_size < 1024:
            raise ValueError("visual evidence file is too small")
    if kinds != ["video"] and kinds != ["image", "image"]:
        raise ValueError("supply one screen recording or two distinct screenshots")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ipa", required=True, type=Path)
    evidence = parser.add_mutually_exclusive_group(required=True)
    evidence.add_argument("--visual", type=Path, nargs="+")
    evidence.add_argument("--report-only", action="store_true")
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    try:
        with zipfile.ZipFile(args.ipa) as archive:
            manifest = plistlib.loads(archive.read("Payload/PocketLeague.app/Info.plist"))
        if not isinstance(manifest, dict):
            raise ValueError("invalid IPA manifest")
        report = json.loads(args.report.read_text(encoding="utf-8-sig"))
        validate(report, manifest)
        if args.visual:
            check_visual(args.visual)
    except (ValueError, KeyError, OSError, zipfile.BadZipFile, plistlib.InvalidFileException) as exc:
        parser.exit(1, f"DXGI report failed: {exc}\n")
    print(f"DXGI telemetry verified for {report['run_id']}: {report['metal_presented_frames']} Metal display callbacks")
    if args.visual:
        print("Review the visual files for matching run ID, advancing counter and changing colors.")
    else:
        print("Visual confirmation still required.")


if __name__ == "__main__":
    main()
