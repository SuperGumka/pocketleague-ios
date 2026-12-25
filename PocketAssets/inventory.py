"""Inventory authorized local assets without changing the source directory."""

import argparse
import hashlib
import json
import os
from pathlib import Path


def describe(path):
    with path.open("rb") as source:
        before = os.fstat(source.fileno())
        digest = hashlib.file_digest(source, "sha256").hexdigest()
        after = os.fstat(source.fileno())
        if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
            raise OSError("a source file changed during inventory")
    return {"size": after.st_size, "sha256": digest}


def inventory(root):
    def raise_error(error):
        raise error

    for folder, directories, files in os.walk(root, onerror=raise_error, followlinks=False):
        current = Path(folder)
        directories[:] = sorted(
            name for name in directories
            if not ((current / name).is_junction() or (current / name).is_symlink())
        )
        for name in sorted(files):
            path = current / name
            if not path.is_symlink() and path.is_file():
                yield {"path": path.relative_to(root).as_posix(), **describe(path)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    output = args.output.resolve()
    if not root.is_dir():
        parser.error("input must be a directory")
    if output.is_relative_to(root):
        parser.error("write the inventory outside the source directory")
    try:
        # Complete the inventory before publishing a manifest.
        document = {"version": 1, "files": list(inventory(root))}
        with args.output.open("x", encoding="utf-8", newline="\n") as destination:
            json.dump(document, destination, indent=2, ensure_ascii=False)
            destination.write("\n")
    except OSError as exc:
        parser.exit(1, f"Inventory failed: {exc}\n")


if __name__ == "__main__":
    main()
