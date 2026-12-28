"""Check the graphical PE report against the exact IPA and its Windows reference."""

import argparse
import hashlib
import json
import math
from pathlib import Path
import plistlib
import re
import zipfile

from scripts.check_dxgi_report import count


APP = "Payload/PocketLeague.app/"
FILES = {"fixture.exe", "scene.mesh", "scene.indices", "scene.rgba", "scene.pcm",
         "scene.cfg", "scene.vs.dxbc", "scene.ps.dxbc"}


def read_ipa(path):
    with zipfile.ZipFile(path) as archive:
        manifest = plistlib.loads(archive.read(APP + "Info.plist"))
        reference = json.loads(archive.read(APP + "reference.json"))
        actual = {name: hashlib.sha256(archive.read(APP + name)).hexdigest() for name in FILES}
        if "stream_sha256" in reference:
            with archive.open(APP + "scene.stream") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != reference["stream_sha256"]:
                    raise ValueError("IPA streaming fixture does not match the Windows artifact")
    if manifest.get("CFBundleIdentifier") != "org.pocketleague.graphicalscene":
        raise ValueError("IPA is not the graphical scene diagnostic")
    if reference.get("sha256") != actual:
        raise ValueError("IPA fixture files do not match the Windows artifact")
    return manifest, reference


def pixel(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{8}", value):
        raise ValueError("invalid packed BGRA readback")
    return bytes.fromhex(value)


def compare_pixel(observed, expected, tolerance):
    observed, expected = pixel(observed), pixel(expected)
    return observed[0] == expected[0] and all(abs(left - right) <= tolerance
                                              for left, right in zip(observed[1:], expected[1:]))


def require_cleanup(report):
    cleanup = report["cleanup"]
    if cleanup.get("workers_quiescent") is not True or cleanup.get("arena_released") is not True:
        raise ValueError("guest workers or arena were not reclaimed")
    reserved = count(cleanup, "guest_reserved_bytes")
    if (reserved <= 0 or count(cleanup, "guest_guard_bytes") != reserved or
            not 0 < count(cleanup, "guest_committed_at_shutdown_bytes") <= reserved):
        raise ValueError("invalid guest memory accounting")
    if count(cleanup, "closed_win32_files") or count(cleanup, "closed_crt_streams"):
        raise ValueError("guest exited with an open file")


def validate_integration(report):
    mode = report["mode"]
    require_cleanup(report)
    if mode == "interactive":
        observed = report["input"]
        audio = report["audio"]
        guest = report["guest_result"]
        if (count(guest, "camera_updates") == 0 or count(guest, "controller_connections") == 0 or
                count(observed, "changed_packets") == 0 or count(guest, "guest_audio_requests") == 0 or
                not 0 < count(audio, "completed") <= count(audio, "started") <= count(audio, "submitted") or
                count(audio, "errors")):
            raise ValueError("missing guest camera input or completed guest-triggered playback")
    elif mode == "benchmark":
        seconds = count(report, "requested_seconds")
        if (seconds not in (10, 60, 300, 1200) or count(report, "target_fps") not in (0, 30, 60) or
                report["elapsed_ms"] < seconds * 1000 or report.get("stop_reason") != "completed"):
            raise ValueError("benchmark stopped before its configured duration")
        intervals = report["display_intervals"]
        if not 0 < count(intervals, "samples") < count(report, "displayed_frames"):
            raise ValueError("missing display interval measurements")
        for key in ("median_ms", "p95_ms", "p99_ms", "one_percent_low_fps"):
            value = intervals.get(key)
            if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
                raise ValueError(f"invalid display interval statistic {key}")
        if "stream_sha256" in report:
            streaming = report["streaming"]
            reads = count(streaming, "reads")
            if (reads < 4 or count(streaming, "bytes") != reads * 65536 or
                    not 0 < count(streaming, "random_reads") < reads or streaming.get("large_offset_checked") is not True):
                raise ValueError("missing completed bounded streaming workload")
    elif mode == "stress":
        runs = count(report, "requested_runs")
        iterations = report["iterations"]
        if runs not in (10, 100) or count(report, "successful_runs") != runs or len(iterations) != runs:
            raise ValueError("insufficient successful in-app restarts")
        for index, iteration in enumerate(iterations, 1):
            require_cleanup(iteration)
            if (count(iteration, "iteration") != index or iteration.get("passed") is not True or
                    count(iteration, "draws") != 24 or count(iteration, "accepted_presents") != 12 or
                    count(iteration, "exit_status") or count(iteration, "forced_interface_releases")):
                raise ValueError(f"invalid reference restart {index}")
    else:
        previous = report["previous_lifecycle_run"]
        require_cleanup(previous)
        events = {item["event"] for item in previous["events"]}
        if previous.get("stop_reason") != "inactive" or not {"background", "foreground", "active", "guest_finished"} <= events:
            raise ValueError("missing background, foreground or prior guest shutdown evidence")


def validate(report, manifest, reference):
    if count(report, "schema_version") != 1 or report.get("sha256") != reference["sha256"]:
        raise ValueError("report schema or fixture identity mismatch")
    if report.get("stream_sha256") != reference.get("stream_sha256"):
        raise ValueError("streaming fixture identity mismatch")
    for key, plist_key in (("source_revision", "PocketSourceRevision"),
                           ("x86recomp_revision", "PocketX86recompRevision"),
                           ("dxmt_revision", "PocketDXMTRevision")):
        revision = report.get(key)
        if not isinstance(revision, str) or not re.fullmatch(r"[0-9a-f]{40}", revision) or revision != manifest.get(plist_key):
            raise ValueError(f"wrong {key}")
    if (report.get("device_model") != "iPhone14,5" or report.get("metal_device") != "Apple A15 GPU" or
            report.get("backend") != "DXMT / Metal" or not report.get("ios_version")):
        raise ValueError("expected an iPhone 13 with the DXMT Metal backend")
    for name in ("guest_entry_executed", "window_bound", "device_created", "swap_chain_created"):
        if report.get(name) is not True:
            raise ValueError(f"missing {name}")
    for name in ("jit_used", "interpreter_used", "fallback_used"):
        if report.get(name) is not False:
            raise ValueError(f"unexpected {name}")
    if (report.get("status") != "guest_completed" or count(report, "exit_status") != 0 or
            report.get("runtime_errors") != [] or report.get("last_hresult") != "00000000" or
            count(report, "forced_interface_releases") or count(report, "released_interfaces") == 0):
        raise ValueError("guest rendering or cleanup failed")
    mode = report.get("mode")
    width, height = count(report, "width"), count(report, "height")
    allowed_widths = (640, 960, 1280, 1920) if mode == "benchmark" else (640,)
    if width not in allowed_widths or height != width * 9 // 16 or count(report, "created_shaders") != 2:
        raise ValueError("unexpected scene dimensions or shader count")
    if count(report, "created_resources") < 10:
        raise ValueError("scene resources were not created")
    for name, pattern in (("run_id", r"[0-9A-F]{8}"), ("guest_hwnd", r"[0-9a-f]{1,16}")):
        value = report.get(name)
        if not isinstance(value, str) or not re.fullmatch(pattern, value) or int(value, 16) == 0:
            raise ValueError(f"missing or invalid {name}")
    guest = report["guest_result"]
    windows = reference["windows_reference"]
    frames, draws = count(guest, "frames"), count(report, "draws")
    if (draws != 2 * frames or draws != count(guest, "draws") or
            count(report, "accepted_presents") != frames or count(guest, "present_ok") != frames or
            count(guest, "present_occluded") or count(guest, "worker_exit") != 0 or
            guest.get("asset_checksum") != windows.get("asset_checksum")):
        raise ValueError("guest and bridge counts or asset results differ")
    display_limit = frames * count(report, "requested_runs") if mode == "stress" else frames
    if not 0 < count(report, "displayed_frames") <= display_limit or report.get("first_failing_gate") is not None:
        raise ValueError("missing real Metal display callback evidence")
    for name in ("elapsed_ms", "first_display_callback_ms", "first_accepted_present_ms", "shader_creation_ms"):
        value = report.get(name)
        if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
            raise ValueError(f"invalid timing for {name}")
    if mode == "reference":
        if frames != windows["frames"] or frames != 12 or draws != windows["draws"] or guest.get("camera_moved") is not True:
            raise ValueError("reference frame, draw or camera state mismatch")
        for key, tolerance in (("background_bgra", 4), ("scene_pixel_bgra", 16)):
            if not compare_pixel(guest.get(key), windows.get(key), tolerance):
                raise ValueError(f"{key} differs from Windows WARP by more than {tolerance} per color channel")
    elif mode in {"interactive", "benchmark", "stress", "lifecycle"}:
        validate_integration(report)
    elif mode != "smoke" or frames < 12 or report["elapsed_ms"] < 10_000:
        raise ValueError("continuous scene did not sustain the 10-second run")


def check_visual(path):
    with path.open("rb") as stream:
        header = stream.read(16)
    image = header.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff"))
    video = header[4:8] == b"ftyp" and path.suffix.lower() in {".mov", ".mp4"}
    if not (image or video) or path.stat().st_size < 1024:
        raise ValueError("supply a PNG/JPEG screenshot or MOV/MP4 recording")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ipa", required=True, type=Path)
    evidence = parser.add_mutually_exclusive_group(required=True)
    evidence.add_argument("--visual", type=Path)
    evidence.add_argument("--report-only", action="store_true")
    parser.add_argument("--audio-evidence", type=Path, help="recording of guest-triggered sound for interactive visual review")
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    try:
        manifest, reference = read_ipa(args.ipa)
        report = json.loads(args.report.read_text(encoding="utf-8-sig"))
        validate(report, manifest, reference)
        if args.visual:
            check_visual(args.visual)
            if report["mode"] == "interactive":
                if not args.audio_evidence:
                    raise ValueError("supply the recording containing guest-triggered audio with --audio-evidence")
                check_visual(args.audio_evidence)
    except (ValueError, KeyError, TypeError, AttributeError, OSError, zipfile.BadZipFile, plistlib.InvalidFileException) as exc:
        parser.exit(1, f"Graphical PE report failed: {exc}\n")
    print(f"Run {report['run_id']} telemetry passed with {report['draws']} draws and {report['displayed_frames']} Metal display callbacks.")
    if args.visual:
        print("Verify the run ID and the textured two-cube scene in the supplied image or recording.")
        if report["mode"] == "interactive":
            print("Review the recording for audible playback triggered by the guest and controller-driven movement.")
    else:
        print("Physical visual evidence is still required.")


if __name__ == "__main__":
    main()
