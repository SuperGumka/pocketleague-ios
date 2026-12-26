"""Prepare and verify the build-time iOS AOT fixture."""

import argparse
import hashlib
import os
from pathlib import Path
import struct
import subprocess

from scripts.build import BUILD, ROOT
from scripts.check_abi import prepare_fixture
from scripts.check_rip_dispatch import prepare as prepare_indirect


SYMBOLS = {"_pocket_abi_lifted", "_pocket_signed_aot_identity"}


def verify_header(path, kind):
    with Path(path).open("rb") as file:
        header = file.read(32)
    if len(header) != 32:
        raise ValueError(f"{path}: truncated Mach-O header")
    magic, cpu, _, filetype = struct.unpack_from("<4I", header)
    if (magic, cpu, filetype) != (0xfeedfacf, 0x0100000c, kind):
        raise ValueError(f"{path}: expected ARM64 Mach-O file type {kind}")


def verify_symbols(output, required=SYMBOLS):
    defined = {line.split()[-1] for line in output.splitlines() if line.split()}
    missing = set(required) - defined
    if missing:
        raise ValueError("missing defined AOT symbols: " + ", ".join(sorted(missing)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("prepare")
    indirect = commands.add_parser("prepare-indirect")
    indirect.add_argument("form", choices=("rip", "base"))
    verify = commands.add_parser("verify")
    verify.add_argument("kind", choices=("object", "executable"))
    verify.add_argument("path", type=Path)
    verify.add_argument("--symbol", action="append")
    args = parser.parse_args()
    try:
        if args.command in ("prepare", "prepare-indirect"):
            os.environ.setdefault("ZIG_GLOBAL_CACHE_DIR", os.fspath(ROOT / "out" / "zig-cache"))
            os.environ.setdefault("ZIG_LOCAL_CACHE_DIR", os.fspath(ROOT / "out" / "zig-local"))
            if args.command == "prepare":
                pe, _ = prepare_fixture(BUILD / "signed-ios", signed_identity=True)
                print(hashlib.sha256(pe.read_bytes()).hexdigest())
            else:
                _, identity, _ = prepare_indirect(args.form, BUILD / "indirect-ios" / args.form, linked=True)
                print(identity)
        else:
            verify_header(args.path, 1 if args.kind == "object" else 2)
            result = subprocess.run(["xcrun", "nm", "-gU", args.path],
                                    text=True, capture_output=True, check=True)
            verify_symbols(result.stdout, args.symbol or SYMBOLS)
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Signed AOT fixture: {exc}\n")


if __name__ == "__main__":
    main()
