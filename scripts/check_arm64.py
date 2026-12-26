"""Verify the synthetic freestanding ARM64 ELF with optional Unicorn."""

import argparse
from pathlib import Path
import struct

from unicorn import UC_ARCH_ARM64, UC_MODE_ARM, Uc
from unicorn.arm64_const import (
    UC_ARM64_REG_LR, UC_ARM64_REG_PC, UC_ARM64_REG_SP, UC_ARM64_REG_X0,
    UC_ARM64_REG_X1, UC_ARM64_REG_X2,
)

from tests.vectors import cases, expected


def load(path):
    elf = path.read_bytes()
    header = struct.unpack_from("<16sHHIQQQIHHHHHH", elf)
    identifier, kind, machine, _, entry, phoff, _, _, _, phsize, phcount, *_ = header
    if identifier[:6] != b"\x7fELF\x02\x01" or kind != 2 or machine != 183 or phsize != 56:
        raise ValueError("expected a static little-endian AArch64 ELF executable")
    segments = []
    for i in range(phcount):
        p_kind, _, offset, address, _, disk, virtual, _ = struct.unpack_from(
            "<IIQQQQQQ", elf, phoff + i * phsize
        )
        if p_kind == 1:
            if not (disk <= virtual and 0 <= offset <= len(elf) - disk):
                raise ValueError("unexpected synthetic program segment")
            segments.append((address, virtual, elf[offset:offset + disk]))
    mapping_start = min(address for address, _, _ in segments) & ~0xFFF
    end = max(address + size for address, size, _ in segments)
    stack = (end + 0xFFF) & ~0xFFF
    if not mapping_start <= entry < end or stack - mapping_start > 0x800000:
        raise ValueError("unexpected synthetic address range")
    stop = stack + 0x20000
    cpu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    cpu.mem_map(mapping_start, stack - mapping_start)
    cpu.mem_map(stack, 0x21000)
    for address, _, data in segments:
        if data:
            cpu.mem_write(address, data)
    return cpu, entry, stack, stop


def check(path):
    cpu, entry, stack, stop = load(path)
    memory = stack + 0x10001

    count = 0
    for seed, bias, initial in cases():
        cpu.mem_write(memory - 1, b"!" + initial + b"?")
        for register, value in ((UC_ARM64_REG_X0, seed), (UC_ARM64_REG_X1, bias),
                                (UC_ARM64_REG_X2, memory), (UC_ARM64_REG_LR, stop),
                                (UC_ARM64_REG_SP, stack + 0xFFF0)):
            cpu.reg_write(register, value)
        cpu.emu_start(entry, stop, count=10000)
        result, output = expected(seed, bias, initial)
        if (cpu.reg_read(UC_ARM64_REG_PC) != stop or cpu.reg_read(UC_ARM64_REG_X0) != result
                or bytes(cpu.mem_read(memory - 1, 38)) != b"!" + output + b"?"):
            raise RuntimeError(f"ARM64 differential test failed on case {count}")
        count += 1
    print(f"ARM64 emulation verified {count} vectors")


def check_bridge(path, instruction_limit=10000):
    cpu, entry, stack, stop = load(path)
    cpu.reg_write(UC_ARM64_REG_LR, stop)
    cpu.reg_write(UC_ARM64_REG_SP, stack + 0xFFF0)
    cpu.emu_start(entry, stop, count=instruction_limit)
    result = cpu.reg_read(UC_ARM64_REG_X0)
    if cpu.reg_read(UC_ARM64_REG_PC) != stop or result:
        raise RuntimeError(f"ARM64 bridge checks failed (result {result})")
    print("ARM64 emulation verified bridge arguments, result and error propagation")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--bridge", action="store_true")
    args = parser.parse_args()
    (check_bridge if args.bridge else check)(args.binary)
