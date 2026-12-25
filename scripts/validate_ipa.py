"""Check a locally signed iPhone IPA before installation."""

import argparse
import plistlib
from pathlib import Path
import struct
import zipfile


def validate(path, bundle):
    with zipfile.ZipFile(path) as archive:
        names = set(archive.namelist())
        prefix = "Payload/PocketLeague.app/"
        required = {prefix + item for item in ("Info.plist", "PocketLeague", "embedded.mobileprovision", "_CodeSignature/CodeResources")}
        missing = required - names
        if missing:
            raise ValueError("IPA is missing " + ", ".join(sorted(missing)))
        info = plistlib.loads(archive.read(prefix + "Info.plist"))
        if info.get("CFBundleIdentifier") != bundle:
            raise ValueError("bundle ID differs from the requested ID")
        if info.get("CFBundleExecutable") != "PocketLeague":
            raise ValueError("unexpected bundle executable")
        if "iPhoneOS" not in info.get("CFBundleSupportedPlatforms", []):
            raise ValueError("bundle does not target iPhoneOS")
        binary = archive.read(prefix + "PocketLeague")
        if len(binary) < 32 or struct.unpack_from("<II", binary) != (0xFEEDFACF, 0x0100000C):
            raise ValueError("executable is not ARM64 Mach-O")
        return {"bundle": bundle, "ipa_bytes": path.stat().st_size, "executable_bytes": len(binary)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ipa", type=Path)
    parser.add_argument("--bundle", required=True)
    args = parser.parse_args()
    try:
        print(validate(args.ipa, args.bundle))
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        parser.exit(1, f"Invalid IPA: {exc}\n")


if __name__ == "__main__":
    main()
