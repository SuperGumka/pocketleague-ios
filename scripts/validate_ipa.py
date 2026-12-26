"""Validate the structure and device target of an iPhone IPA."""

import argparse
import plistlib
from pathlib import Path
import struct
import zipfile


def deployment_target(binary):
    if len(binary) < 32:
        raise ValueError("truncated executable header")
    magic, cpu, _, filetype, count, size, _, _ = struct.unpack_from("<8I", binary)
    if (magic, cpu, filetype) != (0xFEEDFACF, 0x0100000C, 2):
        raise ValueError("expected an ARM64 Mach-O executable")

    offset = 32
    limit = offset + size
    if limit > len(binary):
        raise ValueError("truncated Mach-O load commands")
    for _ in range(count):
        if offset + 8 > limit:
            break
        command, length = struct.unpack_from("<II", binary, offset)
        if length < 8 or offset + length > limit:
            break
        if command == 0x32 and length >= 24:  # LC_BUILD_VERSION
            platform, minimum = struct.unpack_from("<II", binary, offset + 8)
            if platform != 2:
                raise ValueError("Mach-O executable does not target a physical iPhone")
            return (minimum >> 16, (minimum >> 8) & 255, minimum & 255)
        offset += length
    raise ValueError("missing or malformed Mach-O build version")


def validate(path, bundle, *, for_sideloading=False):
    with zipfile.ZipFile(path) as archive:
        names = set(archive.namelist())
        prefix = "Payload/PocketLeague.app/"
        required = {prefix + "Info.plist", prefix + "PocketLeague"}
        signing_files = {prefix + "embedded.mobileprovision", prefix + "_CodeSignature/CodeResources"}
        if for_sideloading:
            if names & signing_files:
                raise ValueError("IPA prepared for sideloading contains signing material")
        else:
            required.update(signing_files)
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
        target = deployment_target(binary)
        declared = tuple(int(part) for part in info.get("MinimumOSVersion", "").split("."))
        if declared + (0,) * (3 - len(declared)) != target:
            raise ValueError("bundle and executable deployment targets differ")
        return {
            "bundle": bundle,
            "minimum_ios": ".".join(map(str, target)),
            "ipa_bytes": path.stat().st_size,
            "executable_bytes": len(binary),
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ipa", type=Path)
    parser.add_argument("--bundle", required=True)
    parser.add_argument("--for-sideloading", action="store_true")
    args = parser.parse_args()
    try:
        print(validate(args.ipa, args.bundle, for_sideloading=args.for_sideloading))
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        parser.exit(1, f"Invalid IPA: {exc}\n")


if __name__ == "__main__":
    main()
