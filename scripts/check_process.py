"""Build and verify the startup probe for one allowlisted synthetic PE."""

import argparse
import hashlib
import struct
import subprocess
import sys

from fixtures import process_fixture as fixture
from PocketRecompiler.pe import Image, PEError
from PocketRecompiler.process import EntryTransfer, initialize
from scripts.build import BUILD, CLANG, ROOT, WINDOWS, X64, build_artifact


def lower(data, *, ordinal_delay=False):
    """Resolve the original entry's two IAT operands to linked C services."""
    base = fixture.BASE + 0x20000
    finish_name = ("fixture.dll", "Finish")
    finish_key = ("fixture.dll", fixture.FINISH_ORDINAL) if ordinal_delay else finish_name
    symbols = dict(fixture.SYMBOLS)
    symbols[finish_key] = symbols.pop(finish_name)
    process = initialize(data, base, symbols)
    thread = process.thread
    entry = thread.rip - base
    code = Image(data).at_rva(entry, 23)
    if (process.data[entry:entry + len(code)] != code or
            code[:6] != b"\x48\x83\xec\x28\xff\x15" or code[10:14] != b"\x89\xc1\xff\x15"
            or code[18:] != b"\x48\x83\xc4\x28\xc3"):
        raise PEError("unsupported synthetic process entry")
    regular = entry + 10 + struct.unpack_from("<i", code, 6)[0]
    delay = entry + 18 + struct.unpack_from("<i", code, 14)[0]
    bindings = (
        (process.prepared.regular_imports, regular, ("fixture.dll", "ReadValue")),
        (process.prepared.delay_imports, delay, finish_key),
    )
    for imports, slot, key in bindings:
        if imports != ((slot, key),) or struct.unpack_from("<Q", process.data, slot)[0] != symbols[key]:
            raise PEError("entry operand differs from the approved synthetic import")
    if (struct.unpack_from("<Q", process.data, fixture.RELOCATED_POINTER)[0] != thread.rip
            or process.prepared.tls_index_rva != fixture.TLS_INDEX or len(thread.tls) != 4
            or struct.unpack_from("<I", process.data, fixture.TLS_INDEX)[0] != 0
            or thread.rsp % 16 != 8 or thread.stack[thread.rsp - thread.stack_base:] != bytes(40)
            or process.enter_image() is not EntryTransfer.UNSUPPORTED):
        raise PEError("inconsistent synthetic startup state")

    identity = hashlib.sha256(data).hexdigest()
    return f'''#include "process_probe.h"
const char pocket_process_identity[] = "{identity}";
const unsigned char pocket_process_tls[4] = {{{", ".join(map(str, thread.tls))}}};

int32_t pocket_process_entry(PocketProcessContext *context) {{
    int32_t value = pocket_process_read_value(context);
    return pocket_process_finish(context, value);
}}
'''


def generated_source(*, ordinal_delay=False):
    profile = "process-startup-ordinal" if ordinal_delay else "process-startup"
    output = BUILD / profile / "entry.c"
    pe = output.with_name("process.exe")
    build_artifact(pe, [ROOT / "fixtures" / "process_fixture.py", ROOT / "PocketRecompiler" / "pe.py"],
                   [sys.executable, "-m", "fixtures.process_fixture", "{output}",
                    *(["--ordinal-delay"] if ordinal_delay else [])])
    build_artifact(output, [pe, ROOT / "scripts" / "check_process.py",
                            *[ROOT / "PocketRecompiler" / name for name in ("pe.py", "loader.py", "process.py")]],
                   generate=lambda: lower(pe.read_bytes(), ordinal_delay=ordinal_delay))
    return output


def check(*, ordinal_delay=False):
    from scripts.check_arm64 import check_bridge

    entry = generated_source(ordinal_delay=ordinal_delay)
    profile = "ordinal delay" if ordinal_delay else "named delay"
    runtime = ROOT / "PocketRuntime"
    probe = runtime / "process_probe.c"
    dependencies = [entry, probe, runtime / "process_probe.h"]
    for opt in ("O0", "O2"):
        compiler = [*CLANG, f"-{opt}", "-I", runtime, "-fno-sanitize=all", entry, probe]
        if WINDOWS and X64:
            native = entry.with_name(f"process-{opt}.exe")
            build_artifact(native, dependencies, [
                *compiler, "-DPOCKET_PROCESS_MAIN=1", "-o", "{output}",
            ])
            subprocess.run([native], check=True)
            print(f"{opt} Windows x64 {profile} linked startup, termination and error propagation passed", flush=True)
        arm = entry.with_name(f"process-{opt}.elf")
        build_artifact(arm, dependencies, [
            *compiler, "-target", "aarch64-linux-musl", "-mcpu=apple_a15", "-ffreestanding",
            "-fno-stack-protector", "-nostdlib", "-static", "-fno-pic",
            "-Wl,-e,pocket_process_selftest", "-o", "{output}",
        ])
        print(f"{opt} A15-targeted ARM64 {profile} linked startup and termination:", flush=True)
        check_bridge(arm)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare", action="store_true", help="print the generated C path")
    if parser.parse_args().prepare:
        print(generated_source().as_posix())
    else:
        check()
        check(ordinal_delay=True)
