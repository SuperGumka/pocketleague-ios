"""Compare the original RIP-relative PE fixture on Windows x64 and emulated ARM64."""

import os
import hashlib
import subprocess

from PocketRecompiler.abi_fixture import lift_abi_fixture
from PocketRecompiler.pe import Image
from PocketRecompiler.rip_fixture import verify_rip_fixture
from scripts.build import BUILD, CLANG, ROOT, WINDOWS, X64, ZIG, build_artifact


def main():
    os.environ.setdefault("ZIG_GLOBAL_CACHE_DIR", os.fspath(ROOT / "out" / "zig-cache"))
    os.environ.setdefault("ZIG_LOCAL_CACHE_DIR", os.fspath(ROOT / "out" / "zig-local"))
    for form in ("rip", "base"):
        check(form)


def prepare(form, directory, *, linked=False):
    if form not in ("rip", "base"):
        raise ValueError(f"unknown indirect fixture form: {form}")
    fixtures = ROOT / "fixtures"
    guest, table = (fixtures / n for n in ("abi_guest.S", "rip_dispatch_table.S"))
    profile = ["-DPOCKET_RIP_DISPATCH"]
    if form == "base":
        profile.append("-DPOCKET_BASE_DISPATCH")
    objects = [directory / "guest.obj", directory / "table.obj"]
    for source, obj in zip((guest, table), objects):
        build_artifact(obj, [source], [
            *CLANG, "-target", "x86_64-windows-msvc", *profile, "-c", source, "-o", "{output}",
        ])
    pe = directory / "guest.exe"
    build_artifact(pe, objects, [
        *ZIG, "lld-link", "/entry:pocket_abi_entry", "/subsystem:console", "/dynamicbase",
        "/fixed:no", "/nodefaultlib", "/timestamp:0", "/out:{output}", *objects,
    ])
    pe_bytes = pe.read_bytes()
    proof = verify_rip_fixture(Image(pe_bytes))
    identity = hashlib.sha256(pe_bytes).hexdigest()
    lifted = directory / ("linked.c" if linked else "lifted.c")
    recompiler = ROOT / "PocketRecompiler"
    prefix = f"pocket_indirect_{form}"

    def generate():
        symbol = f"{prefix}_entry" if linked else "pocket_abi_lifted"
        c = lift_abi_fixture(proof.code, proof.callback_rva, scaled=True, rip_fixture=proof,
                             entry_symbol=symbol)
        if linked:
            c += (f'const char {prefix}_identity[] = "{identity}";\n'
                  f"const uint32_t {prefix}_target = {proof.callback_rva};\n")
        return c

    build_artifact(lifted, [pe, recompiler / "abi_fixture.py", recompiler / "rip_fixture.py",
                           recompiler / "loader.py", recompiler / "pe.py",
                           ROOT / "scripts" / "check_rip_dispatch.py"], generate=generate)
    return lifted, identity, profile


def check(form):
    from scripts.check_arm64 import check_bridge

    directory = BUILD / "rip-dispatch" / form
    lifted, _, profile = prepare(form, directory)
    fixtures = ROOT / "fixtures"
    guest, table, oracle = (fixtures / n for n in ("abi_guest.S", "rip_dispatch_table.S", "abi_oracle.c"))
    header = fixtures / "abi_fixture.h"

    for opt in ("O0", "O2"):
        compiler = [*CLANG, f"-{opt}", "-fno-sanitize=all", "-I", fixtures, *profile]
        if WINDOWS and X64:
            native = directory / f"{opt}.exe"
            build_artifact(native, [guest, table, lifted, oracle, header], [
                *compiler, "-DPOCKET_NATIVE_REFERENCE", guest, table, lifted, oracle, "-o", "{output}",
            ])
            result = subprocess.run([native], check=False)
            if result.returncode:
                raise RuntimeError(f"{opt} native RIP fixture failed at case {result.returncode}")
            print(f"{form} {opt} Windows x64 original and lifted fixtures passed (324, -64)", flush=True)
        else:
            print("Native RIP fixture comparison requires Windows x64")
        arm = directory / f"{opt}.elf"
        build_artifact(arm, [lifted, oracle, header], [
            *compiler, "-target", "aarch64-linux-musl", "-mcpu=apple_a15", "-ffreestanding",
            "-fno-stack-protector", "-nostdlib", "-static", "-fno-pic", "-Wl,-e,pocket_abi_selftest",
            lifted, oracle, "-o", "{output}",
        ])
        print(f"{form} {opt} A15-targeted fixture:", flush=True)
        check_bridge(arm)


if __name__ == "__main__":
    main()
