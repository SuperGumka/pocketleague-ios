"""Static C emitter for the documented synthetic Microsoft x64 ABI."""

from dataclasses import dataclass

from capstone import CS_ARCH_X86, CS_MODE_64, Cs
from capstone.x86_const import (
    X86_OP_IMM, X86_OP_MEM, X86_OP_REG, X86_REG_EAX, X86_REG_ECX,
    X86_REG_EDX, X86_REG_R8, X86_REG_R8D, X86_REG_R9, X86_REG_XMM0, X86_REG_XMM1,
)


class LiftError(ValueError):
    pass


INTEGER = {X86_REG_EAX: "eax", X86_REG_ECX: "ecx", X86_REG_EDX: "edx", X86_REG_R8D: "r8d"}
VECTOR = {X86_REG_XMM0: "xmm0", X86_REG_XMM1: "xmm1"}
# Supplied by the generated entry wrapper, not recovered from guest instructions.
ENTRY_DEFINED = {"ecx", "edx", "buffer", "host_context"}
BUFFER_SIZE = 36
MAX_INSTRUCTIONS = 256


@dataclass(frozen=True)
class Instruction:
    size: int
    kind: str = "next"
    code: str = ""
    read: frozenset = frozenset()
    written: frozenset = frozenset()
    target: int | None = None


def register(operand, names):
    return names.get(operand.reg) if operand.type == X86_OP_REG else None


def memory(operand, size):
    if operand.type != X86_OP_MEM or operand.size != size:
        return None
    address = operand.mem
    if (address.base in (X86_REG_R8, X86_REG_R9) and not address.index and not address.segment
            and 0 <= address.disp <= BUFFER_SIZE - size):
        return address.disp
    return None


def decode(decoder, image, base, address):
    offset = address - base
    if not 0 <= offset < len(image):
        raise LiftError(f"control flow leaves the code section at RVA 0x{address:x}")
    instruction = next(decoder.disasm(image[offset:offset + 15], address, count=1), None)
    if instruction is None:
        raise LiftError(f"invalid instruction at RVA 0x{address:x}")
    name = instruction.mnemonic
    operands = instruction.operands
    size = instruction.size

    def op(code, read=(), written=()):
        return Instruction(size, code=code, read=frozenset(read), written=frozenset(written))

    if (not instruction.prefix[1] and not instruction.prefix[3]
            and (not instruction.prefix[0] or (name == "movdqu" and instruction.prefix[0] == 0xF3))):
        if name == "ret" and not operands and bytes(instruction.bytes) == b"\xc3":
            return Instruction(size, kind=name)
        if (name in ("call", "jmp", "je", "jne") and len(operands) == 1
                and operands[0].type == X86_OP_IMM and not any(instruction.prefix)):
            read = frozenset({"zf"}) if name in ("je", "jne") else frozenset()
            return Instruction(size, kind=name, read=read, target=operands[0].imm)
        if len(operands) == 2:
            dest, src = operands
            d, s = register(dest, INTEGER), register(src, INTEGER)
            vd, vs = register(dest, VECTOR), register(src, VECTOR)
            if name == "mov" and d and s:
                return op(f"g->{d} = g->{s};", [s], [d])
            if name == "mov" and d and src.type == X86_OP_IMM and 0 <= src.imm <= 0xffffffff:
                return op(f"g->{d} = UINT32_C(0x{src.imm:08x});", written=[d])
            if name == "mov" and dest.type == X86_OP_MEM and src.type == X86_OP_IMM:
                offset = memory(dest, 4)
                if offset is not None and 0 <= src.imm <= 0xffffffff:
                    return op(f"pocket_store32(g->buffer + {offset}, UINT32_C(0x{src.imm:08x}));")
            if name == "add" and d:
                load = memory(src, 4)
                if s or load is not None:
                    value = f"g->{s}" if s else f"pocket_load32(g->buffer + {load})"
                    read = [d, s] if s else [d]
                    return op(f"g->{d} += {value}; g->zf = (g->{d} == 0);", read, [d, "zf"])
            if name == "sub" and d and s:
                return op(f"g->{d} -= g->{s}; g->zf = (g->{d} == 0);", [d, s], [d, "zf"])
            if name == "xor" and d and s:
                read = [] if d == s else [d, s]
                code = f"g->{d} = 0;" if d == s else f"g->{d} ^= g->{s};"
                return op(f"{code} g->zf = (g->{d} == 0);", read, [d, "zf"])
            if name == "test" and d and s:
                return op(f"g->zf = ((g->{d} & g->{s}) == 0);", [d, s], ["zf"])
            if name == "movd" and vd and s:
                return op(f"g->{vd} = pocket_vector_from_low(g->{s});", [s], [vd])
            if name == "movd" and d and vs:
                return op(f"g->{d} = pocket_vector_low(g->{vs});", [vs], [d])
            if name == "movdqu":
                load, store = memory(src, 16), memory(dest, 16)
                if vd and load is not None:
                    return op(f"g->{vd} = pocket_vector_load(g->buffer + {load});", [], [vd])
                if vs and store is not None:
                    return op(f"pocket_vector_store(g->buffer + {store}, g->{vs});", [vs])
            if name == "paddd" and vd and vs:
                return op(f"g->{vd} = pocket_vector_add(g->{vd}, g->{vs});", [vd, vs], [vd])
        if name == "pshufd" and len(operands) == 3:
            dest, src, selector = operands
            vd, vs = register(dest, VECTOR), register(src, VECTOR)
            if vd and vs and selector.type == X86_OP_IMM and selector.imm == 0:
                return op(f"g->{vd} = pocket_vector_broadcast(g->{vs});", [vs], [vd])

    raise LiftError(f"unsupported instruction at RVA 0x{address:x}: {name} {instruction.op_str}")


def lift(image, bridge_rvas=(), *, bridge_symbol="pocket_dxmt_bridge", entry_symbol="pocket_execute_dxmt"):
    base, code = image.synthetic_code()
    entry = image.entry
    decoder = Cs(CS_ARCH_X86, CS_MODE_64)
    decoder.detail = True
    functions = {}
    byte_starts = {}
    pending = set()
    summaries = {}
    bridge_rvas = frozenset(bridge_rvas)

    # Each summary contains the inputs required before execution and the values
    # written on every return path reachable from this instruction.
    def visit(function, address):
        if address in pending:
            raise LiftError(f"cyclic control flow at RVA 0x{address:x}")
        if (function, address) in summaries:
            return summaries[function, address]
        if len(summaries) + len(pending) >= MAX_INSTRUCTIONS:
            raise LiftError("synthetic instruction limit exceeded")
        if address in byte_starts and byte_starts[address] != (function, address):
            raise LiftError(f"overlapping instructions or functions at RVA 0x{address:x}")
        instruction = decode(decoder, code, base, address)
        for byte in range(address, address + instruction.size):
            owner = byte_starts.setdefault(byte, (function, address))
            if owner != (function, address):
                raise LiftError(f"overlapping instructions or functions at RVA 0x{address:x}")

        pending.add(address)
        functions.setdefault(function, {})[address] = instruction
        read, written = instruction.read, instruction.written
        if instruction.kind == "call":
            if instruction.target in bridge_rvas:
                read, written = frozenset({"ecx", "edx", "r8d", "buffer"}), frozenset({"eax"})
            else:
                read, written = visit(instruction.target, instruction.target)
        if instruction.kind != "ret":
            successors = []
            if instruction.kind != "jmp":
                successors.append(visit(function, address + instruction.size))
            if instruction.kind in ("jmp", "je", "jne"):
                successors.append(visit(function, instruction.target))
            required, guaranteed = successors[0]
            for other_required, other_guaranteed in successors[1:]:
                required = required | other_required
                guaranteed = guaranteed & other_guaranteed
            read = read | (required - written)
            written = written | guaranteed
        pending.remove(address)
        summaries[function, address] = read, written
        return read, written

    required, written = visit(entry, entry)
    if required - ENTRY_DEFINED or "eax" not in written:
        missing = sorted((required - ENTRY_DEFINED) | ({"eax"} - written))
        raise LiftError("guest uses undefined state: " + ", ".join(missing))

    lines = [
        "/* PocketRecompiler C output format v1. */",
        '#include "pocket_runtime.h"',
        "",
    ]
    for function in sorted(functions):
        if function in bridge_rvas:
            continue
        lines.append(f"static void fn_{function:x}(PocketGuest *g);")
    for function, instructions in sorted(functions.items()):
        if function in bridge_rvas:
            continue
        targets = {ins.target for ins in instructions.values() if ins.kind in ("je", "jne", "jmp")}
        lines.extend(["", f"static void fn_{function:x}(PocketGuest *g) {{", "    (void)g;"])
        for address, ins in sorted(instructions.items()):
            if address in targets:
                lines.append(f"L_{address:x}:")
            lines.append(f"    /* RVA 0x{address:x} */")
            if ins.kind == "jmp":
                lines.append(f"    goto L_{ins.target:x};")
            elif ins.kind in ("je", "jne"):
                condition = "g->zf" if ins.kind == "je" else "!g->zf"
                lines.append(f"    if ({condition}) goto L_{ins.target:x};")
            elif ins.kind == "call":
                if ins.target in bridge_rvas:
                    lines.append(f"    g->eax = {bridge_symbol}(g->host_context, g->ecx, g->edx, g->r8d, g->buffer);")
                else:
                    lines.append(f"    fn_{ins.target:x}(g);")
            elif ins.kind == "ret":
                lines.append("    return;")
            else:
                lines.append(f"    {ins.code}")
        lines.append("}")
    lines.extend([""])
    if bridge_rvas:
        lines.extend([
            f"uint32_t {entry_symbol}(void *context, uint8_t vertex_data[24]) {{",
            "    PocketGuest guest = { .buffer = vertex_data, .host_context = context };",
            f"    fn_{entry:x}(&guest);",
            "    return guest.eax;",
            "}",
        ])
    else:
        lines.extend([
            "uint32_t pocket_execute(uint32_t seed, uint32_t bias, uint8_t buffer[POCKET_BUFFER_SIZE]) {",
            "    PocketGuest guest = { .ecx = seed, .edx = bias, .buffer = buffer };",
            f"    fn_{entry:x}(&guest);",
            "    return guest.eax;",
            "}",
        ])
    lines.append("")
    return "\n".join(lines)
