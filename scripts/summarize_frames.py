"""Summarize measured frame telemetry exported as CSV."""

import argparse
from collections import Counter
import csv
import json
import math
from pathlib import Path


def summarize(rows):
    samples = {key: [] for key in ("frame_ms", "cpu_ms", "gpu_ms", "footprint_bytes", "metal_bytes")}
    thermal = Counter()
    for line, row in enumerate(rows, start=2):
        for key, values in samples.items():
            field = (row.get(key) or "").strip()
            if not field and key != "frame_ms":
                continue
            try:
                number = int(field) if key.endswith("_bytes") else float(field)
                if number < 0 or (key == "frame_ms" and number == 0) or not math.isfinite(number):
                    raise ValueError
            except (ValueError, OverflowError) as exc:
                raise ValueError(f"invalid {key} at CSV line {line}") from exc
            values.append(number)
        state = (row.get("thermal_state") or "").strip()
        if state:
            thermal[state] += 1

    frames = samples["frame_ms"]
    if not frames:
        raise ValueError("CSV has no frame samples")
    elapsed = math.fsum(frames)
    result = {"frame_count": len(frames), "duration_s": elapsed / 1000, "average_fps": 1000 * len(frames) / elapsed}
    for key, values in samples.items():
        values.sort()
        if values and key.endswith("_bytes"):
            result[key] = {"samples": len(values), "peak": values[-1]}
        elif values:
            result[key] = {
                "samples": len(values),
                **{f"p{q}": values[math.ceil(q / 100 * len(values)) - 1] for q in (50, 95, 99)},
            }
    if thermal:
        result["thermal_frame_counts"] = dict(thermal)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    args = parser.parse_args()
    try:
        with args.csv.open(newline="", encoding="utf-8-sig") as source:
            print(json.dumps(summarize(csv.DictReader(source)), indent=2))
    except (OSError, ValueError, OverflowError) as exc:
        parser.exit(1, f"Could not summarize the capture: {exc}\n")


if __name__ == "__main__":
    main()
