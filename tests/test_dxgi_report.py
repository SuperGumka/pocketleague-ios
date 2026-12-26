import tempfile
import unittest
from pathlib import Path

from scripts.check_dxgi_report import check_visual, validate


def example():
    report = {
        "schema_version": 1, "app_build": "1", "source_revision": "a" * 40,
        "sdk": "iphoneos 27.3", "fixture_identity": "b" * 64, "dxmt_revision": "c" * 40,
        "hardware_model": "iPhone14,5", "ios": "27.3", "backend": "DXMT / Metal",
        "metal_device": "Apple A15 GPU", "layer_bound": 1, "swap_chain_created": True,
        "status": "display_callbacks_passed", "completion": "duration_elapsed",
        "hresult": "0x00000000", "stage": "IDXGISwapChain::Present",
        "aot_calls": 49, "bridge_calls": 49, "present_attempts": 49, "present_s_ok": 49,
        "present_errors": 0, "drawables_acquired": 49, "metal_presented_frames": 48,
        "zero_timestamp_callbacks": 1, "presented_intervals_ms": [100.0] * 47,
        "submitted_color_mask": 7, "requested_seconds": 5, "elapsed_seconds": 5.2,
        "thermal_start": 0, "thermal_end": 0, "metal_peak_bytes": 1000, "available_process_bytes": 2000,
        "run_id": "AB123456", "fallback_attempted": False, "jit_used": 0,
        "dynamic_executable_mapping": False,
        "visual_evidence": {"required": True, "kind": "screen_recording_or_two_screenshots",
                            "run_id": "AB123456", "pattern": "red_green_blue"}
    }
    manifest = {"CFBundleVersion": "1", "PocketSignedAOTSource": "a" * 40, "PocketSignedAOTSDK": "iphoneos 27.3",
                "PocketDXGIIdentity": "b" * 64, "PocketDXMTRevision": "c" * 40}
    return report, manifest


class DXGIReportTests(unittest.TestCase):
    def test_passing_report_bound_to_ipa(self):
        validate(*example())

    def test_wrong_backend_and_execution_flags(self):
        report, manifest = example()
        for key, value in (("backend", "WARP"), ("metal_device", "Other"), ("fallback_attempted", True),
                           ("jit_used", True), ("dynamic_executable_mapping", 1)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate({**report, key: value}, manifest)

    def test_missing_evidence_and_inconsistent_counts(self):
        report, manifest = example()
        for key, value in (("metal_presented_frames", 0), ("presented_intervals_ms", []),
                           ("zero_timestamp_callbacks", 2), ("aot_calls", True), ("visual_evidence", {})):
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate({**report, key: value}, manifest)

    def test_rejects_failed_swapchain_incomplete_run_and_bad_identity(self):
        report, manifest = example()
        for key, value in (("swap_chain_created", False), ("completion", "stopped"),
                           ("hresult", "0x087a0001"), ("fixture_identity", "d" * 64)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate({**report, key: value}, manifest)

    def test_rejects_invalid_shapes_and_nonfinite_frames(self):
        report, manifest = example()
        for corrupted in (None, {}, [report], {**report, "elapsed_seconds": float("inf")},
                          {**report, "presented_intervals_ms": [float("nan")] * 47}):
            with self.assertRaises(ValueError):
                validate(corrupted, manifest)

    def test_requires_two_distinct_images_or_one_video(self):
        with tempfile.TemporaryDirectory() as folder:
            first = Path(folder) / "first.png"
            second = Path(folder) / "second.png"
            video = Path(folder) / "recording.mov"
            for path in (first, second):
                path.write_bytes(b"\x89PNG\r\n\x1a\n" + bytes(1024))
            video.write_bytes(b"\0\0\0\x14ftypqt  " + bytes(1024))
            check_visual([first, second])
            check_visual([video])
            for paths in ([], [first], [first, first], [first, video]):
                with self.assertRaises(ValueError):
                    check_visual(paths)
