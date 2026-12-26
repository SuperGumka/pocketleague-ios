"""Build and compare the ABI fixture on native x86-64 and emulated ARM64."""

import argparse
import hashlib
import os
import subprocess
import sys

from PocketRecompiler.abi_fixture import lift_abi_fixture
from PocketRecompiler.pe import Image
from scripts.build import BUILD, CLANG, ROOT, WINDOWS, X64, ZIG, build_artifact


FIXTURES = ROOT / "fixtures"


def prepare_fixture(directory, *, signed_identity=False):
    source = FIXTURES / "abi_guest.S"
    object_file = directory / "guest.obj"
    pe = directory / "guest.exe"
    lifted = directory / ("signed.c" if signed_identity else "lifted.c")

    build_artifact(object_file, [source], [
        *CLANG, "-target", "x86_64-windows-msvc", "-c", source, "-o", "{output}",
    ])
    build_artifact(pe, [object_file], [
        *ZIG, "lld-link", "/entry:pocket_abi_entry", "/subsystem:console", "/fixed",
        "/nodefaultlib", "/timestamp:0", "/out:{output}", object_file,
    ])
    pe_bytes = pe.read_bytes()
    image = Image(pe_bytes)
    base, code = image.synthetic_code()
    identity = hashlib.sha256(pe_bytes).hexdigest()
    build_artifact(
        lifted, [pe, ROOT / "PocketRecompiler" / "abi_fixture.py", ROOT / "PocketRecompiler" / "pe.py",
                 ROOT / "scripts" / "check_abi.py"],
        generate=lambda: lift_abi_fixture(image, base + len(code) - 1)
        + (f'const char pocket_signed_aot_identity[] = "{identity}";\n' if signed_identity else ""),
    )
    return pe, lifted


def build_and_check(opt):
    from scripts.check_arm64 import check_bridge

    source = FIXTURES / "abi_guest.S"
    oracle = FIXTURES / "abi_oracle.c"
    header = FIXTURES / "abi_fixture.h"
    directory = BUILD / "abi" / opt
    _, lifted = prepare_fixture(directory)
    compiler = [*CLANG, f"-{opt}", "-Wall", "-Wextra", "-Werror", "-fno-sanitize=all",
                "-I", FIXTURES]
    if X64:
        native = directory / ("native.exe" if WINDOWS else "native")
        # Mach-O assembler names differ from ELF/COFF names.
        native_flags = ["-Dpocket_abi_entry=_pocket_abi_entry",
                        "-Dpocket_abi_callback=_pocket_abi_callback"] if sys.platform == "darwin" else []
        native_object = directory / "native.o"
        build_artifact(native_object, [source], [
            *CLANG, "-DPOCKET_NATIVE_REFERENCE", *native_flags, "-c", source, "-o", "{output}",
        ])
        build_artifact(native, [native_object, lifted, oracle, header], [
            *compiler, "-Wno-unused-command-line-argument", "-DPOCKET_NATIVE_REFERENCE",
            native_object, lifted, oracle, "-o", "{output}",
        ])
        result = subprocess.run([native], check=False)
        if result.returncode:
            raise RuntimeError(f"{opt} x86-64 ABI check {result.returncode} failed")
        print(f"{opt} native x86-64 oracle and lifted ABI fixture passed", flush=True)
        if WINDOWS:
            unwind_source = FIXTURES / "abi_unwind_windows.c"
            unwind = directory / "unwind.exe"
            build_artifact(unwind, [unwind_source], [
                *compiler, "-Wno-unused-command-line-argument", unwind_source,
                "-lntdll", "-o", "{output}",
            ])
            subprocess.run([unwind], check=True)
            print(f"{opt} Windows RtlVirtualUnwind reference passed", flush=True)

    arm64 = directory / "arm64.elf"
    build_artifact(arm64, [lifted, oracle, header], [
        *compiler, "-target", "aarch64-linux-musl", "-mcpu=apple_a15", "-ffreestanding",
        "-fno-stack-protector", "-nostdlib", "-static", "-fno-pic", "-Wl,-e,pocket_abi_selftest",
        lifted, oracle, "-o", "{output}",
    ])
    print(f"{opt} A15-targeted ABI fixture:", flush=True)
    check_bridge(arm64)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--opt", choices=("O0", "O2"), action="append")
    args = parser.parse_args()
    os.environ.setdefault("ZIG_GLOBAL_CACHE_DIR", os.fspath(ROOT / "out" / "zig-cache"))
    os.environ.setdefault("ZIG_LOCAL_CACHE_DIR", os.fspath(ROOT / "out" / "zig-local"))
    for opt in args.opt or ("O0", "O2"):
        build_and_check(opt)


if __name__ == "__main__":
    main()
