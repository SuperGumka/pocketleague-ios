import tempfile
import unittest
from pathlib import Path

from scripts.check_dxmt_report import check, check_load, check_triangle, read_report


def triangle_report():
    return {
        "schema_version": 1,
        "app_build": "1",
        "dxmt_revision": "894091fc2525a7f3efb711a8f49a7ba0529c0d03",
        "status": "passed",
        "stage": "passed",
        "hresult": "0x00000000",
        "backend": "DXMT / Metal",
        "feature_level": 0xB000,
        "pixel_tolerance": 0,
        "expected_corner": "0000ffff",
        "expected_center": "00ff00ff",
        "observed_corner": "0000ffff",
        "observed_center": "00ff00ff",
        "source_revision": "b0aae30a16c65801e7b6f7a8da4fabe1b56c279b",
        "metal_device": "Apple A15 GPU",
        "ios_version": "27.3",
        "dxmt_metal_interface_verified": 1,
        "fallback_attempted": 0,
        "shaders_created_from_dxbc": 1,
        "pipeline_and_draw_verified_by_pixels": 1,
        "readback_mapped": 1,
    }


def load_report():
    sample = {
        "timestamp_utc": "2026-12-26T12:00:05Z",
        "elapsed_ms": 5000,
        "cpu_submission_p50_ms": 0.1,
        "cpu_submission_p95_ms": 0.2,
        "completion_wait_p50_ms": 0.5,
        "completion_wait_p95_ms": 1.0,
        "frame_interval_p50_ms": 16.7,
        "frame_interval_p95_ms": 17.0,
        "frame_interval_p99_ms": 17.2,
        "cumulative_completed_frames": 300,
        "cumulative_missed_deadlines": 0,
        "metal_allocation_bytes": 2000000,
        "process_footprint_bytes": 6000000,
        "process_footprint_available": 1,
        "thermal_state": 0,
        "display_callback_count": 300,
        "display_missed_callback_estimate": 0,
        "memory_pressure_events": 0,
        "backend": "DXMT / Metal",
        "dxmt_metal_interface_verified": 1,
        "fallback_attempted": 0,
    }
    return {
        "schema_version": 2,
        "app_build": "1",
        "backend": "DXMT / Metal",
        "source_revision": "b0aae30a16c65801e7b6f7a8da4fabe1b56c279b",
        "dxmt_revision": "894091fc2525a7f3efb711a8f49a7ba0529c0d03",
        "ios_version": "27.3",
        "device_model": "iPhone",
        "metal_device": "Apple A15 GPU",
        "dxmt_metal_interface_verified": 1,
        "fallback_attempted": 0,
        "shaders_created_from_dxbc": 1,
        "triangle_correctness": triangle_report(),
        "workload": {
            "name": "offscreen_dxmt_triangle",
            "target_width": 512,
            "target_height": 512,
            "draws_per_frame": 8,
            "target_frame_rate": 60,
            "sampling_interval_seconds": 5,
            "requested_duration_seconds": 60,
        },
        "run": {
            "status": "completed",
            "feature_level": 0xB000,
            "completed_normally": True,
            "started_at_utc": "2026-12-26T12:00:00Z",
            "workload_started_at_utc": "2026-12-26T12:00:00Z",
            "ended_at_utc": "2026-12-26T12:01:00Z",
            "actual_duration_seconds": 60.0,
            "completed_frames": 3600,
            "missed_deadlines": 0,
            "display_callback_count": 3600,
            "display_missed_callback_estimate": 0,
            "memory_pressure_events": 0,
            "peak_sampled_metal_allocation_bytes": 2000000,
            "peak_sampled_process_footprint_bytes": 6000000,
            "lifecycle_interruptions": [],
            "thermal_changes": [],
            "memory_pressure_warnings": [],
            "errors": [],
        },
        "measurement_methods": {
            "cpu_submission_ms": {"available": True, "definition": "steady clock"},
            "completion_wait_ms": {"available": True, "definition": "device idle wait"},
            "frame_interval_ms": {"available": True, "definition": "frame start to start"},
            "metal_allocation_bytes": {"available": True, "definition": "DXMT allocated size"},
            "process_footprint_bytes": {"available": True, "definition": "TASK_VM_INFO"},
            "thermal_state": {"available": True, "definition": "NSProcessInfo"},
            "memory_pressure_events": {"available": True, "definition": "UIKit memory warnings"},
            "display_callback_count": {"available": True, "definition": "CADisplayLink"},
            "gpu_frame_time_ms": {"available": False, "reason": "not exposed", "external_collection_method": "Instruments Metal System Trace"},
            "presented_frames": {"available": False, "reason": "offscreen", "external_collection_method": "not available without swap chain"},
            "dropped_frames": {"available": False, "reason": "offscreen", "external_collection_method": "not available without swap chain"},
        },
        "samples": [
            {**sample, "elapsed_ms": second * 5000,
             "cumulative_completed_frames": second * 300,
             "display_callback_count": second * 300}
            for second in range(13)
        ],
    }


class DXMTReportTests(unittest.TestCase):
    def test_existing_triangle_report_accepts_numeric_flags(self):
        check_triangle(triangle_report())

    def test_load_report_accepts_numeric_flags(self):
        check(load_report())

    def test_pacing_metrics_require_samples_and_ordered_percentiles(self):
        report = load_report()
        sample = report["samples"][0]
        sample.update(pacing_wake_samples=180, pacing_wake_late_p50_ms=2, pacing_wake_late_p95_ms=4,
                      pacing_resume_samples=0, pacing_resume_p50_ms=None, pacing_resume_p95_ms=None)
        check_load(report)
        sample["pacing_wake_late_p95_ms"] = 1
        with self.assertRaises(ValueError):
            check_load(report)

    def test_wrong_backend_rejected(self):
        report = load_report()
        report["backend"] = "Metal"
        with self.assertRaisesRegex(ValueError, "backend"):
            check_load(report)

    def test_fallback_rejected(self):
        report = load_report()
        report["fallback_attempted"] = 1
        with self.assertRaisesRegex(ValueError, "fallback_attempted"):
            check_load(report)

    def test_missing_samples_rejected(self):
        report = load_report()
        report["samples"] = []
        with self.assertRaisesRegex(ValueError, "samples"):
            check_load(report)

    def test_incomplete_run_rejected_by_default_but_can_be_inspected(self):
        report = load_report()
        report["run"]["status"] = "stopped"
        report["run"]["completed_normally"] = 0
        report["run"]["actual_duration_seconds"] = 9.0
        report["run"]["completed_frames"] = 700
        report["samples"] = [
            {**report["samples"][0], "elapsed_ms": elapsed, "cumulative_completed_frames": 700}
            for elapsed in (0, 9000)
        ]
        with self.assertRaisesRegex(ValueError, "incomplete"):
            check_load(report)
        check_load(report, require_complete=False)

    def test_bad_json_shape_and_non_finite_samples_rejected(self):
        with self.assertRaisesRegex(ValueError, "object"):
            check([1])
        report = load_report()
        report["samples"][0]["frame_interval_p99_ms"] = float("nan")
        with self.assertRaisesRegex(ValueError, "finite"):
            check_load(report)

    def test_malformed_json_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.json"
            path.write_text("{not valid json", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Expecting"):
                read_report(path)


if __name__ == "__main__":
    unittest.main()
