"""Lift an original peripheral fixture and compare the linked runtime on host and ARM64."""

import argparse
import hashlib
import subprocess

from PocketRecompiler.lift import lift
from PocketRecompiler.pe import Image
from scripts.build import BUILD, CLANG, ROOT, X64, ZIG, build_artifact


def prepare():
    output = BUILD / "peripheral"
    assembly = ROOT / "fixtures" / "peripheral_guest.S"
    obj, pe, source = (output / name for name in ("guest.obj", "guest.exe", "guest.c"))
    build_artifact(obj, [assembly], [
        *CLANG, "-target", "x86_64-windows-msvc", "-c", assembly, "-o", "{output}",
    ])
    build_artifact(pe, [obj], [
        *ZIG, "lld-link", "/entry:pocket_peripheral_guest", "/subsystem:console",
        "/fixed", "/nodefaultlib", "/timestamp:0", "/out:{output}", obj,
    ])
    raw = pe.read_bytes()
    image = Image(raw)
    if image.at_rva(image.entry + 17, 7) != bytes.fromhex("e8 01 00 00 00 c3 c3"):
        raise ValueError("unexpected peripheral bridge call or stub")
    identity = hashlib.sha256(raw).hexdigest()

    def generate():
        return lift(image, {image.entry + 23}, bridge_symbol="pocket_peripheral_bridge",
                    entry_symbol="pocket_peripheral_execute") + (
            f'\nconst char pocket_peripheral_identity[] = "{identity}";\n'
        )

    build_artifact(source, [pe, ROOT / "scripts/check_peripheral.py",
                            ROOT / "PocketRecompiler/lift.py", ROOT / "PocketRecompiler/pe.py"],
                   generate=generate)
    return source, identity


def check(source):
    from scripts.check_arm64 import check_bridge

    runtime = ROOT / "PocketRuntime"
    sources = [source, runtime / "peripheral.c", ROOT / "fixtures/peripheral_test.c"]
    dependencies = [*sources, runtime / "peripheral.h", runtime / "pocket_runtime.h"]
    for optimization in ("O0", "O2"):
        compiler = [*CLANG, f"-{optimization}", "-I", runtime, "-fno-sanitize=all", *sources]
        if X64:
            host = source.with_name(f"host-{optimization}.exe")
            build_artifact(host, dependencies, [
                *compiler, "-DPOCKET_PERIPHERAL_MAIN=1", "-o", "{output}",
            ])
            subprocess.run([host], check=True)
            print(f"Native x64 {optimization} peripheral checks passed", flush=True)
        arm = source.with_name(f"arm-{optimization}.elf")
        build_artifact(arm, dependencies, [
            *compiler, "-target", "aarch64-linux-musl", "-mcpu=apple_a15", "-ffreestanding",
            "-fno-stack-protector", "-nostdlib", "-static", "-fno-pic",
            "-Wl,-e,pocket_peripheral_selftest", "-o", "{output}",
        ])
        check_bridge(arm, instruction_limit=5_000_000)
        print(f"A15-targeted ARM64 {optimization} peripheral checks passed", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare", action="store_true")
    args = parser.parse_args()
    source, identity = prepare()
    if args.prepare:
        print(source.as_posix())
    else:
        print(f"Fixture: {identity}", flush=True)
        check(source)
