"""Reproduce the Windows oracle and offline AOT backend evaluation on original fixtures."""

import argparse
from bisect import bisect_right
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile

from PocketRecompiler.lift import lift
from PocketRecompiler.pe import Image
from scripts.build import ROOT, ZIG, build_artifact


FIXTURES = ROOT / "experiments/pe_runtime"
UPSTREAM = "1c90fe3a5dad37d0cca551fc9c8ab66a106ede1e"
EXPECTED = {"constructor": 11, "dll": True, "tls_process": 1, "tls_thread": 1,
            "main_tls": 13, "worker_exit": 0, "sum": 94, "score": 47}
COMPACT_BASES = {"fixture.exe": 0x02000000, "fixture.dll": 0x04000000}
COMPACT_LAYOUT = {
    "kPocketArenaBits": 28,
    "kPocketExeBase": COMPACT_BASES["fixture.exe"],
    "kPocketDllBase": COMPACT_BASES["fixture.dll"],
    "kPocketPebBase": 0x0F800000,
    "kPocketModuleBase": 0x0FA00000,
    "kPocketThunkBase": 0x0FF00000,
}


def build_fixtures(out):
    out.mkdir(parents=True, exist_ok=True)
    target = ["-target", "x86_64-windows-gnu", "-O2"]
    leaf = out / "leaf.exe"
    obj = out / "leaf.obj"
    build_artifact(obj, [FIXTURES / "leaf.c"], [
        *ZIG, "cc", "-target", "x86_64-windows-msvc", "-O2", "-fomit-frame-pointer", "-fno-unwind-tables",
        "-fno-asynchronous-unwind-tables", "-c", FIXTURES / "leaf.c", "-o", "{output}",
    ])
    build_artifact(leaf, [obj], [
        *ZIG, "lld-link", "/entry:pocket_leaf_entry", "/subsystem:console", "/fixed",
        "/nodefaultlib", "/timestamp:0", "/out:{output}", obj,
    ])
    dll = out / "fixture.dll"
    # Keep the import library beside the DLL. Both are regenerated together.
    library = out / "fixture.lib"
    subprocess.run([
        *ZIG, "c++", *target, "-shared", str(FIXTURES / "fixture_dll.cpp"),
        str(FIXTURES / "fixture_exports.def"),
        "-Xlinker", "--out-implib", "-Xlinker", str(library), "-o", str(dll),
    ], check=True, timeout=180)
    app = out / "fixture.exe"
    build_artifact(app, [FIXTURES / "fixture_app.cpp", library], [
        *ZIG, "c++", *target, "-fno-emulated-tls", "-fms-extensions", FIXTURES / "fixture_app.cpp", library, "-lntdll", "-o", "{output}",
    ])
    return leaf, app, dll


def trace_windows_fixture(out, exe, dll, images):
    from scripts.check_x86_process import verify_trace

    tracer = out / "windows-trace.exe"
    build_artifact(tracer, [FIXTURES / "windows_trace.cpp"], [
        *ZIG, "c++", "-target", "x86_64-windows-gnu", "-O2", "-municode",
        FIXTURES / "windows_trace.cpp", "-o", "{output}",
    ])
    exe_info, dll_info = images[exe.name], images[dll.name]
    addresses = [*exe_info["tls_callback_rvas"], *dll_info["tls_callback_rvas"], dll_info["entry_rva"]]
    trace = subprocess.run([str(tracer), str(exe), *(f"{rva:x}" for rva in addresses)], cwd=out,
                           capture_output=True, text=True, timeout=30)
    (out / "windows-process.trace").write_text(trace.stderr, encoding="utf-8")
    trace.check_returncode()
    if json.loads(trace.stdout) != EXPECTED:
        raise ValueError("the traced process result differs from the native Windows oracle")
    return len(verify_trace(trace.stderr, images, require_worker=False))


def describe(path):
    raw = path.read_bytes()
    image = Image(raw)
    callbacks = tls_callback_rvas(image)
    return {
        "sha256": hashlib.sha256(raw).hexdigest(),
        "entry_rva": image.entry,
        "dll": bool(image.flags & 0x2000),
        "imports": image.module_names(),
        "delay_imports": image.module_names("delay_import"),
        "tls_callbacks": bool(callbacks),
        "tls_callback_rvas": callbacks,
    }


def executable_target(image, target):
    return any(s.flags & 0x20000000 and s.rva <= target < s.rva + s.mapped_size
               for s in image.sections)


def tls_callback_rvas(image):
    """Read the ordered PE32+ callback table as data and validate each target."""
    rva, size = image.directories.get("tls", (0, 0))
    if (rva, size) == (0, 0):
        return []
    if not rva or size < 40:
        raise ValueError("invalid PE32+ TLS directory")
    _, _, _, table, _, _ = struct.unpack("<4Q2I", image.at_rva(rva, 40))
    if not table:
        return []
    if table < image.image_base or table % 8:
        raise ValueError("invalid TLS callback table address")
    offset, available = image.backing(table - image.image_base)
    callbacks = []
    for i in range(min(65, available // 8)):
        target, = image.unpack("<Q", offset + 8 * i)
        if not target:
            return callbacks
        callback = target - image.image_base
        if not executable_target(image, callback):
            raise ValueError("TLS callback is outside file-backed executable sections")
        callbacks.append(callback)
    raise ValueError("unterminated or oversized TLS callback table")


def mingw_tls_jump_tables(image):
    """Recover the MinGW DLL TLS switch with signed offsets from its read-only table."""
    rva, size = image.directories.get("exception", (0, 0))
    if not size or size % 12:
        return
    ranges = sorted((start, end) for start, end, _ in struct.iter_unpack("<III", image.at_rva(rva, size)))
    starts = [start for start, _ in ranges]
    # cmp edx,3; ja default; mov eax,edx; lea rcx,[rip+disp32];
    # movsxd rax,[rcx+rax*4]; add rax,rcx; jmp rax.
    switch = re.compile(
        rb"\x83\xfa\x03\x0f\x87(.{4})\x89\xd0\x48\x8d\x0d(.{4})"
        rb"\x48\x63\x04\x81\x48\x01\xc8\xff\xe0", re.DOTALL
    )
    for section in image.sections:
        if not section.flags & 0x20000000:
            continue
        code = image.at_rva(section.rva, min(section.virtual_size, section.raw_size))
        for match in switch.finditer(code):
            begin = section.rva + match.start()
            branch = section.rva + match.end() - 2
            owner = bisect_right(starts, begin) - 1
            table = begin + 18 + struct.unpack("<i", match[2])[0]
            default = begin + 9 + struct.unpack("<i", match[1])[0]
            table_section = next((s for s in image.sections if s.name == ".rdata" and
                                  s.rva <= table and table + 16 <= s.rva + min(s.raw_size, s.virtual_size)), None)
            if owner < 0 or table_section is None or table_section.flags & 0x80000000:
                continue
            lower, upper = ranges[owner]
            targets = tuple(table + offset for offset in struct.unpack("<4i", image.at_rva(table, 16)))
            if all(lower <= target < upper and executable_target(image, target)
                   for target in (default, branch, *targets)):
                yield branch, tuple(dict.fromkeys(targets))


def write_symbols(directory, image):
    directory.mkdir()
    tables = ["entry\ttargets"]
    for branch, targets in mingw_tls_jump_tables(image):
        destinations = ",".join(f"{image.image_base + target:x}" for target in targets)
        tables.append(f"{image.image_base + branch:x}\t{destinations}")
    (directory / "jumptables.tsv").write_text("\n".join(tables) + "\n", encoding="ascii")
    callbacks = dict.fromkeys(tls_callback_rvas(image))
    rows = ["entry"]
    rows.extend(f"{image.image_base + callback:x}" for callback in callbacks)
    rows.extend(f"{image.image_base + target:x}" for target in c_scope_entries(image) if target not in callbacks)
    (directory / "functions.tsv").write_text("\n".join(rows) + "\n", encoding="ascii")
    rows = ["va\ttype\tordinal\tname"]
    rva, size = image.directories.get("export", (0, 0))
    if size >= 40:
        ordinal, functions, names, targets, strings, indexes = struct.unpack_from(
            "<6I", image.at_rva(rva, 40), 16
        )
        if not 0 <= functions <= 4096 or not 0 <= names <= 4096:
            raise ValueError("unsupported fixture export table size")
        named = set()
        for i in range(names):
            slot, = struct.unpack("<H", image.at_rva(indexes + 2 * i, 2))
            if slot >= functions:
                raise ValueError("fixture export ordinal out of range")
            named.add(slot)
            target, = struct.unpack("<I", image.at_rva(targets + 4 * slot, 4))
            if rva <= target < rva + size:
                continue  # The runtime resolves the forwarder. The string contains no code.
            if not executable_target(image, target):
                continue
            name_rva, = struct.unpack("<I", image.at_rva(strings + 4 * i, 4))
            off, left = image.backing(name_rva)
            name, marker, _ = image.read(off, min(left, 256)).partition(b"\0")
            if not marker or not name or not all(32 < char < 127 for char in name):
                raise ValueError("invalid fixture export name")
            rows.append(f"{image.image_base + target:x}\tfunc\t{ordinal + slot}\t{name.decode('ascii')}")
        for slot in sorted(set(range(functions)) - named):
            target, = struct.unpack("<I", image.at_rva(targets + 4 * slot, 4))
            if target and not rva <= target < rva + size and executable_target(image, target):
                rows.append(f"{image.image_base + target:x}\tfunc\t{ordinal + slot}\tordinal_{ordinal + slot}")
    (directory / "exports.tsv").write_text("\n".join(rows) + "\n", encoding="ascii")


def c_scope_entries(image):
    """Recover executable C SEH targets only for recognized language-handler imports."""
    def c_string(rva):
        off, left = image.backing(rva)
        value, end, _ = image.read(off, min(left, 256)).partition(b"\0")
        return value if end else b""

    handler_slots = set()
    imports, import_size = image.directories.get("import", (0, 0))
    for offset in range(0, import_size - 19, 20):
        lookup, _, _, name, iat = struct.unpack("<5I", image.at_rva(imports + offset, 20))
        if not name:
            break
        module = c_string(name).lower()
        if module not in {b"ntdll.dll", b"ucrtbase.dll", b"vcruntime140.dll"} and not module.startswith(b"api-ms-win-crt-"):
            continue
        _, left = image.backing(lookup or iat)
        for index in range(left // 8):
            target, = struct.unpack("<Q", image.at_rva((lookup or iat) + index * 8, 8))
            if not target:
                break
            if not target >> 63 and c_string(target + 2) == b"__C_specific_handler":
                handler_slots.add(iat + index * 8)
    if not handler_slots:
        return []

    exception, exception_size = image.directories.get("exception", (0, 0))
    entries = set()
    for offset in range(0, exception_size - 11, 12):
        begin, end, unwind = struct.unpack("<III", image.at_rva(exception + offset, 12))
        if not begin or unwind & 1:
            continue
        flags, _, codes, _ = image.at_rva(unwind, 4)
        if not (flags >> 3) & 3:
            continue
        trailer = unwind + 4 + ((codes + 1) & ~1) * 2
        handler, = struct.unpack("<I", image.at_rva(trailer, 4))
        if not executable_target(image, handler):
            continue
        thunk = image.at_rva(handler, 6)
        if thunk[:2] != b"\xff\x25" or handler + 6 + struct.unpack("<i", thunk[2:])[0] not in handler_slots:
            continue
        # The guest dispatcher invokes the IAT jump thunk through CallGuest.
        entries.add(handler)
        count, = struct.unpack("<I", image.at_rva(trailer + 4, 4))
        if count > 4096:
            raise ValueError("unsupported C exception scope-table size")
        for index in range(count):
            low, high, filter_rva, target = struct.unpack("<4I", image.at_rva(trailer + 8 + index * 16, 16))
            if not begin <= low < high <= end or (target and not begin <= target < end):
                raise ValueError("invalid C exception scope interval")
            for entry in (filter_rva, target):
                if entry > 1:
                    if not executable_target(image, entry):
                        raise ValueError("non-executable C exception target")
                    entries.add(entry)
    return sorted(entries)


def emit(backend, leaf, output, tool=None, source=None, modules=(), *, compact=False, whole_image=False):
    """Keep the original PocketRecompiler path and the pinned offline backend selectable."""
    output.mkdir()
    if backend == "pocket":
        if modules or whole_image:
            raise ValueError("PocketRecompiler's existing leaf profile cannot lift modules")
        generated = output / "guest.c"
        generated.write_text(lift(Image(leaf.read_bytes())), encoding="utf-8")
        return [generated]
    revision = subprocess.check_output(
        ["git", "-C", str(source), "rev-parse", "HEAD"], text=True
    ).strip()
    if revision != UPSTREAM:
        raise ValueError("offline backend source revision differs from the reviewed commit")
    args = [str(tool), "--exe", str(leaf), "--manifest", "", "--out", str(output)]
    for index, image in enumerate((leaf, *modules)):
        if index:
            args.extend(["--module", str(image)])
        if compact:
            args.extend(["--base", f"{COMPACT_BASES[image.name]:x}"])
        symbols = output / f"seeds-{index}"
        write_symbols(symbols, Image(image.read_bytes()))
        args.extend(["--symbols", str(symbols)])
    if not modules and not whole_image:
        image = Image(leaf.read_bytes())
        args.extend(["--only", f"{image.image_base + image.entry:x}"])
    subprocess.run(args, check=True, timeout=180)
    generated = sorted(output.glob("*.cpp"))
    if not generated or not (output / "table.cpp").is_file():
        raise ValueError("upstream lifter did not produce the compiled function table")
    if compact:
        constants = ["#pragma once", "namespace recomp {"]
        constants.extend(f"inline constexpr unsigned {name} = {value:#x};"
                         for name, value in COMPACT_LAYOUT.items())
        (output / "compact_layout.h").write_text("\n".join([*constants, "}", ""]), encoding="ascii")
    return generated


def lift_findings(path):
    info, marker, tail = path.read_text(encoding="utf-8").partition("unimplemented:\n")
    unsupported, marker2, warnings = tail.partition("warnings:\n")
    if not marker or not marker2:
        raise ValueError("unknown x86recomp lift report format")
    warnings = warnings.split("modules:\n", 1)[0].strip().splitlines()
    return {"summary": info.splitlines(), "unsupported": unsupported.splitlines(), "warnings": warnings}


def verify_tls_dispatch(table, images, *, bases=None):
    """Verify each callback RVA has a compiled destination at its selected VA."""
    entries = re.findall(r"^\s*\{0x([0-9A-Fa-f]+)u, &gen::f_([0-9A-Fa-f]+)\},\s*$",
                         table.read_text(encoding="utf-8"), flags=re.MULTILINE)
    targets = {}
    for address, symbol in entries:
        va = int(address, 16)
        if va != int(symbol, 16) or va in targets:
            raise ValueError("invalid or duplicate address in the emitted dispatch table")
        targets[va] = symbol
    verified = {}
    for path in images:
        image = Image(path.read_bytes())
        base = bases[path.name] if bases else image.image_base
        callbacks = tls_callback_rvas(image)
        for rva in callbacks:
            if base + rva not in targets:
                raise ValueError(f"{path.name}: TLS callback RVA 0x{rva:x} was not emitted")
        verified[path.name] = callbacks
    return verified


def check_leaf(generated, source, output):
    paths = [str(p) for p in (FIXTURES / "leaf_runner.cpp", *generated)]
    flags = ["-std=c++20", "-O2", "-I", str(source / "src")]
    host = output / "linked-leaf"
    subprocess.run(["c++", *flags, *paths, "-o", str(host)], check=True)
    subprocess.run([str(host)], check=True)
    if sys.platform == "darwin":
        sdk = subprocess.check_output(["xcrun", "--sdk", "iphoneos", "--show-sdk-path"], text=True).strip()
        phone = output / "linked-leaf-ios"
        subprocess.run(["xcrun", "--sdk", "iphoneos", "clang++", "-target", "arm64-apple-ios17.0",
                        "-mcpu=apple-a15", "-isysroot", sdk, *flags, *paths, "-o", str(phone)], check=True)
        from scripts.signed_aot import verify_header
        verify_header(phone, 2)
        return {"host_dispatch_passed": True, "iphoneos_link_passed": True}
    return {"host_dispatch_passed": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "out" / "runtime-eval")
    parser.add_argument("--backend", choices=("pocket", "x86recomp"), default="pocket")
    parser.add_argument("--lifter", type=Path)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--reference", type=Path, help="directory containing the Windows oracle and its three PEs")
    parser.add_argument("--compact", action="store_true", help="rebase the full fixture for the iPhone arena")
    args = parser.parse_args()
    if args.backend == "x86recomp" and (not args.lifter or not args.source):
        parser.error("x86recomp requires the built --lifter and pinned --source")
    if args.compact and (args.backend != "x86recomp" or not args.reference):
        parser.error("--compact requires the x86recomp backend and the original Windows reference")
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    if args.reference:
        reference = args.reference.resolve()
        leaf, exe, dll = (reference / name for name in ("leaf.exe", "fixture.exe", "fixture.dll"))
    else:
        leaf, exe, dll = build_fixtures(out)
    result = {"backend": args.backend, "images": {p.name: describe(p) for p in (leaf, exe, dll)}}
    if args.reference:
        previous = json.loads((reference / "evaluation.json").read_text(encoding="utf-8"))
        if (previous.get("windows_oracle") != EXPECTED or previous.get("windows_leaf_exit") != 42
                or previous.get("images") != result["images"]):
            raise ValueError("the reference files differ from the verified Windows oracle")
        result["windows_oracle_identity_verified"] = True
    if not result["images"][exe.name]["tls_callbacks"] or "fixture.dll" not in result["images"][exe.name]["imports"]:
        raise ValueError("reference executable lacks the required TLS callback or independent DLL import")
    if sys.platform == "win32" and not args.reference:
        probe = subprocess.run([str(exe)], cwd=out, check=True, capture_output=True, text=True, timeout=20)
        result["windows_oracle"] = json.loads(probe.stdout)
        if result["windows_oracle"] != EXPECTED:
            raise ValueError("native Windows oracle differs from the expected result")
        native_leaf = subprocess.run([str(leaf)], cwd=out, timeout=20, check=False)
        if native_leaf.returncode != 42:
            raise ValueError(f"native PE leaf returned {native_leaf.returncode}, expected 42")
        result["windows_leaf_exit"] = native_leaf.returncode
        result["windows_loader_events"] = trace_windows_fixture(out, exe, dll, result["images"])
    # Use a new directory each time so stale generated sources cannot pass validation.
    run = Path(tempfile.mkdtemp(prefix="lift-", dir=out))
    generated = emit(args.backend, leaf, run / "leaf", args.lifter, args.source)
    if args.backend == "x86recomp":
        findings = lift_findings(run / "leaf" / "lift_report.txt")
        if findings["unsupported"] or findings["warnings"]:
            raise ValueError(f"leaf did not lift cleanly: {findings}")
        result["leaf"] = {**findings, **check_leaf(generated, args.source.resolve(), run)}
        emit(args.backend, exe, run / "full", args.lifter, args.source, (dll,), compact=args.compact)
        result["full_lift"] = lift_findings(run / "full" / "lift_report.txt")
        bases = COMPACT_BASES if args.compact else None
        result["tls_dispatch_targets"] = verify_tls_dispatch(run / "full" / "table.cpp", (exe, dll), bases=bases)
        if bases:
            result["compact_guest_bases"] = bases
        result["full_execution"] = "blocked: pinned RunProcess rejects images with TLS callbacks"
    (out / "evaluation.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
