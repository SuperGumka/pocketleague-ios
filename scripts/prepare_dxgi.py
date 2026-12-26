"""Prepare the linked original presentation guest and its PE identity."""

import hashlib

from PocketRecompiler.lift import lift
from PocketRecompiler.pe import Image
from scripts.build import BUILD, CLANG, ROOT, ZIG, build_artifact


def prepare():
    source = ROOT / "fixtures" / "dxgi_guest.S"
    obj = BUILD / "dxgi-guest.obj"
    pe = BUILD / "dxgi-guest.exe"
    c = BUILD / "dxgi-guest.c"
    build_artifact(obj, [source], [
        *CLANG, "-target", "x86_64-windows-msvc", "-c", source, "-o", "{output}",
    ])
    build_artifact(pe, [obj], [
        *ZIG, "lld-link", "/entry:pocket_dxgi_guest", "/subsystem:console", "/fixed",
        "/nodefaultlib", "/timestamp:0", "/out:{output}", obj,
    ])
    raw = pe.read_bytes()
    image = Image(raw)
    identity = hashlib.sha256(raw).hexdigest()

    def generate():
        stub = image.entry + 22
        if image.at_rva(image.entry + 16, 7) != bytes.fromhex("e8 01 00 00 00 c3 c3"):
            raise ValueError("unexpected presentation bridge call or RET stub")
        generated = lift(image, bridge_rvas={stub}, bridge_symbol="pocket_dxgi_bridge",
                         entry_symbol="pocket_execute_dxgi")
        return generated + f'\nconst char pocket_dxgi_identity[] = "{identity}";\n'

    build_artifact(c, [pe, ROOT / "scripts" / "prepare_dxgi.py",
                       ROOT / "PocketRecompiler" / "lift.py", ROOT / "PocketRecompiler" / "pe.py"],
                   generate=generate)
    return identity


if __name__ == "__main__":
    print(prepare())
