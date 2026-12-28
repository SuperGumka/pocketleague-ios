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


def validate(report, manifest, reference):
    if count(report, "schema_version") != 1 or report.get("sha256") != reference["sha256"]:
        raise ValueError("report schema or fixture identity mismatch")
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
    if (count(report, "width"), count(report, "height")) != (640, 360) or count(report, "created_shaders") != 2:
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
    if not 0 < count(report, "displayed_frames") <= frames or report.get("first_failing_gate") is not None:
        raise ValueError("missing real Metal display callback evidence")
    for name in ("elapsed_ms", "first_display_callback_ms", "first_accepted_present_ms", "shader_creation_ms"):
        value = report.get(name)
        if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
            raise ValueError(f"invalid timing for {name}")
    if report.get("mode") == "reference":
        if frames != windows["frames"] or frames != 12 or draws != windows["draws"] or guest.get("camera_moved") is not True:
            raise ValueError("reference frame, draw or camera state mismatch")
        for key, tolerance in (("background_bgra", 4), ("scene_pixel_bgra", 16)):
            if not compare_pixel(guest.get(key), windows.get(key), tolerance):
                raise ValueError(f"{key} differs from Windows WARP by more than {tolerance} per color channel")
    elif report.get("mode") != "smoke" or frames < 12 or report["elapsed_ms"] < 10_000:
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
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    try:
        manifest, reference = read_ipa(args.ipa)
        report = json.loads(args.report.read_text(encoding="utf-8-sig"))
        validate(report, manifest, reference)
        if args.visual:
            check_visual(args.visual)
    except (ValueError, KeyError, TypeError, AttributeError, OSError, zipfile.BadZipFile, plistlib.InvalidFileException) as exc:
        parser.exit(1, f"Graphical PE report failed: {exc}\n")
    print(f"Run {report['run_id']} telemetry passed with {report['draws']} draws and {report['displayed_frames']} Metal display callbacks.")
    if args.visual:
        print("Verify the run ID and the textured two-cube scene in the supplied image or recording.")
    else:
        print("Physical visual evidence is still required.")


if __name__ == "__main__":
    main()
