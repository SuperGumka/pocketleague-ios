"""Build original ABI gap PEs and compare native Windows and emulated ARM64 runs."""

import argparse
import hashlib
import os
import subprocess

from PocketRecompiler.gap_fixture import lift_gap_fixture
from PocketRecompiler.pe import Image
from scripts.build import BUILD, CLANG, ROOT, WINDOWS, X64, ZIG, build_artifact


FORMS = ("fp", "callback", "unwind")
SOURCE = ROOT / "fixtures" / "abi_gap.S"
RUNTIME = ROOT / "PocketRuntime"
PROBE = RUNTIME / "gap_probe.c"
HEADER = RUNTIME / "gap_probe.h"


def prepare(form):
    directory = BUILD / "abi-gaps" / form
    object_file = directory / "guest.obj"
    pe = directory / "guest.exe"
    lifted = directory / "lifted.c"
    define = f"-DPOCKET_GAP_{form.upper()}=1"
    build_artifact(object_file, [SOURCE], [
        *CLANG, "-target", "x86_64-windows-msvc", define, "-c", SOURCE, "-o", "{output}",
    ])
    build_artifact(pe, [object_file], [
        *ZIG, "lld-link", f"/entry:gap_{form}_original", "/subsystem:console", "/fixed",
        "/nodefaultlib", "/timestamp:0", "/out:{output}", object_file,
    ])
    raw = pe.read_bytes()
    recompiler = ROOT / "PocketRecompiler"
    build_artifact(lifted, [pe, recompiler / "gap_fixture.py", recompiler / "loader.py",
                           recompiler / "pe.py"], generate=lambda: lift_gap_fixture(Image(raw), form))
    return lifted, hashlib.sha256(raw).hexdigest()


def check():
    from scripts.check_arm64 import check_bridge

    sources = [prepare(form)[0] for form in FORMS]
    directory = BUILD / "abi-gaps"
    for opt in ("O0", "O2"):
        compiler = [*CLANG, f"-{opt}", "-I", RUNTIME, "-fno-sanitize=all",
                    "-ffp-contract=off", "-fno-optimize-sibling-calls"]
        if WINDOWS and X64:
            objects = []
            for form in FORMS:
                obj = directory / f"{form}-native.obj"
                build_artifact(obj, [SOURCE], [
                    *CLANG, f"-DPOCKET_GAP_{form.upper()}=1", "-DPOCKET_GAP_NATIVE=1",
                    "-c", SOURCE, "-o", "{output}",
                ])
                objects.append(obj)
            native = directory / f"{opt}.exe"
            build_artifact(native, [*objects, *sources, PROBE, HEADER], [
                *compiler, "-DPOCKET_GAP_NATIVE=1", *objects, *sources, PROBE, "-lntdll", "-o", "{output}",
            ])
            result = subprocess.run([native], check=False)
            if result.returncode:
                raise RuntimeError(f"{opt} Windows ABI gap check failed (mask {result.returncode})")
            print(f"{opt} Windows native and lifted FP, reentry and unwind checks passed", flush=True)

        arm = directory / f"{opt}.elf"
        build_artifact(arm, [*sources, PROBE, HEADER], [
            *compiler, "-target", "aarch64-linux-musl", "-mcpu=apple_a15", "-ffreestanding",
            "-fno-stack-protector", "-nostdlib", "-static", "-fno-pic", "-Wl,-e,pocket_gap_selftest",
            *sources, PROBE, "-o", "{output}",
        ])
        print(f"{opt} ARM64 emulation (FP, reentry and modeled guest unwind):", flush=True)
        check_bridge(arm, instruction_limit=30000)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare", choices=FORMS)
    args = parser.parse_args()
    os.environ.setdefault("ZIG_GLOBAL_CACHE_DIR", os.fspath(ROOT / "out" / "zig-cache"))
    os.environ.setdefault("ZIG_LOCAL_CACHE_DIR", os.fspath(ROOT / "out" / "zig-local"))
    if args.prepare:
        _, identity = prepare(args.prepare)
        print(identity)
    else:
        check()


if __name__ == "__main__":
    main()
