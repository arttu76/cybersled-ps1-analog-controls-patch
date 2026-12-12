"""A small MIPS I assembler for the instructions that the patch uses.

It works like ".set noreorder" and ".set noat": it adds no delay-slot nops
and no macro expansions except move, b, beqz, bnez and nop.

Syntax: one instruction or "label:" per line, "#" starts a comment.
Registers by name ($t0) or number ($8). Immediates in decimal or 0x hex.
"""
import re
import struct

REGS = {n: i for i, n in enumerate(
    'zero at v0 v1 a0 a1 a2 a3 t0 t1 t2 t3 t4 t5 t6 t7 '
    's0 s1 s2 s3 s4 s5 s6 s7 t8 t9 k0 k1 gp sp fp ra'.split())}
REGS['s8'] = 30

# R-type: name -> (funct, operand order)
R3 = {'addu': 0x21, 'subu': 0x23, 'and': 0x24, 'or': 0x25, 'nor': 0x27,
      'slt': 0x2a, 'sltu': 0x2b}                          # rd, rs, rt
SHIFT = {'sll': 0x00, 'srl': 0x02, 'sra': 0x03}           # rd, rt, sa
SHIFTV = {'sllv': 0x04, 'srlv': 0x06, 'srav': 0x07}       # rd, rt, rs
IMM = {'addiu': 0x09, 'slti': 0x0a, 'sltiu': 0x0b, 'andi': 0x0c, 'ori': 0x0d}
MEM = {'lb': 0x20, 'lh': 0x21, 'lw': 0x23, 'lbu': 0x24, 'lhu': 0x25,
       'sb': 0x28, 'sh': 0x29, 'sw': 0x2b}
UNSIGNED_IMM = {'andi', 'ori'}


class AsmError(Exception):
    pass


def _reg(text):
    t = text.strip()
    if not t.startswith('$'):
        raise AsmError(f'expected a register, got {text!r}')
    name = t[1:]
    if name.isdigit() and int(name) < 32:
        return int(name)
    if name not in REGS:
        raise AsmError(f'unknown register {text!r}')
    return REGS[name]


def _num(text):
    t = text.strip().replace(' ', '')
    try:
        return int(t, 0)
    except ValueError:
        raise AsmError(f'expected a number, got {text!r}') from None


def _imm16(value, signed):
    lo, hi = (-0x8000, 0x7fff) if signed else (0, 0xffff)
    if not lo <= value <= hi:
        raise AsmError(f'immediate {value:#x} is out of range')
    return value & 0xffff


def _parse(src):
    lines = []
    for raw in src.split('\n'):
        line = raw.split('#')[0].strip()
        if not line or line.startswith('.set'):
            continue
        while True:
            m = re.match(r'^([A-Za-z_][\w]*):\s*(.*)$', line)
            if not m:
                break
            lines.append(('label', m.group(1)))
            line = m.group(2)
        if line:
            parts = line.split(None, 1)
            ops = [o.strip() for o in parts[1].split(',')] if len(parts) > 1 else []
            lines.append(('ins', parts[0].lower(), ops, raw.strip()))
    return lines


def assemble(src, base):
    """Assemble src for load address base. Return the machine code as bytes."""
    items = _parse(src)
    labels, pc = {}, base
    for item in items:
        if item[0] == 'label':
            if item[1] in labels:
                raise AsmError(f'label {item[1]} is defined twice')
            labels[item[1]] = pc
        else:
            pc += 4
    out, pc = [], base
    for item in items:
        if item[0] == 'label':
            continue
        _, op, a, raw = item
        try:
            out.append(_encode(op, a, pc, labels))
        except AsmError as e:
            raise AsmError(f'{raw}: {e}') from None
        pc += 4
    return struct.pack(f'<{len(out)}I', *out)


def _branch(target, pc, labels):
    if target not in labels:
        raise AsmError(f'unknown label {target!r}')
    offset = (labels[target] - (pc + 4)) >> 2
    return _imm16(offset, True)


def _encode(op, a, pc, labels):
    def need(n):
        if len(a) != n:
            raise AsmError(f'{op} needs {n} operands')

    if op == 'nop':
        need(0)
        return 0
    if op == 'move':
        need(2)
        return (_reg(a[1]) << 21) | (_reg(a[0]) << 11) | 0x25          # or rd, rs, $zero
    if op in R3:
        need(3)
        return (_reg(a[1]) << 21) | (_reg(a[2]) << 16) | (_reg(a[0]) << 11) | R3[op]
    if op in SHIFT:
        need(3)
        sa = _num(a[2])
        if not 0 <= sa < 32:
            raise AsmError('shift amount is out of range')
        return (_reg(a[1]) << 16) | (_reg(a[0]) << 11) | (sa << 6) | SHIFT[op]
    if op in SHIFTV:
        need(3)
        return (_reg(a[2]) << 21) | (_reg(a[1]) << 16) | (_reg(a[0]) << 11) | SHIFTV[op]
    if op in ('mult', 'multu'):
        need(2)
        return (_reg(a[0]) << 21) | (_reg(a[1]) << 16) | (0x18 if op == 'mult' else 0x19)
    if op in ('mflo', 'mfhi'):
        need(1)
        return (_reg(a[0]) << 11) | (0x12 if op == 'mflo' else 0x10)
    if op == 'jr':
        need(1)
        return (_reg(a[0]) << 21) | 0x08
    if op in IMM:
        need(3)
        return ((IMM[op] << 26) | (_reg(a[1]) << 21) | (_reg(a[0]) << 16)
                | _imm16(_num(a[2]), op not in UNSIGNED_IMM))
    if op == 'lui':
        need(2)
        return (0x0f << 26) | (_reg(a[0]) << 16) | _imm16(_num(a[1]), False)
    if op in MEM:
        need(2)
        m = re.match(r'^(.*)\((\$\w+)\)$', a[1].replace(' ', ''))
        if not m:
            raise AsmError(f'expected offset($reg), got {a[1]!r}')
        offset = _num(m.group(1)) if m.group(1) else 0
        return (MEM[op] << 26) | (_reg(m.group(2)) << 21) | (_reg(a[0]) << 16) | _imm16(offset, True)
    if op in ('beq', 'bne'):
        need(3)
        return ((4 if op == 'beq' else 5) << 26) | (_reg(a[0]) << 21) | (_reg(a[1]) << 16) | _branch(a[2], pc, labels)
    if op in ('beqz', 'bnez'):
        need(2)
        return ((4 if op == 'beqz' else 5) << 26) | (_reg(a[0]) << 21) | _branch(a[1], pc, labels)
    if op == 'b':
        need(1)
        return (4 << 26) | _branch(a[0], pc, labels)                    # beq $zero, $zero
    if op in ('bgez', 'bltz', 'bgezal', 'bltzal'):
        need(2)
        rt = {'bltz': 0, 'bgez': 1, 'bltzal': 0x10, 'bgezal': 0x11}[op]
        return (1 << 26) | (_reg(a[0]) << 21) | (rt << 16) | _branch(a[1], pc, labels)
    if op == 'bal':
        need(1)
        return (1 << 26) | (0x11 << 16) | _branch(a[0], pc, labels)     # bgezal $zero
    if op in ('j', 'jal'):
        need(1)
        target = labels[a[0]] if a[0] in labels else _num(a[0])
        return ((2 if op == 'j' else 3) << 26) | ((target >> 2) & 0x3ffffff)
    raise AsmError(f'unknown instruction {op!r}')
