"""Static C emitter for the bounded ABI fixture, separate from the main lifter."""

from capstone import CS_ARCH_X86, CS_MODE_64, Cs
from capstone.x86_const import (
    X86_OP_IMM, X86_OP_MEM, X86_OP_REG, X86_REG_RAX, X86_REG_RBX,
    X86_REG_RCX, X86_REG_RIP, X86_REG_RSP, X86_REG_XMM0,
)

from .lift import LiftError


INCOMING = {40, 48, 56}
OUTGOING = {32, 40, 48}


def lift_abi_fixture(image, callback_rva, *, entry_symbol="pocket_abi_lifted", scaled=False,
                     rip_fixture=None):
    base, code = image.synthetic_code()
    if not base <= callback_rva < base + len(code) or code[callback_rva - base] != 0xc3:
        raise LiftError("invalid ABI callback metadata: expected an in-image RET stub")
    if callback_rva == image.entry:
        raise LiftError("invalid ABI callback metadata: callback aliases entry")
    if rip_fixture is not None and (rip_fixture.code != image or rip_fixture.callback_rva != callback_rva):
        raise LiftError("RIP fixture proof does not match the code")
    decoder = Cs(CS_ARCH_X86, CS_MODE_64)
    decoder.detail = True
    functions, occupied = {}, {callback_rva}
    calls = set()

    def emit(entry, stack_used):
        if entry in functions or len(functions) == 4:
            raise LiftError("ABI fixture requires distinct acyclic call targets")
        lines = functions[entry] = []
        pc = entry
        depth = frame = 0
        saved = called = converted = False
        rax_slot = None
        target = None
        slots = set()

        def fail(reason):
            raise LiftError(f"{reason} at RVA 0x{pc:x}")

        for _ in range(64):
            if not base <= pc < base + len(code):
                fail("ABI control flow leaves code")
            ins = next(decoder.disasm(code[pc - base:pc - base + 15], pc, count=1), None)
            if not ins or any(ins.prefix[:3]):
                fail("invalid or prefixed ABI instruction")
            span = set(range(pc, pc + ins.size))
            if occupied & span:
                fail("overlapping ABI instruction or call target")
            occupied.update(span)
            ops = ins.operands
            regs = tuple(o.reg if o.type == X86_OP_REG else None for o in ops)
            immediate = ops[1].imm if len(ops) == 2 and ops[1].type == X86_OP_IMM else None

            def mem(operand, register):
                return (operand.type == X86_OP_MEM and operand.mem.base == register
                        and not operand.mem.index and not operand.mem.segment)

            def slot(relative):
                return f"g->stack[sp + ({relative // 8})]"

            name = ins.mnemonic
            if target is not None and name != "call":
                fail("ABI indirect call must immediately follow its target load")
            if name == "push" and regs == (X86_REG_RBX,) and not depth and not called:
                saved = True
                depth = 8
                lines.append(f"{slot(-depth)} = g->rbx;")
            elif name == "pop" and regs == (X86_REG_RBX,) and saved and depth == 8 and not frame:
                lines.append(f"g->rbx = {slot(-depth)};")
                saved, depth = False, 0
            elif name in ("sub", "add") and regs == (X86_REG_RSP, None) and immediate is not None:
                if name == "sub" and not frame and not called and 0 < immediate <= 64 and immediate % 8 == 0:
                    frame = immediate
                    depth += frame
                    if stack_used + depth > 448:
                        fail("ABI stack budget exceeded")
                elif name == "add" and frame and immediate == frame and called:
                    depth -= frame
                    frame = 0
                else:
                    fail("invalid ABI stack adjustment")
            elif name == "mov" and regs == (X86_REG_RBX, X86_REG_RCX) and saved and not called:
                lines.append("g->rbx = g->rcx;")
            elif name == "mov" and regs == (X86_REG_RAX, None) and mem(ops[1], X86_REG_RSP):
                off = ops[1].mem.disp - depth
                if off not in INCOMING or called:
                    fail("invalid ABI incoming stack slot")
                lines.append(f"g->rax = {slot(off)};")
                rax_slot = off
            elif name == "mov" and regs == (None, X86_REG_RAX) and mem(ops[0], X86_REG_RSP):
                off = ops[0].mem.disp
                if off not in OUTGOING or off + 8 > frame or rax_slot != off + 8 or called:
                    fail("invalid ABI outgoing stack slot")
                slots.add(off)
                lines.append(f"{slot(off - depth)} = g->rax;")
            elif name == "lea" and regs == (X86_REG_RAX, None) and mem(ops[1], X86_REG_RIP):
                target = pc + ins.size + ops[1].mem.disp
                if rip_fixture is not None and target != rip_fixture.scalar_rva:
                    fail("unapproved RIP-relative table base")
                if rip_fixture is None and not base <= target < base + len(code):
                    fail("invalid ABI indirect target")
            elif name == "call" and not called and len(ops) == 1:
                direct = False
                if regs == (X86_REG_RAX,) and target is not None and rip_fixture is None:
                    pass
                elif target is None and scaled and ops[0].type == X86_OP_IMM:
                    direct = True
                    target = ops[0].imm
                elif (target is None and rip_fixture is not None and ops[0].size == 8
                      and mem(ops[0], X86_REG_RIP)):
                    if pc + ins.size + ops[0].mem.disp != rip_fixture.call_slot_rva:
                        fail("unapproved RIP-relative call slot")
                    target = callback_rva
                elif (target is not None and rip_fixture is not None and ops[0].size == 8
                      and mem(ops[0], X86_REG_RAX)):
                    if target + ops[0].mem.disp != rip_fixture.call_slot_rva:
                        fail("unapproved base-relative call slot")
                    target = callback_rva
                else:
                    fail("unsupported ABI call operand")
                if depth % 16 != 8 or frame < 32 or slots != OUTGOING:
                    fail("invalid ABI call alignment, shadow space or argument slots")
                callee_sp = f"sp - {depth // 8 + 1}"
                if target == callback_rva:
                    if direct:
                        fail("ABI service requires a resolved indirect call")
                    lines.append(f"abi_service(g, {callee_sp});")
                    calls.add(target)
                else:
                    emit(target, stack_used + depth + 8)
                    lines.append(f"abi_fn_{target:x}(g, {callee_sp});")
                target, called, rax_slot = None, True, None
            elif name == "cvttsd2si" and regs == (X86_REG_RAX, X86_REG_XMM0) and called and entry == image.entry:
                lines.append("g->rax = abi_truncate(g->xmm0);")
                converted = True
            elif name == "add" and regs == (X86_REG_RAX, X86_REG_RBX) and converted:
                lines.append("g->rax += g->rbx;")
            elif (scaled and name == "add" and regs == (X86_REG_RAX, None)
                  and converted and immediate is not None and 1 <= immediate <= 64):
                lines.append(f"g->rax += {immediate};")
            elif (rip_fixture is not None and name == "add" and regs == (X86_REG_RAX, None)
                  and converted and ops[1].size == 8 and mem(ops[1], X86_REG_RIP)):
                if pc + ins.size + ops[1].mem.disp != rip_fixture.scalar_rva:
                    fail("unapproved RIP-relative scalar slot")
                lines.append(f"g->rax += UINT64_C({rip_fixture.scalar});")
            elif name == "ret" and not ops:
                if depth or frame or saved or not called or (entry == image.entry and not converted):
                    fail("invalid ABI return state")
                return
            else:
                fail(f"unsupported ABI instruction or state: {name}")
            pc += ins.size
        fail("ABI fixture instruction limit exceeded")

    emit(image.entry, 0)
    if callback_rva not in calls:
        raise LiftError("ABI fixture did not call its declared callback")
    result = ['#include "abi_fixture.h"']
    for entry, lines in reversed(tuple(functions.items())):
        result.extend([f"static void abi_fn_{entry:x}(AbiState *g, unsigned sp) {{",
                       *(f"    {line}" for line in lines), "}"])
    abi = "ABI_WINDOWS " if scaled else ""
    result.extend([f"{abi}uint64_t {entry_symbol}(uint64_t a, double b, const uint64_t *p, uint64_t d,",
                   "                           uint64_t e, double f, const uint64_t *q) {",
                   "    AbiState g = {.rcx = a, .xmm1 = b, .r8 = p, .r9 = d, .rbx = ABI_RBX_SENTINEL};",
                   "    g.stack[ABI_ROOT_SP + 5] = e;",
                   "    g.stack[ABI_ROOT_SP + 6] = abi_double_bits(f);",
                   "    g.stack[ABI_ROOT_SP + 7] = (uintptr_t)q;",
                   f"    abi_fn_{image.entry:x}(&g, ABI_ROOT_SP);",
                   "    return g.rbx == ABI_RBX_SENTINEL ? g.rax : UINT64_MAX;", "}", ""])
    return "\n".join(result)
