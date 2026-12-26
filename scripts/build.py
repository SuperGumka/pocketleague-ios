"""Reproducible, synthetic-only build. Run with python -m scripts.build."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import time

from PocketRecompiler.lift import lift
from PocketRecompiler.pe import Image


ROOT = Path(__file__).resolve().parents[1]
BUILD = Path(os.environ.get("POCKET_SYNTHETIC_BUILD_DIR", ROOT / "out" / "synthetic-v1"))
if not BUILD.is_absolute():
    BUILD = ROOT / BUILD
ZIG = [sys.executable, "-m", "ziglang"]
CLANG = [*ZIG, "cc"]
RUNTIME = ROOT / "PocketRuntime"
FIXTURE = ROOT / "fixtures" / "guest.S"
DXMT_FIXTURE = ROOT / "fixtures" / "dxmt_guest.S"
DEPS = ROOT / "requirements-build.txt"
GUEST = BUILD / "guest.exe"
SOURCE = BUILD / "guest.c"
DXMT_GUEST = BUILD / "dxmt-guest.exe"
DXMT_SOURCE = BUILD / "dxmt-guest.c"
WINDOWS = sys.platform == "win32"
MAC = sys.platform == "darwin"
X64 = platform.machine().lower() in {"amd64", "x86_64"}
SHARED_EXTENSION = ".dll" if WINDOWS else ".dylib" if MAC else ".so"
OPT_LEVELS = ("O0", "O2", "O3", "Os")


def build_artifact(output, inputs, command=None, generate=None):
    """Publish each output atomically and reuse it only when its input key matches."""
    digest = hashlib.sha256()
    digest.update(json.dumps(command, default=str).encode())
    digest.update(platform.platform().encode())
    for path in [Path(__file__), DEPS, ROOT / "requirements.txt", *inputs]:
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    key = digest.hexdigest()
    stamp = output.with_name(output.name + ".sha256")
    if output.is_file() and stamp.is_file():
        content = hashlib.sha256(output.read_bytes()).hexdigest()
        if stamp.read_text(encoding="ascii") == f"{key} {content}":
            return "cached"
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        staged = Path(temp) / output.name
        start = time.perf_counter()
        if command is not None:
            argv = [os.fspath(value).replace("{output}", os.fspath(staged)) for value in command]
            subprocess.run(argv, cwd=ROOT, check=True)
        else:
            staged.write_text(generate(), encoding="utf-8", newline="\n")
        # A concurrent build may use a different key. Publishing the digest of
        # the output with its key prevents a mismatched pair from being reused.
        content = hashlib.sha256(staged.read_bytes()).hexdigest()
        staged_stamp = Path(temp) / stamp.name
        staged_stamp.write_text(f"{key} {content}", encoding="ascii")
        os.replace(staged, output)
        os.replace(staged_stamp, stamp)
    return round(time.perf_counter() - start, 4)


def build(args):
    BUILD.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(BUILD).free
    print(f"Synthetic output has {free // (1024 * 1024)} MiB free", flush=True)
    if free < 256 * 1024 * 1024:
        raise RuntimeError("the synthetic build requires at least 256 MiB of free space")
    os.environ.setdefault("ZIG_GLOBAL_CACHE_DIR", os.fspath(ROOT / "out" / "zig-cache"))
    os.environ.setdefault("ZIG_LOCAL_CACHE_DIR", os.fspath(ROOT / "out" / "zig-local"))
    guest_object = BUILD / "guest.obj"
    protocol = ROOT / "PocketRecompiler"
    stats = {
        "coff_seconds": build_artifact(guest_object, [FIXTURE], [
            *CLANG, "-target", "x86_64-windows-msvc", "-c", FIXTURE, "-o", "{output}",
        ]),
        "pe_seconds": build_artifact(GUEST, [guest_object], [
            *ZIG, "lld-link", "/entry:pocket_guest", "/subsystem:console", "/fixed",
            "/nodefaultlib", "/timestamp:0", "/out:{output}", guest_object,
        ]),
        "lift_seconds": build_artifact(
            SOURCE, [GUEST, protocol / "lift.py", protocol / "pe.py"],
            generate=lambda: lift(Image(GUEST.read_bytes())),
        ),
    }

    dxmt_object = BUILD / "dxmt-guest.obj"
    stats["dxmt_coff_seconds"] = build_artifact(dxmt_object, [DXMT_FIXTURE], [
        *CLANG, "-target", "x86_64-windows-msvc", "-c", DXMT_FIXTURE, "-o", "{output}",
    ])
    stats["dxmt_pe_seconds"] = build_artifact(DXMT_GUEST, [dxmt_object], [
        *ZIG, "lld-link", "/entry:pocket_dxmt_guest", "/subsystem:console", "/fixed",
        "/nodefaultlib", "/timestamp:0", "/out:{output}", dxmt_object,
    ])
    dxmt_image = Image(DXMT_GUEST.read_bytes())
    dxmt_base, dxmt_code = dxmt_image.synthetic_code()
    # The fixture has 16 bytes of register setup, a 5-byte call, a guest ret,
    # then the mapped one-byte host-call thunk at offset 22.
    bridge_rva = dxmt_base + 22
    if dxmt_code[22] != 0xC3:
        raise RuntimeError("DXMT fixture bridge thunk moved; update its explicit RVA mapping")
    stats["dxmt_lift_seconds"] = build_artifact(
        DXMT_SOURCE, [DXMT_GUEST, DXMT_FIXTURE, protocol / "lift.py", protocol / "pe.py"],
        generate=lambda: lift(dxmt_image, bridge_rvas={bridge_rva}),
    )
    if "pocket_dxmt_bridge(g->host_context" not in DXMT_SOURCE.read_text(encoding="utf-8"):
        raise RuntimeError("the DXMT fixture did not lift to its explicit host bridge")

    if args.target == "prepare":
        print(json.dumps(stats))
        return

    options = [f"-{args.opt}", "-Wall", "-Wextra", "-Werror", "-I", RUNTIME]
    if args.thin_lto:
        options.append("-flto=thin")
    inputs = [SOURCE, DXMT_SOURCE, RUNTIME / "pocket_runtime.h"]
    if args.target == "ios-object":
        output = BUILD / args.opt / "lifted-ios-arm64.o"
        stats["ios_object_seconds"] = build_artifact(output, inputs, [
            *CLANG, "-target", "aarch64-ios.17.0", "-mcpu=apple_a15", *options,
            "-ffreestanding", "-c", SOURCE, "-o", "{output}",
        ])
    elif args.target == "arm64":
        cpu = ["-mcpu=apple_a15"] if args.cpu else []
        directory = BUILD / f"{args.opt}{'-thin' if args.thin_lto else ''}"
        output = directory / f"arm64-{args.cpu or 'generic'}.elf"
        stats["arm64_seconds"] = build_artifact(output, inputs, [
            *CLANG, "-target", "aarch64-linux-musl", *cpu, *options, "-ffreestanding",
            "-fno-sanitize=all", "-fno-stack-protector", "-fno-unwind-tables",
            "-fno-asynchronous-unwind-tables",
            "-nostdlib", "-static", "-fno-pic", "-Wl,-e,pocket_execute", SOURCE,
            "-o", "{output}",
        ])
        bridge_mock = ROOT / "fixtures" / "dxmt_bridge_mock.c"
        stats["arm64_bridge_seconds"] = build_artifact(
            directory / f"arm64-bridge-{args.cpu or 'generic'}.elf",
            [DXMT_SOURCE, bridge_mock, RUNTIME / "pocket_runtime.h"],
            [
                *CLANG, "-target", "aarch64-linux-musl", *cpu, *options,
                "-DPOCKET_FREESTANDING", "-ffreestanding", "-fno-sanitize=all", "-fno-stack-protector",
                "-nostdlib", "-static", "-fno-pic", "-Wl,-e,pocket_bridge_selftest",
                DXMT_SOURCE, bridge_mock, "-o", "{output}",
            ],
        )
    else:
        target = ["-target", "x86_64-windows-msvc"] if WINDOWS and X64 else []
        output = host_library(args.opt, args.thin_lto)
        probe = RUNTIME / "pocket_probe.c"
        stats["host_seconds"] = build_artifact(output, [*inputs, probe, RUNTIME / "pocket_probe.h"], [
            *CLANG, *target, *options, "-DPOCKET_SHARED", "-shared", SOURCE, probe, "-o", "{output}",
        ])
        if X64 and WINDOWS:
            stats["oracle_seconds"] = build_artifact(oracle_library(), [guest_object], [
                *ZIG, "lld-link", "/dll", "/noentry", "/nodefaultlib", "/timestamp:0",
                "/export:pocket_guest", "/noimplib", "/out:{output}", guest_object,
            ])
        if X64 and not WINDOWS:
            wrapper = ROOT / "fixtures" / "oracle.c"
            assembly = fixture_for_host()
            stats["oracle_seconds"] = build_artifact(oracle_library(), [assembly, wrapper], [
                *CLANG, "-shared", "-fPIC", assembly, wrapper, "-o", "{output}",
            ])
    stats["output_bytes"] = output.stat().st_size
    print(json.dumps(stats))


def fixture_for_host():
    if not MAC:
        return FIXTURE
    assembly = BUILD / "guest-macho.S"
    build_artifact(
        assembly, [FIXTURE],
        generate=lambda: FIXTURE.read_text(encoding="ascii").replace("pocket_guest", "_pocket_guest"),
    )
    return assembly


def host_library(opt, thin_lto):
    return BUILD / f"{opt}{'-thin' if thin_lto else ''}" / ("lifted" + SHARED_EXTENSION)


def oracle_library():
    return BUILD / ("oracle" + SHARED_EXTENSION)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", choices=("prepare", "host", "arm64", "ios-object"), default="host", nargs="?")
    parser.add_argument("--opt", default="O2", choices=OPT_LEVELS)
    parser.add_argument("--thin-lto", action="store_true")
    parser.add_argument("--cpu", choices=("apple-a15",))
    args = parser.parse_args()
    if args.cpu and args.target != "arm64":
        parser.error("--cpu requires the arm64 target")
    if args.thin_lto and args.target not in ("host", "arm64"):
        parser.error("--thin-lto requires a linked host or arm64 build")
    try:
        build(args)
    except (ValueError, RuntimeError, OSError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"build failed: {exc}\n")


if __name__ == "__main__":
    main()
