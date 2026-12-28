"""Validate PocketLeague DXMT correctness and sustained-load reports."""

import argparse
from datetime import datetime
import json
import math
from pathlib import Path
import re


def _flag(report, key, expected):
    value = report.get(key)
    if type(value) is int and value in (0, 1):
        value = bool(value)
    if type(value) is not bool or value is not expected:
        raise ValueError(f"{key} must be {expected!r} (observed {report.get(key)!r})")


def _boolean(report, key):
    value = report.get(key)
    if type(value) is int and value in (0, 1):
        value = bool(value)
    if type(value) is not bool:
        raise ValueError(f"{key} must be a boolean or numeric 0/1")
    return value


def check_triangle(report):
    if not isinstance(report, dict):
        raise ValueError("triangle_correctness must be a JSON object")
    expected = {
        "schema_version": 1,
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
    }
    for key, value in expected.items():
        if type(report.get(key)) is not type(value) or report.get(key) != value:
            raise ValueError(f"{key} must be {value!r} (observed {report.get(key)!r})")
    for key, value in (("dxmt_metal_interface_verified", True), ("fallback_attempted", False),
                       ("shaders_created_from_dxbc", True),
                       ("pipeline_and_draw_verified_by_pixels", True), ("readback_mapped", True)):
        _flag(report, key, value)
    _identity(report)


def _identity(report):
    if not re.fullmatch(r"[a-f0-9]{40}", report.get("source_revision", "")):
        raise ValueError("missing app source revision")
    if not report.get("metal_device") or not report.get("ios_version"):
        raise ValueError("missing Metal device or iOS version")
    if not report.get("app_build"):
        raise ValueError("missing app build identifier")
    if not re.fullmatch(r"[a-f0-9]{40}", report.get("dxmt_revision", "")):
        raise ValueError("missing DXMT revision")
    if report.get("backend") != "DXMT / Metal":
        raise ValueError("backend must be DXMT / Metal")
    _flag(report, "dxmt_metal_interface_verified", True)
    _flag(report, "fallback_attempted", False)


def _finite_nonnegative(value, field):
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
        raise ValueError(f"{field} must be a finite nonnegative number")


def _timestamp(value, field):
    if not isinstance(value, str):
        raise ValueError(f"{field} is missing")
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field} is not an ISO 8601 timestamp") from exc


def check_load(report, require_complete=True):
    if report.get("schema_version") != 2 or type(report.get("schema_version")) is not int:
        raise ValueError("load report schema_version must be 2")
    _identity(report)
    _flag(report, "shaders_created_from_dxbc", True)
    check_triangle(report.get("triangle_correctness"))
    workload = report.get("workload")
    run = report.get("run")
    methods = report.get("measurement_methods")
    samples = report.get("samples")
    if not isinstance(workload, dict) or not isinstance(run, dict) or not isinstance(methods, dict):
        raise ValueError("missing workload, run, or measurement_methods object")
    requested = workload.get("requested_duration_seconds")
    if type(requested) is not int or requested not in (60, 300, 1200):
        raise ValueError("requested_duration_seconds must be 60, 300, or 1200")
    if workload.get("sampling_interval_seconds") != 5:
        raise ValueError("sampling_interval_seconds must be 5")
    for key in ("target_frame_rate", "draws_per_frame", "target_width", "target_height"):
        if type(workload.get(key)) is not int or workload[key] <= 0:
            raise ValueError(f"workload.{key} must be a positive integer")
    if run.get("status") not in ("completed", "stopped", "interrupted", "failed"):
        raise ValueError("run.status is invalid")
    if type(run.get("feature_level")) is not int or run["feature_level"] != 0xB000:
        raise ValueError("run.feature_level must be Direct3D 11.0")
    _flag(run, "completed_normally", run.get("status") == "completed")
    for key in ("actual_duration_seconds",):
        _finite_nonnegative(run.get(key), f"run.{key}")
    for key in ("started_at_utc", "workload_started_at_utc", "ended_at_utc"):
        _timestamp(run.get(key), f"run.{key}")
    for key in ("completed_frames", "missed_deadlines", "display_callback_count",
                "display_missed_callback_estimate", "memory_pressure_events"):
        if type(run.get(key)) is not int or run[key] < 0:
            raise ValueError(f"run.{key} must be a nonnegative integer")
    if run["completed_frames"] <= 0:
        raise ValueError("run has no completed DXMT frames")
    for key in ("lifecycle_interruptions", "thermal_changes", "memory_pressure_warnings", "errors"):
        if not isinstance(run.get(key), list):
            raise ValueError(f"run.{key} must be a list")
        for index, event in enumerate(run[key]):
            if not isinstance(event, dict):
                raise ValueError(f"run.{key}[{index}] must be an object")
            _timestamp(event.get("timestamp_utc"), f"run.{key}[{index}].timestamp_utc")
    if len(run["memory_pressure_warnings"]) != run["memory_pressure_events"]:
        raise ValueError("memory warning count does not match timestamped events")
    peak_metal = run.get("peak_sampled_metal_allocation_bytes")
    peak_footprint = run.get("peak_sampled_process_footprint_bytes")
    if type(peak_metal) is not int or peak_metal < 0:
        raise ValueError("run.peak_sampled_metal_allocation_bytes must be a nonnegative integer")
    if peak_footprint is not None and (type(peak_footprint) is not int or peak_footprint < 0):
        raise ValueError("run.peak_sampled_process_footprint_bytes must be nonnegative or null")
    if require_complete and (run["status"] != "completed" or
                             run["actual_duration_seconds"] < requested * 0.95):
        raise ValueError("run is incomplete or shorter than its requested duration")
    if not isinstance(samples, list) or not samples:
        raise ValueError("missing timed load samples")
    previous_elapsed = -1
    for index, sample in enumerate(samples):
        if not isinstance(sample, dict):
            raise ValueError(f"samples[{index}] must be an object")
        elapsed = sample.get("elapsed_ms")
        if type(elapsed) is not int or elapsed < 0 or elapsed <= previous_elapsed:
            raise ValueError("sample elapsed_ms values must increase")
        previous_elapsed = elapsed
        _timestamp(sample.get("timestamp_utc"), f"samples[{index}].timestamp_utc")
        for key in ("cpu_submission_p50_ms", "cpu_submission_p95_ms",
                    "completion_wait_p50_ms", "completion_wait_p95_ms",
                    "frame_interval_p50_ms", "frame_interval_p95_ms", "frame_interval_p99_ms"):
            _finite_nonnegative(sample.get(key), f"samples[{index}].{key}")
        for count_key, p50_key, p95_key in (
            ("pacing_wake_samples", "pacing_wake_late_p50_ms", "pacing_wake_late_p95_ms"),
            ("pacing_resume_samples", "pacing_resume_p50_ms", "pacing_resume_p95_ms"),
        ):
            keys = (count_key, p50_key, p95_key)
            if not any(key in sample for key in keys):
                continue
            count = sample.get(count_key)
            if type(count) is not int or count < 0 or not all(key in sample for key in keys):
                raise ValueError(f"samples[{index}] has incomplete pacing data")
            if count:
                _finite_nonnegative(sample[p50_key], f"samples[{index}].{p50_key}")
                _finite_nonnegative(sample[p95_key], f"samples[{index}].{p95_key}")
                if sample[p95_key] < sample[p50_key]:
                    raise ValueError(f"samples[{index}] has unordered pacing percentiles")
            elif any(sample[key] is not None for key in keys[1:]):
                raise ValueError(f"samples[{index}] pacing percentiles require observations")
        for key in ("cumulative_completed_frames", "cumulative_missed_deadlines",
                    "metal_allocation_bytes",
                    "thermal_state", "display_callback_count",
                    "display_missed_callback_estimate", "memory_pressure_events"):
            if type(sample.get(key)) is not int or sample[key] < 0:
                raise ValueError(f"samples[{index}].{key} must be a nonnegative integer")
        footprint_available = _boolean(sample, "process_footprint_available")
        _flag(sample, "process_footprint_available", footprint_available)
        footprint = sample.get("process_footprint_bytes")
        if footprint_available:
            if type(footprint) is not int or footprint < 0:
                raise ValueError(f"samples[{index}].process_footprint_bytes must be a nonnegative integer")
        elif footprint is not None:
            raise ValueError(f"samples[{index}].process_footprint_bytes must be null when unavailable")
        if sample.get("backend") != "DXMT / Metal":
            raise ValueError(f"samples[{index}] backend is not DXMT / Metal")
        _flag(sample, "dxmt_metal_interface_verified", True)
        _flag(sample, "fallback_attempted", False)
    expected_samples = max(2, math.floor(run["actual_duration_seconds"] /
                                        workload["sampling_interval_seconds"]))
    if len(samples) < expected_samples:
        raise ValueError(f"only {len(samples)} samples for {run['actual_duration_seconds']:.1f} seconds; expected at least {expected_samples}")
    if samples[0]["elapsed_ms"] != 0:
        raise ValueError("first sample must mark workload start at elapsed_ms 0")
    interval_ms = workload["sampling_interval_seconds"] * 1000
    if any(right["elapsed_ms"] - left["elapsed_ms"] > interval_ms * 2
           for left, right in zip(samples, samples[1:])):
        raise ValueError("load sample gap exceeds twice the configured interval")
    if previous_elapsed > run["actual_duration_seconds"] * 1000 + 5000:
        raise ValueError("samples extend beyond actual run duration")
    if samples[-1]["cumulative_completed_frames"] > run["completed_frames"]:
        raise ValueError("sample frame count exceeds final run frame count")
    if samples[-1]["cumulative_missed_deadlines"] > run["missed_deadlines"]:
        raise ValueError("sample deadline count exceeds final run count")
    for metric in ("cpu_submission_ms", "completion_wait_ms", "frame_interval_ms",
                   "metal_allocation_bytes", "process_footprint_bytes", "thermal_state",
                   "memory_pressure_events", "display_callback_count", "gpu_frame_time_ms",
                   "presented_frames", "dropped_frames"):
        item = methods.get(metric)
        if not isinstance(item, dict) or type(item.get("available")) is not bool:
            raise ValueError(f"{metric} must declare boolean availability")
        if item["available"] and not item.get("definition"):
            raise ValueError(f"{metric} requires its in-app measurement definition")
        if not item["available"] and (not item.get("reason") or not item.get("external_collection_method")):
            raise ValueError(f"{metric} must be explicitly unavailable with a reason and collection method")


def check(report, require_complete=True):
    if not isinstance(report, dict):
        raise ValueError("expected a JSON object")
    if report.get("schema_version") == 1:
        return check_triangle(report)
    return check_load(report, require_complete=require_complete)


def read_report(path, require_complete=True):
    report = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    check(report, require_complete=require_complete)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    try:
        report = read_report(args.report)
    except (OSError, ValueError, TypeError) as exc:
        parser.exit(1, f"DXMT diagnostic did not pass: {exc}\n")
    if report.get("schema_version") == 2:
        print(f"DXMT load report passed: {report['run']['actual_duration_seconds']:.1f} seconds")
    else:
        print(f"DXMT pixel and backend checks passed on iOS {report['ios_version']}")


if __name__ == "__main__":
    main()
