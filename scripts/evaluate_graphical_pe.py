"""Build the original WARP scene and lift the exact native-reference executable."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile

from PocketRecompiler.pe import Image
from scripts.build import ROOT, ZIG, build_artifact
from scripts.evaluate_pe_runtime import COMPACT_BASES, emit, lift_findings, verify_tls_dispatch


SOURCE = ROOT / "experiments" / "pe_runtime"
DATA = ("scene.mesh", "scene.indices", "scene.rgba", "scene.pcm", "scene.cfg", "scene.vs.dxbc", "scene.ps.dxbc")
STREAM = "scene.stream"


def stream_identity(path):
    with path.open("rb") as asset:
        return hashlib.file_digest(asset, "sha256").hexdigest()


def build_assets(out):
    vertices, indices = bytearray(), bytearray()
    faces = (
        ((0, 0, -1), (-1, 0, 0), (0, 1, 0)),
        ((0, 0, 1), (1, 0, 0), (0, 1, 0)),
        ((-1, 0, 0), (0, 0, 1), (0, 1, 0)),
        ((1, 0, 0), (0, 0, -1), (0, 1, 0)),
        ((0, 1, 0), (1, 0, 0), (0, 0, -1)),
        ((0, -1, 0), (1, 0, 0), (0, 0, 1)),
    )
    for face, (normal, across, up) in enumerate(faces):
        for u, v in ((0, 0), (1, 0), (1, 1), (0, 1)):
            xyz = [0.72 * (n + (2 * u - 1) * a + (2 * v - 1) * b)
                   for n, a, b in zip(normal, across, up)]
            vertices.extend(struct.pack("<8f", *xyz, *normal, u, v))
        indices.extend(struct.pack("<6H", *(4 * face + i for i in (0, 1, 2, 0, 2, 3))))
    (out / DATA[0]).write_bytes(vertices)
    (out / DATA[1]).write_bytes(indices)
    texture = bytearray()
    for y in range(16):
        for x in range(16):
            texture.extend((224, 233, 239, 255) if (x // 4 + y // 4) % 2 else (99, 114, 139, 255))
    (out / DATA[2]).write_bytes(texture)
    # A short decaying percussion click for controller feedback.
    state = 0xD4A57A41
    pcm = bytearray()
    for sample in range(1600):
        state = (1664525 * state + 1013904223) & 0xFFFFFFFF
        noise = (state >> 16) - 32768
        pcm.extend(struct.pack("<h", noise * min(sample, 80) * (1600 - sample) // (80 * 6400)))
    (out / DATA[3]).write_bytes(pcm)
    (out / DATA[4]).write_bytes(struct.pack("<f", 0.045))
    pattern = (b"PocketLeague original streaming fixture\x00" * 2048)[:65536 - 8]
    with (out / STREAM).open("wb") as stream:
        for chunk in range(512):
            stream.write(struct.pack("<I", chunk))
            stream.write(pattern)
            stream.write(struct.pack("<I", chunk ^ 0xFFFFFFFF))


def compile_shaders(out):
    kits = Path(os.environ["ProgramFiles(x86)"]) / "Windows Kits" / "10" / "bin"
    compilers = sorted(kits.glob("*/x64/fxc.exe"), reverse=True)
    if not compilers:
        raise ValueError("the Windows SDK's x64 fxc.exe is required")
    for stage in ("vs", "ps"):
        path = out / f"scene.{stage}.dxbc"
        subprocess.run([compilers[0], "/nologo", "/O3", "/T", f"{stage}_5_0", "/E", stage,
                        "/Fo", path, SOURCE / "scene.hlsl"], check=True, timeout=30)
        shader = path.read_bytes()
        if not shader.startswith(b"DXBC") or len(shader) > 8192:
            raise ValueError(f"{stage} shader does not fit the fixture's DXBC buffer")
        path.write_bytes(shader.ljust(8192, b"\0"))
    return compilers[0].parents[1].name


def identities(out):
    return {name: hashlib.sha256((out / name).read_bytes()).hexdigest() for name in ("fixture.exe", *DATA)}


def verify_missing_texture(reference, runner=None):
    with tempfile.TemporaryDirectory(prefix="scene-missing-", dir=reference.parent) as directory:
        work = Path(directory)
        for name in ("fixture.exe", *DATA):
            if name != "scene.rgba":
                shutil.copyfile(reference / name, work / name)
        exe = work / "fixture.exe"
        command = [runner, exe] if runner else [exe, "--reference"]
        process = subprocess.run(command, cwd=work, capture_output=True, text=True, timeout=30)
        if (process.returncode != 1 or "read assets failed" not in process.stderr
                or "PL_SCENE_ASSETS" in process.stdout):
            raise ValueError(f"the missing texture did not stop asset loading: {process.stderr}")


def windows(out):
    out.mkdir(parents=True, exist_ok=True)
    build_assets(out)
    sdk = compile_shaders(out)
    source = SOURCE / "fixture_scene.cpp"
    exe = out / "fixture.exe"
    build_artifact(exe, [source, source.with_name("scene_dxmt_layout.h")], [*ZIG, "c++", "-target", "x86_64-windows-gnu", "-O2",
                                  source, "-ld3d11", "-ldxgi", "-luser32", "-lxinput9_1_0", "-lwinmm",
                                  "-o", "{output}"])
    process = subprocess.run([exe, "--reference"], cwd=out, check=True, capture_output=True, text=True, timeout=60)
    asset_line, result_line = process.stdout.splitlines()
    reference = json.loads(result_line)
    if (reference["frames"] != 12 or reference["draws"] != 24 or reference["worker_exit"] != 0
            or not reference["camera_moved"] or reference["scene_pixel_bgra"] == reference["background_bgra"]
            or reference["present_ok"] + reference["present_occluded"] != 12
            or asset_line != f"PL_SCENE_ASSETS {reference['asset_checksum']}"):
        raise ValueError("the WARP reference is missing required scene evidence")
    verify_missing_texture(out)
    stream_result = subprocess.run([exe, "--stream-check"], cwd=out, check=True, capture_output=True, text=True, timeout=30)
    stream = json.loads(stream_result.stdout)
    if stream != {"reads": 16, "bytes": 1048576, "large_seek": True, "missing_file_rejected": True}:
        raise ValueError("Windows streaming reference did not verify all checks")
    result = {"schema_version": 1, "windows_sdk": sdk, "sha256": identities(out),
              "windows_reference": reference, "missing_texture_rejected": True,
              "stream_sha256": stream_identity(out / STREAM), "windows_stream_reference": stream}
    (out / "reference.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def offline(reference, out, lifter, source):
    expected = json.loads((reference / "reference.json").read_text(encoding="utf-8"))
    if expected["sha256"] != identities(reference) or expected["stream_sha256"] != stream_identity(reference / STREAM):
        raise ValueError("the graphical fixture differs from the native reference")
    exe = reference / "fixture.exe"
    out.mkdir(parents=True, exist_ok=True)
    generated = out / "generated"
    emit("x86recomp", exe, generated, lifter, source, compact=True, whole_image=True)
    table = generated / "table.cpp"
    base = COMPACT_BASES[exe.name]
    entry = base + Image(exe.read_bytes()).entry
    if f"{{0x{entry:08X}u, &gen::f_{entry:08X}}}" not in table.read_text(encoding="utf-8"):
        raise ValueError("the original graphical PE entry was not emitted")
    result = {"sha256": expected["sha256"], "entry_va": entry, "windows_reference": expected["windows_reference"],
              "tls_dispatch_targets": verify_tls_dispatch(table, [exe], bases=COMPACT_BASES),
              "lift": lift_findings(generated / "lift_report.txt")}
    (out / "offline.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def run_lifted(reference, out, runner):
    expected = json.loads((reference / "reference.json").read_text(encoding="utf-8"))
    if identities(reference) != expected["sha256"]:
        raise ValueError("the graphical fixture differs from the native reference")
    process = subprocess.run([runner, reference / "fixture.exe"], cwd=reference, capture_output=True,
                             text=True, timeout=30)
    out.mkdir(parents=True, exist_ok=True)
    (out / "guest.stdout").write_text(process.stdout, encoding="utf-8")
    (out / "guest.trace").write_text(process.stderr, encoding="utf-8")
    lines = process.stdout.splitlines()
    asset_line = f"PL_SCENE_ASSETS {expected['windows_reference']['asset_checksum']}"
    if process.returncode == 0:
        if len(lines) != 2 or lines[0] != asset_line:
            raise ValueError("the graphical guest did not report the expected scene output")
        observed = json.loads(lines[1])
        windows = expected["windows_reference"]
        counters = {"present_ok", "present_occluded"}
        if ({k: v for k, v in observed.items() if k not in counters}
                != {k: v for k, v in windows.items() if k not in counters}
                or observed["present_ok"] + observed["present_occluded"] != observed["frames"]):
            raise ValueError("the graphical guest result differs from the Windows reference")
        status = "passed"
        blocker = None
    else:
        error = re.search(r"^FATAL: ([^\r\n]+)", process.stderr, re.MULTILINE)
        if process.returncode != 3 or not error:
            raise ValueError(f"unclassified graphical runtime failure ({process.returncode})")
        status, blocker = "blocked", error[1]
    verify_missing_texture(reference, runner)
    stream = subprocess.run([runner, reference / "fixture.exe", "--stream-check"], cwd=reference,
                            capture_output=True, text=True, timeout=30)
    (out / "stream.trace").write_text(stream.stderr, encoding="utf-8")
    if stream.returncode:
        raise ValueError(f"linked streaming diagnostic exited {stream.returncode}:\n{stream.stderr[:3000]}")
    if json.loads(stream.stdout) != expected["windows_stream_reference"]:
        raise ValueError("linked streaming and memory checks differ from the Windows reference")
    device_requests = [line.split()[2:] for line in process.stderr.splitlines()
                       if line.startswith("PL_D3D11 request ")]
    if device_requests != [["640", "360", "87", "2", "5"]]:
        raise ValueError(f"unexpected Win64 D3D11 device request: {device_requests}")
    return {"sha256": expected["sha256"], "status": status, "runtime_error": blocker,
            "original_entry_executed": "PL_ENTRY " in process.stderr,
            "asset_checksum_verified": asset_line in lines,
            "missing_texture_rejected": True,
            "d3d11_request_verified": True,
            "streaming_and_memory_verified": True,
            "guest_window_created": "PL_WINDOW created " in process.stderr}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--reference", type=Path)
    parser.add_argument("--lifter", type=Path)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--runner", type=Path)
    args = parser.parse_args()
    if args.runner:
        if not args.reference:
            parser.error("--runner requires --reference")
        result = run_lifted(args.reference.resolve(), args.out.resolve(), args.runner.resolve())
        (args.out / "guest.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        for gate in ("original_entry_executed", "asset_checksum_verified", "guest_window_created"):
            if not result[gate]:
                raise ValueError(f"the linked graphical guest failed {gate}")
    elif args.reference:
        if not args.lifter or not args.source:
            parser.error("--reference requires --lifter and --source")
        result = offline(args.reference.resolve(), args.out.resolve(), args.lifter.resolve(), args.source.resolve())
    else:
        result = windows(args.out.resolve())
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
