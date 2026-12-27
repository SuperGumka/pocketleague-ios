"""Verify the complete x86recomp host process against the original Windows oracle."""

import argparse
import json
from pathlib import Path
import subprocess


def verify_trace(events):
    tls = [line.split() for line in events.splitlines() if line.startswith("PL_TLS ")]
    dll = [line.split() for line in events.splitlines() if line.startswith("PL_DLL ")]
    for reason in range(4):
        selected = [row for row in tls if int(row[2]) == reason]
        if [row[1] for row in selected] != ["fixture.dll"] * 2 + ["fixture.exe"] * 3:
            raise ValueError(f"incorrect TLS callback order for reason {reason}: {selected}")
        if len({row[3] for row in selected}) != 1:
            raise ValueError("one notification ran on multiple guest threads")
        observed = next((row for row in dll if int(row[2]) == reason), None)
        if not observed or observed[1] != "fixture.dll" or observed[3] != selected[0][3]:
            raise ValueError(f"missing DLL lifecycle event {reason}")
        if any(int(row[6], 16) != (1 if reason < 2 else 0) for row in [*selected, observed]):
            raise ValueError(f"incorrect reserved argument for lifecycle event {reason}")
    if tls[0][3] == next(row[3] for row in tls if row[2] == "2"):
        raise ValueError("worker and main thread share a guest thread identity")
    if "PL_THREAD enter " not in events or "PL_RESULT 0" not in events:
        raise ValueError("missing worker entry or normal process completion")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runner", required=True, type=Path)
    parser.add_argument("--reference", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    expected = json.loads((args.reference / "evaluation.json").read_text())["windows_oracle"]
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
            verify_trace(proc.stderr)
        elif "PL_THREAD enter " in proc.stderr:
            raise ValueError(f"{mode}: a worker ran despite the controlled failure")
    print("Complete host process, lifecycle, result 94, and controlled failures passed")


if __name__ == "__main__":
    main()
