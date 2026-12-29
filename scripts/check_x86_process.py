"""Verify the complete x86recomp host process against the original Windows oracle."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess

from scripts.evaluate_pe_runtime import COMPACT_BASES, COMPACT_LAYOUT


def verify_compact(events):
    arena = [row.split() for row in events.splitlines() if row.startswith("PL_ARENA ")]
    if len(arena) != 1 or int(arena[0][1]) != 1 << COMPACT_LAYOUT["kPocketArenaBits"]:
        raise ValueError("the process did not reserve the compact guest arena")
    if int(arena[0][2]) not in (4096, 16384):
        raise ValueError("unexpected host page size")
    for row in events.splitlines():
        if row.startswith(("PL_TLS ", "PL_DLL ")):
            _, module, _, _, base, _, _ = row.split()
            if int(base, 16) != COMPACT_BASES[module]:
                raise ValueError(f"{module} did not load at the compact base")


def verify_trace(events, images, *, require_worker=True):
    lifecycle = [line.split() for line in events.splitlines() if line.startswith(("PL_TLS ", "PL_DLL "))]
    expected_order = [1, 2, 3, 0]
    pattern = [("PL_TLS", "fixture.dll")] * len(images["fixture.dll"]["tls_callback_rvas"])
    pattern += [("PL_DLL", "fixture.dll")]
    pattern += [("PL_TLS", "fixture.exe")] * len(images["fixture.exe"]["tls_callback_rvas"])
    if [int(row[2]) for row in lifecycle] != [reason for reason in expected_order for _ in pattern]:
        raise ValueError("incorrect process and thread lifecycle order")
    threads = {}
    bases = {}
    for reason in expected_order:
        selected = [row for row in lifecycle if int(row[2]) == reason]
        if [tuple(row[:2]) for row in selected] != pattern:
            raise ValueError(f"incorrect callback or DLL entry order for reason {reason}")
        if len({row[3] for row in selected}) != 1:
            raise ValueError("one notification ran on multiple guest threads")
        threads[reason] = selected[0][3]
        for module in ("fixture.dll", "fixture.exe"):
            subset = [row for row in selected if row[1] == module]
            if len({int(row[4], 16) for row in subset}) != 1:
                raise ValueError(f"inconsistent module argument for {module}")
            base = int(subset[0][4], 16)
            if bases.setdefault(module, base) != base:
                raise ValueError(f"{module} base changed during the same process")
            callbacks = [int(row[5], 16) - base for row in subset if row[0] == "PL_TLS"]
            if callbacks != images[module]["tls_callback_rvas"]:
                raise ValueError(f"incorrect callback destinations for {module}")
            if module == "fixture.dll":
                entry = next(row for row in subset if row[0] == "PL_DLL")
                if int(entry[5], 16) - base != images[module]["entry_rva"]:
                    raise ValueError("wrong DLL entry destination")
        if any(bool(int(row[6], 16)) != (row[0] == "PL_DLL" and reason < 2) for row in selected):
            raise ValueError(f"incorrect reserved argument for lifecycle event {reason}")
    if threads[1] != threads[0] or threads[2] != threads[3] or threads[1] == threads[2]:
        raise ValueError("worker and main thread share a guest thread identity")
    if len(set(bases.values())) != 2 or "PL_RESULT 0" not in events.splitlines():
        raise ValueError("missing module identity or normal process completion")
    if require_worker and f"PL_THREAD enter {threads[2]} " not in events:
        raise ValueError("missing linked worker entry")
    return [(kind, module, int(reason), thread == threads[2], int(target, 16) - int(base, 16),
             bool(int(reserved, 16))) for kind, module, reason, thread, base, target, reserved in lifecycle]


def verify_device(report, reference, native_lifecycle):
    expected = reference["windows_oracle"]
    mode = report["mode"]
    statuses = {"normal": 0, "reject-init": 1114, "reject-thread": 3}
    if report["schema_version"] != 1 or report["status"] != "passed" or mode not in statuses:
        raise ValueError("the iPhone diagnostic did not report a passing supported mode")
    if report["jit_used"] is not False or report["fallback_used"] is not False or report["expected_sum"] != expected["sum"]:
        raise ValueError("unexpected execution backend or expected result")
    for module, key in (("fixture.exe", "exe_sha256"), ("fixture.dll", "dll_sha256")):
        if report[key] != reference["images"][module]["sha256"]:
            raise ValueError(f"{module} differs from the native Windows oracle")
    events = report["trace"]
    if "PL_ERROR " in events or report["exit_status"] != statuses[mode]:
        raise ValueError(f"unexpected result for {mode}")
    if mode == "normal":
        if report["guest_result"] != expected or report["actual_sum"] != expected["sum"] or "PL_ENTRY " not in events:
            raise ValueError("the complete iPhone result differs from the Windows oracle")
        if verify_trace(events, reference["images"]) != native_lifecycle:
            raise ValueError("the iPhone loader lifecycle differs from native Windows")
    elif "PL_THREAD enter " in events or f"PL_RESULT {statuses[mode]}" not in events.splitlines():
        raise ValueError("incorrect controlled failure trace")
    elif mode == "reject-init" and "PL_ENTRY " in events:
        raise ValueError("the EXE entry ran after initialization failed")
    elif mode == "reject-thread" and ("PL_ENTRY " not in events or "PL_THREAD rejected target " not in events):
        raise ValueError("the guest did not reach the controlled worker failure")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--runner", type=Path)
    target.add_argument("--device-report", type=Path)
    parser.add_argument("--reference", required=True, type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--compact", action="store_true", help="require the compact arena and rebased modules")
    parser.add_argument("--restart-stress", action="store_true", help="exercise 100 runs in one host process")
    args = parser.parse_args()
    reference = json.loads((args.reference / "evaluation.json").read_text())
    expected = reference["windows_oracle"]
    native_trace = (args.reference / "windows-process.trace").read_text(encoding="utf-8")
    native_lifecycle = verify_trace(native_trace, reference["images"], require_worker=False)
    if args.device_report:
        report = json.loads(args.device_report.read_text(encoding="utf-8"))
        verify_device(report, reference, native_lifecycle)
        if args.compact:
            verify_compact(report["trace"])
        print(f"iPhone full-process report passed for {report['mode']}")
        return
    if args.out is None:
        parser.error("--runner requires --out for the execution traces")
    for name in ("fixture.exe", "fixture.dll"):
        digest = hashlib.sha256((args.reference / name).read_bytes()).hexdigest()
        if digest != reference["images"][name]["sha256"]:
            raise ValueError(f"{name} differs from the original Windows oracle")
    args.out.mkdir(parents=True, exist_ok=True)
    for mode, status in (("normal", 0), ("reject-init", 1114), ("reject-thread", 3)):
        proc = subprocess.run([args.runner.resolve(), (args.reference / "fixture.exe").resolve(), mode],
                              text=True, capture_output=True, timeout=30)
        (args.out / f"{mode}.stdout").write_text(proc.stdout, encoding="utf-8")
        (args.out / f"{mode}.trace").write_text(proc.stderr, encoding="utf-8")
        print(proc.stderr, end="", flush=True)
        if proc.returncode != status % 256 or f"PL_RESULT {status}" not in proc.stderr.splitlines():
            raise ValueError(f"{mode}: expected process result {status}, got {proc.returncode}")
        if args.compact:
            verify_compact(proc.stderr)
        if mode == "normal":
            records = [json.loads(line) for line in proc.stdout.splitlines() if line.startswith("{")]
            if records != [expected]:
                raise ValueError("complete PE result differs from the native Windows oracle")
            if verify_trace(proc.stderr, reference["images"]) != native_lifecycle:
                raise ValueError("linked loader lifecycle differs from native Windows")
        elif "PL_THREAD enter " in proc.stderr:
            raise ValueError(f"{mode}: a worker ran despite the controlled failure")
    print("Complete host process, lifecycle, result 94, and controlled failures passed")
    if not args.restart_stress:
        return
    fixture = (args.reference / "fixture.exe").resolve()
    valid = subprocess.run([args.runner.resolve(), fixture, "validate-image"], text=True, capture_output=True, timeout=30)
    if valid.returncode or "PL_IMAGE validated" not in valid.stderr:
        raise ValueError(f"PE validator rejected the original fixture: {valid.stderr}")
    data = fixture.read_bytes()
    pe_offset = int.from_bytes(data[0x3c:0x40], "little")
    for label, rejected, reason in (
            ("truncated-header", data[:pe_offset + 8], "truncated PE header"),
            ("truncated-sections", data[:pe_offset + 24 + int.from_bytes(data[pe_offset + 20:pe_offset + 22], 'little')],
             "invalid PE optional header or section table"),
            ("truncated-content", data[:len(data) // 2], "invalid PE section extent")):
        path = (args.out / f"invalid-{label}.input").resolve()
        path.write_bytes(rejected)
        invalid = subprocess.run([args.runner.resolve(), path, "validate-image"], text=True, capture_output=True, timeout=30)
        path.unlink()
        if invalid.returncode != 1 or reason not in invalid.stderr:
            raise ValueError(f"PE validation did not reject {label} and release the mapping: {invalid.stderr}")
    print("The valid PE mapped and three truncated PE inputs were rejected without leaving committed pages")
    result = subprocess.run([args.runner.resolve(), (args.reference / "fixture.exe").resolve(), "restart-stress"],
                            text=True, capture_output=True, timeout=120)
    (args.out / "restart-stress.trace").write_text(result.stderr, encoding="utf-8")
    (args.out / "restart-stress.stdout").write_text(result.stdout, encoding="utf-8")
    runs = result.stderr.split("PL_RESTART begin ")[1:]
    if result.returncode or len(runs) != 100:
        raise ValueError(f"restart stress failed after {len(runs)} starts (exit {result.returncode})")
    for index, trace in enumerate(runs):
        status = (0, 1114, 0, 3)[index % 4]
        if f"PL_RESULT {status}" not in trace.splitlines() or "PL_RESTART reclaimed " not in trace:
            raise ValueError(f"restart {index + 1} did not finish and reclaim its arena")
        if status == 0 and verify_trace(trace, reference["images"]) != native_lifecycle:
            raise ValueError(f"restart {index + 1} changed the loader lifecycle")
        if status and ("PL_THREAD enter " in trace or (status == 1114 and "PL_ENTRY " in trace)):
            raise ValueError(f"restart {index + 1} changed the controlled failure path")
    records = [json.loads(line) for line in result.stdout.splitlines() if line.startswith("{")]
    if records != [expected] * 50:
        raise ValueError("a repeated PE result differed from the Windows oracle")
    print("100 launches in one host process passed, including 50 controlled failure runs")


if __name__ == "__main__":
    main()
