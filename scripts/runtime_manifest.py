"""Write configuration for a bundle of already-linked compact Windows guests."""

import argparse
import hashlib
import json
from pathlib import Path
import re

from PocketRecompiler.pe import Image
from scripts.evaluate_pe_runtime import COMPACT_LAYOUT


def build_manifest(directory, table_path, primary, linked_images):
    table = table_path.read_text(encoding="utf-8")
    arena = 1 << COMPACT_LAYOUT["kPocketArenaBits"]
    images, ranges = {}, []
    for spec in linked_images:
        name, sep, address = spec.partition("=")
        if not sep or not re.fullmatch(r"[a-z0-9_-]+\.(?:exe|dll)", name) or name in images:
            raise ValueError(f"invalid or repeated bundle image {name}")
        base = int(address, 0)
        data = (directory / name).read_bytes()
        image = Image(data)
        if not base or base & 0xFFFF or base + image.image_size > arena:
            raise ValueError(f"invalid compact mapping for {name}")
        if any(low < base + image.image_size and base < high for low, high in ranges):
            raise ValueError(f"overlapping compact mapping for {name}")
        ranges.append((base, base + image.image_size))
        if image.entry and not re.search(rf"0x{base + image.entry:08x}u, &gen::f_[0-9a-f]+", table, re.IGNORECASE):
            raise ValueError(f"missing linked entry for {name}")
        images[name] = dict(file=name, guest_base=base, sha256=hashlib.sha256(data).hexdigest(),
                            imports=sorted({item.lower() for item in image.module_names()}))
    if primary not in images or not primary.endswith(".exe") or any(
            name != primary and not name.endswith(".dll") for name in images):
        raise ValueError("a compact bundle requires one configured main EXE")
    return dict(schema_version=1, app_id="pocketleague-fixture", profile="x86_64-static-compact",
                guest_arena_bytes=arena, exe=images[primary],
                modules=[value for key, value in images.items() if key != primary],
                filesystem={"guest_install": "C:\\PocketFixture", "host_install": "bundle_resources"},
                services={"graphics": "disabled", "audio": "disabled", "controller": "disabled"})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("table", type=Path)
    parser.add_argument("--main", required=True)
    parser.add_argument("--image", action="append", required=True)
    args = parser.parse_args()
    result = build_manifest(args.bundle, args.table, args.main, args.image)
    (args.bundle / "runtime-manifest.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
