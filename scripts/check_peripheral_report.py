"""Verify physical iPhone guest adapter telemetry against the linked IPA."""

import argparse
import json
import math
from pathlib import Path
import plistlib
import re
import zipfile


def integer(value, low=0, high=0xffffffff):
    return type(value) is int and low <= value <= high


def timeline(entries):
    if not isinstance(entries, list) or not entries or len(entries) > 256:
        raise ValueError("missing or oversized event timeline")
    previous = -1
    for event in entries:
        time = event.get("seconds") if isinstance(event, dict) else None
        if type(time) not in (int, float) or not 0 <= time <= 1e9 or not math.isfinite(time) or time < previous:
            raise ValueError("invalid event time or ordering")
        previous = time
    return entries


def validate_identity(report, manifest):
    if not isinstance(report, dict) or not integer(report.get("schema_version"), 1, 1):
        raise ValueError("unsupported schema")
    if (report.get("diagnostic") != "guest-adapters" or report.get("environment") != "iphone" or
            report.get("hardware_model") != "iPhone14,5" or
            not re.fullmatch(r"\d+\.\d+(?:\.\d+)?", str(report.get("ios")))):
        raise ValueError("requires a physical iPhone 13 guest report")
    for field, key in (
        ("app_build", "CFBundleVersion"), ("sdk", "PocketSignedAOTSDK"),
        ("source_revision", "PocketSignedAOTSource"), ("fixture_identity", "PocketPeripheralIdentity"),
    ):
        value = report.get(field)
        if not isinstance(value, str) or not value or value != manifest.get(key):
            raise ValueError(f"{field} does not match IPA")
    if report.get("identity_matches") is not True:
        raise ValueError("linked fixture mismatch")
    for flag in ("jit_used", "dynamic_executable_mapping", "fallback_attempted"):
        if report.get(flag) is not False:
            raise ValueError(f"invalid {flag}")
    if not integer(report.get("bridge_calls"), 1):
        raise ValueError("missing bridge calls")


def validate_input(report):
    if not integer(report.get("controller_result"), 0, 0):
        raise ValueError("no controller on guest slot zero")
    required = 0xf00f
    for field, mask in (("pressed", required), ("released", required), ("axes", 15)):
        if not integer(report.get(field), mask, mask):
            raise ValueError(f"incomplete guest {field} coverage")
    slots, closed = set(), set()
    reconnected = None
    for event in timeline(report.get("connections")):
        state, number, result = (event.get(k) for k in ("state", "controller", "result"))
        if not integer(number, 1):
            raise ValueError("invalid controller identifier")
        if state in ("already_connected", "connected", "selected"):
            if not integer(result, 0, 0) or slots:
                raise ValueError("invalid connect result or overlapping guest slots")
            slots.add(number)
            if state == "connected" and closed and number not in closed:
                reconnected = (number, event["seconds"])
        elif state == "disconnected":
            if not integer(result, 1167, 1167) or number not in slots:
                raise ValueError("invalid disconnect result")
            slots.remove(number)
            closed.add(number)
        elif state != "unsupported_profile" or not integer(result, 1167, 1167):
            raise ValueError("unknown controller lifecycle result")
    if not reconnected or reconnected[0] not in slots:
        raise ValueError("missing successful reconnect")
    samples = timeline(report.get("input_samples"))
    if not integer(report.get("input_count"), len(samples)) or report["input_count"] > report["bridge_calls"]:
        raise ValueError("inconsistent input count")
    previous, seen = None, False
    for sample in samples:
        axes, buttons, packet = (sample.get(k) for k in ("axes", "buttons", "packet"))
        if (not isinstance(axes, list) or len(axes) != 4 or
                any(not integer(axis, -32768, 32767) for axis in axes) or not integer(packet) or
                not integer(buttons, 0, required) or buttons & ~required or
                not integer(sample.get("controller"), 1)):
            raise ValueError("malformed guest input sample")
        if previous is not None and not 0 < (packet - previous) % (1 << 32) < (1 << 31):
            raise ValueError("guest packet did not advance")
        previous = packet
        if sample["controller"] == reconnected[0] and sample["seconds"] >= reconnected[1] and (buttons or any(axes)):
            seen = True
    if not seen:
        raise ValueError("missing active guest input after reconnect")


def validate_audio(report):
    audio = report.get("audio")
    if not isinstance(audio, dict):
        raise ValueError("missing audio result")
    for field, expected in (
        ("rate", 48000), ("channels", 1), ("bits", 16), ("frames_per_buffer", 12000),
        ("init_result", 0), ("start_result", 0), ("stop_result", 0), ("close_result", 0), ("underruns", 0),
    ):
        if not integer(audio.get(field), expected, expected):
            raise ValueError(f"invalid audio {field}")
    submits = audio.get("submit_results")
    if not isinstance(submits, list) or len(submits) != 2 or not all(integer(code, 0, 0) for code in submits):
        raise ValueError("invalid PCM submission results")
    events = timeline(audio.get("events"))
    if [event.get("stage") for event in events] != ["initializing", "initialized", "started", "completed"]:
        raise ValueError("audio did not complete successfully")
    if any("error_code" in event or "error_domain" in event for event in events):
        raise ValueError("audio reported an error")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ipa", type=Path, required=True)
    parser.add_argument("--only", choices=("input", "audio"))
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    try:
        with zipfile.ZipFile(args.ipa) as archive:
            manifest = plistlib.loads(archive.read("Payload/PocketLeague.app/Info.plist"))
        report = json.loads(args.report.read_text(encoding="utf-8-sig"))
        validate_identity(report, manifest)
    except (OSError, ValueError, KeyError, zipfile.BadZipFile, plistlib.InvalidFileException) as exc:
        parser.exit(1, f"Report rejected: {exc}\n")
    failed = False
    for name, validate in (("input", validate_input), ("audio", validate_audio)):
        if args.only and name != args.only:
            continue
        try:
            validate(report)
            print(f"Guest {name} telemetry verified")
        except ValueError as exc:
            failed = True
            print(f"Guest {name} telemetry failed: {exc}")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
