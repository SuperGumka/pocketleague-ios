"""Verify the complete x86recomp host process against the original Windows oracle."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess


def verify_trace(events, images):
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
        if any(int(row[6], 16) != (1 if reason < 2 else 0) for row in selected):
            raise ValueError(f"incorrect reserved argument for lifecycle event {reason}")
    if threads[1] != threads[0] or threads[2] != threads[3] or threads[1] == threads[2]:
        raise ValueError("worker and main thread share a guest thread identity")
    if len(set(bases.values())) != 2 or f"PL_THREAD enter {threads[2]} " not in events or "PL_RESULT 0" not in events:
        raise ValueError("missing worker entry or normal process completion")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runner", required=True, type=Path)
    parser.add_argument("--reference", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    reference = json.loads((args.reference / "evaluation.json").read_text())
    expected = reference["windows_oracle"]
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
        if mode == "normal":
            records = [json.loads(line) for line in proc.stdout.splitlines() if line.startswith("{")]
            if records != [expected]:
                raise ValueError("complete PE result differs from the native Windows oracle")
            verify_trace(proc.stderr, reference["images"])
        elif "PL_THREAD enter " in proc.stderr:
            raise ValueError(f"{mode}: a worker ran despite the controlled failure")
    print("Complete host process, lifecycle, result 94, and controlled failures passed")


if __name__ == "__main__":
    main()
