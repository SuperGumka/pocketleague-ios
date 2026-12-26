"""Build and measure synthetic PE relocation fixtures."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

from PocketRecompiler.abi_fixture import lift_abi_fixture
from PocketRecompiler.large_fixture import LIMIT, verify_table
from PocketRecompiler.pe import Image
from scripts.build import BUILD, CLANG, ROOT, WINDOWS, X64, ZIG


FIXTURES = ROOT / "fixtures"
SIZES = (4, 12, 24)


def timed(command):
    start = time.perf_counter()
    subprocess.run([os.fspath(arg) for arg in command], check=True)
    return time.perf_counter() - start


def worker_args(i, native=False):
    return [
        f"-DPOCKET_SCALE_TWEAK={i + 1}",
        f"-Dpocket_abi_entry={'native' if native else 'worker'}_{i}",
        f"-Dabi_service=service_{i}", f"-Dabi_end=end_{i}",
        *(["-DPOCKET_NATIVE_REFERENCE", "-Dpocket_abi_callback=pocket_large_callback"] if native else []),
    ]


def prepare(count, directory):
    directory.mkdir(parents=True, exist_ok=True)
    body = ['.section .rdata,"dr"', '.ascii "PKSCALE1"', f".long {count}, 0"]
    body.extend(f".quad worker_{i}, service_{i}, end_{i}" for i in range(count))
    table = directory / "table.S"
    table.write_text("\n".join(body) + "\n", encoding="ascii")
    objects = []
    assemble = 0.0
    for i, source in enumerate([FIXTURES / "abi_guest.S"] * count + [table]):
        obj = directory / f"pe-{i}.obj"
        flags = worker_args(i) if i < count else []
        assemble += timed([*CLANG, "-target", "x86_64-windows-msvc", *flags, "-c", source, "-o", obj])
        objects.append(obj)
    pe = directory / "scaled.exe"
    pe_link = timed([*ZIG, "lld-link", "/entry:worker_0", "/subsystem:console", "/dynamicbase",
                     "/fixed:no", "/nodefaultlib", "/timestamp:0", f"/out:{pe}", *objects])
    start = time.perf_counter()
    blob = pe.read_bytes()
    base, rows = verify_table(Image(blob))
    if len(rows) != count:
        raise ValueError("scaled fixture count mismatch")
    identity = hashlib.sha256(blob).hexdigest()
    sources = []
    registry = ['#include "large_fixture.h"']
    for i, (worker, callback, _, _) in enumerate(rows):
        source = directory / f"worker-{i}.c"
        source.write_text("#define pocket_abi_callback pocket_large_callback\n"
                          + lift_abi_fixture(worker, callback, entry_symbol=f"scaled_{i}", scaled=True),
                          encoding="ascii")
        sources.append(source)
        registry.extend([
            "#ifdef POCKET_LARGE_NATIVE",
            f"#define scaled_{i} native_{i}",
            "#endif",
            f"extern ABI_WINDOWS uint64_t scaled_{i}(uint64_t, double, const uint64_t *, uint64_t,",
            "    uint64_t, double, const uint64_t *);",
        ])
    registry.extend([
        f'const char pocket_large_identity[] = "{identity}";',
        f"const unsigned pocket_large_count = {count};",
        f"const uint64_t pocket_large_base = UINT64_C({base});",
        "const PocketLargeRow pocket_large_rows[] = {",
    ])
    for i, (worker, _, preferred, relocated) in enumerate(rows):
        registry.append(f"    {{UINT64_C({preferred}), UINT64_C({relocated}), {worker.entry}, scaled_{i}}},")
    registry.extend(["};", ""])
    register = directory / "registry.c"
    register.write_text("\n".join(registry), encoding="ascii")
    sources.append(register)
    return sources, {
        "count": count, "identity": identity, "pe_bytes": len(blob),
        "guest_text_bytes": sum(len(worker.code) for worker, *_ in rows),
        "c_bytes": sum(source.stat().st_size for source in sources),
        "assemble_s": assemble, "pe_link_s": pe_link, "lift_and_prepare_s": time.perf_counter() - start,
    }


def compile_objects(sources, compiler, directory):
    output = []
    seconds = 0.0
    for i, source in enumerate([*sources, FIXTURES / "large_probe.c"]):
        obj = directory / f"lifted-{i}.o"
        seconds += timed([*compiler, "-I", FIXTURES, "-c", source, "-o", obj])
        output.append(obj)
    return output, seconds


def host_benchmark(count, opt, directory):
    from scripts.check_arm64 import check_bridge

    sources, stats = prepare(count, directory)
    flags = [*CLANG, "-target", "aarch64-linux-musl", "-mcpu=apple_a15", f"-{opt}",
             "-ffreestanding", "-fno-stack-protector", "-fno-sanitize=all"]
    objects, compile_s = compile_objects(sources, flags, directory)
    elf = directory / "linked.elf"
    link_s = timed([*flags, "-nostdlib", "-static", "-fno-pic", "-Wl,-e,pocket_large_selftest",
                   *objects, "-o", elf])
    start = time.perf_counter()
    check_bridge(elf, instruction_limit=1_000_000)
    test_s = time.perf_counter() - start
    stats.update(opt=opt, arm64_compile_s=compile_s, arm64_link_s=link_s,
                 arm64_object_bytes=sum(obj.stat().st_size for obj in objects),
                 arm64_linked_bytes=elf.stat().st_size, arm64_test_s=test_s,
                 peak_build_memory_bytes=None, ipa_delta_bytes=None)
    if X64 and WINDOWS:
        native = directory / "native.exe"
        workers = []
        for i in range(count):
            obj = directory / f"native-{i}.o"
            timed([*CLANG, *worker_args(i, True), "-c", FIXTURES / "abi_guest.S", "-o", obj])
            workers.append(obj)
        timed([*CLANG, f"-{opt}", "-fno-sanitize=all", "-I", FIXTURES, "-DPOCKET_LARGE_NATIVE",
               "-DPOCKET_LARGE_HOST", *workers, sources[-1], FIXTURES / "large_probe.c", "-o", native])
        stats["native_test_s"] = timed([native])
    return stats


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    bench = commands.add_parser("benchmark")
    bench.add_argument("--count", type=int, action="append")
    bench.add_argument("--opt", choices=("O0", "O2"), action="append")
    apple = commands.add_parser("apple-objects")
    apple.add_argument("count", type=int)
    apple.add_argument("directory", type=Path)
    apple.add_argument("compiler", nargs=argparse.REMAINDER)
    link = commands.add_parser("apple-link")
    link.add_argument("metrics", type=Path)
    link.add_argument("compiler", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    os.environ.setdefault("ZIG_GLOBAL_CACHE_DIR", os.fspath(ROOT / "out" / "zig-cache"))
    os.environ.setdefault("ZIG_LOCAL_CACHE_DIR", os.fspath(ROOT / "out" / "zig-local"))
    if args.action == "apple-link":
        elapsed = timed(args.compiler)
        if args.metrics.is_file():
            stats = json.loads(args.metrics.read_text(encoding="ascii"))
            stats["app_link_invocation_s"] = elapsed
            args.metrics.write_text(json.dumps(stats), encoding="ascii")
        return
    counts = [args.count] if args.action == "apple-objects" else args.count or SIZES
    if any(not 1 <= count <= LIMIT for count in counts):
        parser.error(f"count must be in 1..{LIMIT}")
    if args.action == "apple-objects":
        sources, stats = prepare(args.count, args.directory)
        objects, seconds = compile_objects(sources, args.compiler, args.directory)
        stats.update(arm64_compile_s=seconds, arm64_object_bytes=sum(obj.stat().st_size for obj in objects))
        (args.directory / "metrics.json").write_text(json.dumps(stats), encoding="ascii")
        print(stats["identity"])
        return
    report = [host_benchmark(count, opt, BUILD / "large-aot" / f"{count}-{opt}")
              for count in counts for opt in args.opt or ("O0", "O2")]
    path = BUILD / "large-aot" / "metrics.json"
    path.write_text(json.dumps(report, indent=2), encoding="ascii")
    print(path)


if __name__ == "__main__":
    main()
