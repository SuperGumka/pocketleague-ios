import argparse
import json
import mmap
from pathlib import Path

from .pe import Image


def main():
    parser = argparse.ArgumentParser(description="Inspect local PE files or lift a synthetic guest.")
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("inspect", "lift"):
        commands.add_parser(command).add_argument("input", type=Path)
    commands.choices["lift"].add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.command == "lift" and args.input.resolve() == args.output.resolve():
        parser.error("input and output must use different paths")
    try:
        with args.input.open("rb") as source, mmap.mmap(source.fileno(), 0, access=mmap.ACCESS_READ) as data:
            image = Image(data)
            if args.command == "inspect":
                print(json.dumps(image.report(), indent=2))
                return
            from .lift import lift
            output = lift(image)
        with args.output.open("x", encoding="utf-8", newline="\n") as destination:
            destination.write(output)
    except (ValueError, OSError) as exc:
        parser.exit(1, f"PocketRecompiler: {exc}\n")


if __name__ == "__main__":
    main()
