"""Batch synthetic calls inside native code to amortize Python/FFI overhead."""

import argparse
import ctypes
import json
import math
import platform
import statistics
import time

from scripts.build import OPT_LEVELS, host_library


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--opt", default="O2", choices=OPT_LEVELS)
    parser.add_argument("--thin-lto", action="store_true")
    parser.add_argument("--iterations", type=int, default=250_000)
    parser.add_argument("--samples", type=int, default=21)
    args = parser.parse_args()
    if not 1 <= args.iterations <= 0xFFFFFFFF or not 1 <= args.samples <= 1000:
        parser.error("iterations must fit in uint32 and samples must be between 1 and 1000")

    binary = host_library(args.opt, args.thin_lto)
    lib = ctypes.CDLL(str(binary))
    lib.pocket_selftest.argtypes = []
    lib.pocket_selftest.restype = ctypes.c_uint
    status = lib.pocket_selftest()
    if status:
        parser.exit(1, f"Native self-test failed at case {status}\n")
    batch = lib.pocket_benchmark
    batch.argtypes = [ctypes.c_uint32]
    batch.restype = ctypes.c_uint32
    checksum = batch(args.iterations)
    samples = []
    for _ in range(args.samples):
        begin = time.perf_counter_ns()
        observed = batch(args.iterations)
        delta = time.perf_counter_ns() - begin
        if observed != checksum:
            parser.exit(1, "Inconsistent benchmark checksum\n")
        samples.append(delta / args.iterations)
    print(json.dumps({
        "host": platform.machine(),
        "os": platform.system(),
        "optimization": args.opt,
        "thin_lto": args.thin_lto,
        "iterations": args.iterations,
        "samples": args.samples,
        "p50_ns_per_iteration": round(statistics.median(samples), 3),
        "p95_ns_per_iteration": round(sorted(samples)[math.ceil(0.95 * len(samples)) - 1], 3),
        "binary_bytes": binary.stat().st_size,
        "checksum": checksum,
    }, indent=2))


if __name__ == "__main__":
    main()
