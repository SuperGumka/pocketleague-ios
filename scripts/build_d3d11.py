"""Build and run the Windows D3D11 reference with Visual Studio Build Tools."""

import argparse
import os
from pathlib import Path
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emit-dxbc", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    installer = Path(os.environ["ProgramFiles(x86)"]) / "Microsoft Visual Studio" / "Installer"
    installation = subprocess.check_output([
        str(installer / "vswhere.exe"), "-latest", "-products", "*", "-requires",
        "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-property", "installationPath",
    ], text=True).strip()
    if not installation:
        raise SystemExit("Visual Studio C++ Build Tools and a Windows SDK are required")
    vcvars = Path(installation) / "VC" / "Auxiliary" / "Build" / "vcvars64.bat"
    build = root / "out" / "d3d11"
    build.mkdir(parents=True, exist_ok=True)
    source = root / "PocketGraphics" / "triangle_d3d11.c"
    # Keep paths out of the command text. cmd expands each quoted variable once.
    env = {**os.environ, "POCKET_VCVARS": str(vcvars), "POCKET_D3D_SOURCE": str(source)}
    command = ('call "%POCKET_VCVARS%" && cl /nologo /std:c11 /W4 /WX /O2 '
               '/Fe:triangle.exe "%POCKET_D3D_SOURCE%" d3d11.lib d3dcompiler.lib')
    subprocess.run("cmd.exe /d /v:off /c " + command, cwd=build, env=env, check=True)
    options = ["--emit-dxbc"] if args.emit_dxbc else []
    subprocess.run([str(build / "triangle.exe"), *options], cwd=build, check=True)


if __name__ == "__main__":
    main()
