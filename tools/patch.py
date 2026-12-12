"""Build the dual-analog patch for CyberSled (USA).

Reads cuebin/. Writes:
  out/          the patched disc: .cue, patched Track 01, the other tracks
  release/      a BPS patch for Track 01, for people who do not use Python
  debugcopies/  the patched executable and a listing of the new code
"""
import argparse
import os
import shutil
import struct
import sys

import bps
from check_image import check
from iso_files import Image
from mips_asm import assemble

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
CUEBIN = os.path.join(ROOT, 'cuebin')
OUT = os.path.join(ROOT, 'out')
RELEASE = os.path.join(ROOT, 'release')
BPS_NAME = 'CyberSled (USA) (Track 01) - analog controls.bps'
DEBUG = os.path.join(ROOT, 'debugcopies')
TRACK1 = 'CyberSled (USA) (Track 01).bin'
EXE_NAME = '/SLUS_000.08'
LOAD = 0x80030000        # t_addr of the exe

def asm(src, addr):
    return assemble(src, addr)

# ---------------------------------------------------------------------------
# Patch code.
#
# Pad decoder at 0x80034ac8 builds the active-low word at 0x801480c4:
#   P1 = bits 0-15  (buf[2]<<8 | buf[3]),  P2 = bits 16-31.
# It only knows IDs 0x41 (digital) and 0x23 (NeGcon); any other ID, including
# 0x73 (DualShock/analog in analog mode), is treated as "nothing pressed".
# We hook the "unknown ID" branches and decode the sticks into control type 0:
#   Up 0x1000 / Down 0x4000 = forward/back, Left 0x8000 / Right 0x2000 = strafe,
#   L1 0x0004 / R1 0x0008 = turn left/right.
# Right-stick X uses pulse-width modulation so the turn rate follows deflection.
# The control-type byte (0x8011cbb5 / cbb6) is forced to 0 in analog mode.
# Physical shoulder buttons are remapped to weapons in analog mode:
#   R1 / L2 -> X (0x40, machine gun, held), R2 / L1 -> Circle (0x20, missile).
#
# Left stick is proportional: the decoder stores a speed scale (0x80 = full)
# per player and axis, and the two player move functions multiply the tank
# speed by it. A digital pad or the D-pad gives 0x80. With the stick centred
# the last scale is kept, so the game's slow-down after release stays scaled.
#
# Space used (both regions are library pad code that is never called):
#   0x80068b00..0x80068cff  libetc PadRead wrapper -> decoder code + data
#   0x80083dac..0x80083e3b  libetc PadInit + PadRead -> speed helpers
# ---------------------------------------------------------------------------
CAVE = 0x80068b00
CAVE_END = 0x80068cf8
DATA = 0x80068cf8         # +0/+1 turn PWM acc, +2/+3 Y scale, +4/+5 X scale (P1/P2)
DATA_END = 0x80068d00
HELP = 0x80083dac
HELP_END = 0x80083e3c

TURN_DZ = 0x18            # right-stick deadzone around centre
TURN_FULL = 0x68          # deflection that gives 100% turn duty
MOVE_DZ = 0x18            # left-stick deadzone around centre
MOVE_SPAN = 0x58          # deflection above the deadzone that gives full speed
MOVE_MIN = 0x10           # scale just outside the deadzone (0x80 = full speed)
MOVE_K = ((0x80 - MOVE_MIN) * 256 + MOVE_SPAN - 1) // MOVE_SPAN

def clear_bit(bit, reg_shift='$a1'):
    # t6 &= ~(bit << shift)
    return f"""
    ori $t2, $zero, {bit}
    sllv $t2, $t2, {reg_shift}
    nor $t2, $t2, $zero
    and $t6, $t6, $t2
"""

AXIS = f"""
# in: t0 raw stick byte, t3 bit for high values, t4 bit for low values
# out: t5 speed scale, direction bit cleared in t6
axis:
    or $t2, $t3, $t4
    sllv $t2, $t2, $a1
    and $t1, $t6, $t2
    beq $t1, $t2, anodpad
    nop
    ori $t5, $zero, 0x80
anodpad:
    addiu $t0, $t0, -0x80
    bgez $t0, apos
    nop
    subu $t0, $zero, $t0
    move $t3, $t4
apos:
    sltiu $t1, $t0, {MOVE_DZ}
    bnez $t1, aret
    addiu $t0, $t0, -{MOVE_DZ}
    sltiu $t1, $t0, {MOVE_SPAN}
    bnez $t1, ascale
    nop
    ori $t0, $zero, {MOVE_SPAN}
ascale:
    ori $t1, $zero, {MOVE_K}
    mult $t0, $t1
    mflo $t0
    srl $t0, $t0, 8
    addiu $t5, $t0, {MOVE_MIN}
    sllv $t2, $t3, $a1
    nor $t2, $t2, $zero
    and $t6, $t6, $t2
aret:
    jr $ra
    nop
"""

common = f"""
common:
    lbu $t0, 1($a0)
    ori $t1, $zero, 0x73
    beq $t0, $t1, analog
    ori $t0, $zero, 0x80
    sb $t0, 2($a3)
    jr $t8
    sb $t0, 4($a3)
analog:
    move $t8, $ra
    sb $zero, 0($a2)
    lui $t7, 0x8015
    lw $t6, -0x7f3c($t7)
    nop
    # shoulders -> weapons: R1/L2 = machine gun (X 0x40), R2/L1 = missile (Circle 0x20).
    # The shoulder bits themselves are released so they no longer turn the tank.
    lbu $t0, 3($a0)
    nop
    nor $t0, $t0, $zero
    ori $t2, $zero, 0xf
    sllv $t2, $t2, $a1
    or $t6, $t6, $t2
    andi $t1, $t0, 0x9
    beqz $t1, nogun
    nop
    {clear_bit(0x40)}
nogun:
    andi $t1, $t0, 0x6
    beqz $t1, nomsl
    nop
    {clear_bit(0x20)}
nomsl:
    lbu $t5, 2($a3)
    lbu $t0, 7($a0)
    ori $t3, $zero, 0x4000
    bal axis
    ori $t4, $zero, 0x1000
    sb $t5, 2($a3)
    lbu $t5, 4($a3)
    lbu $t0, 6($a0)
    ori $t3, $zero, 0x2000
    bal axis
    ori $t4, $zero, 0x8000
    sb $t5, 4($a3)
    lbu $t0, 4($a0)
    nop
    addiu $t0, $t0, -0x80
    ori $t3, $zero, 8
    bgez $t0, rpos
    nop
    subu $t0, $zero, $t0
    ori $t3, $zero, 4
rpos:
    lbu $t4, 0($a3)
    sltiu $t1, $t0, {TURN_DZ}
    beqz $t1, rturn
    nop
    b rstore
    move $t4, $zero
rturn:
    addu $t4, $t4, $t0
    sltiu $t1, $t4, {TURN_FULL}
    bnez $t1, rstore
    nop
    addiu $t4, $t4, -{TURN_FULL}
    sllv $t2, $t3, $a1
    nor $t2, $t2, $zero
    and $t6, $t6, $t2
rstore:
    sb $t4, 0($a3)
    sw $t6, -0x7f3c($t7)
    jr $t9
    move $ra, $t8
"""

def stub(name, buf, shift, cfg, acc, fallback, ret):
    return f"""
{name}:
    lui $a0, {buf >> 16:#x}
    ori $a0, $a0, {buf & 0xffff:#x}
    ori $a1, $zero, {shift}
    lui $a2, {cfg >> 16:#x}
    ori $a2, $a2, {cfg & 0xffff:#x}
    lui $a3, {acc >> 16:#x}
    ori $a3, $a3, {acc & 0xffff:#x}
    lui $t8, {fallback >> 16:#x}
    ori $t8, $t8, {fallback & 0xffff:#x}
    lui $t9, {ret >> 16:#x}
    b common
    ori $t9, $t9, {ret & 0xffff:#x}
"""

CAVE_SRC = (stub('p1', 0x8014a554, 0, 0x8011cbb5, DATA, 0x80034c2c, 0x80034c44)
            + stub('p2', 0x8014a564, 16, 0x8011cbb6, DATA + 1, 0x80034d7c, 0x80034d94)
            + common + AXIS)
P1_ENTRY = CAVE

# Speed hooks. The move functions 0x8004415c (forward/back) and 0x800441bc
# (strafe) read the speed from tank+0x18 with "lhu $v0, 0x18($s0)". That load
# becomes "jal helper", which returns the speed multiplied by the player's
# scale >> 7. Player tanks: P1 0x8014a5b8, P2 0x8014a668. Other tanks are not
# changed. The helpers keep a0-a2 (live arguments) and use only at, t0, t1, v0.
P1_TANK, P2_TANK = 0x8014a5b8, 0x8014a668

def helper(name, off):
    p1, p2 = DATA + off, DATA + off + 1
    hi = (DATA + 0x8000) >> 16
    lo = lambda a: a - (hi << 16)
    return f"""
{name}:
    lh $v0, 0x18($s0)
    lui $t0, {P1_TANK >> 16:#x}
    ori $t0, $t0, {P1_TANK & 0xffff:#x}
    beq $s0, $t0, {name}_s
    lui $1, {hi:#x}
    addiu $t0, $t0, {P2_TANK - P1_TANK}
    bne $s0, $t0, {name}_r
    lbu $t1, {lo(p2)}($1)
    b {name}_m
    nop
{name}_s:
    lbu $t1, {lo(p1)}($1)
{name}_m:
    nop
    mult $v0, $t1
    mflo $v0
    sra $v0, $v0, 7
{name}_r:
    jr $ra
    nop
"""
HELP_SRC = helper('hy', 2) + helper('hx', 4)
HOOKS = [(0x80044194, 'hy'), (0x800441f4, 'hx')]
LHU_SPEED = 0x96020018

def j(target):
    return struct.pack('<I', 0x08000000 | ((target >> 2) & 0x3ffffff))

def build_exe(exe):
    exe = bytearray(exe)
    def put(addr, data, expect=None):
        o = 0x800 + addr - LOAD
        if expect is not None:
            assert exe[o:o + len(expect)] == expect, hex(addr)
        exe[o:o + len(data)] = data
    cave = asm(CAVE_SRC, CAVE)
    p1_stub = CAVE_SRC[:CAVE_SRC.index('\np2:')]
    p2_entry = CAVE + len(asm(p1_stub.replace('b common', 'b p1'), CAVE))
    assert len(cave) <= CAVE_END - CAVE, len(cave)
    put(CAVE, cave + bytes(CAVE_END - CAVE - len(cave)))
    help_ = asm(HELP_SRC, HELP)
    assert len(help_) <= HELP_END - HELP, len(help_)
    put(HELP, help_ + bytes(HELP_END - HELP - len(help_)))
    put(DATA, bytes([0, 0, 0x80, 0x80, 0x80, 0x80]) + bytes(DATA_END - DATA - 6))
    entries = {'hy': HELP, 'hx': HELP + len(asm(helper('hy', 2), HELP))}
    for a, n in HOOKS:
        put(a, struct.pack('<I', 0x0c000000 | (entries[n] >> 2) & 0x3ffffff),
            expect=struct.pack('<I', LHU_SPEED))

    # P1 "unknown ID" -> j p1 ; P2 "unknown ID" -> j p2 (delay slots are nops)
    put(0x80034b24, j(P1_ENTRY), expect=j(0x80034c2c))
    put(0x80034c60, j(p2_entry), expect=j(0x80034d7c))
    return bytes(exe), cave

# ---------------------------------------------------------------------------
# CD-ROM Mode 2 Form 1 EDC/ECC
# ---------------------------------------------------------------------------
EDC = []
for i in range(256):
    e = i
    for _ in range(8):
        e = (e >> 1) ^ (0xD8018001 if e & 1 else 0)
    EDC.append(e)
F = [0] * 256; B = [0] * 256
for i in range(256):
    j_ = (i << 1) ^ (0x11D if i & 0x80 else 0)
    F[i] = j_ & 0xff
    B[i ^ j_ & 0xff] = i

def edc(data):
    e = 0
    for c in data:
        e = (e >> 8) ^ EDC[(e ^ c) & 0xff]
    return e

def ecc_pq(sec, major, minor, mstep, dstep, out):
    size = major * minor
    for m in range(major):
        idx = (m >> 1) * mstep + (m & 1)
        a = b = 0
        for _ in range(minor):
            t = sec[0xC + idx]
            idx += dstep
            if idx >= size:
                idx -= size
            a ^= t; b ^= t; a = F[a]
        a = B[F[a] ^ b]
        sec[0xC + out + m] = a
        sec[0xC + out + m + major] = a ^ b

def fix_sector(sec):
    sec[0x818:0x81c] = struct.pack('<I', edc(sec[0x10:0x818]))
    hdr = bytes(sec[0xC:0x10])
    sec[0xC:0x10] = b'\0\0\0\0'   # Mode 2: header is zeroed for ECC
    ecc_pq(sec, 86, 24, 2, 86, 0x81C - 0xC)
    ecc_pq(sec, 52, 43, 86, 88, 0x8C8 - 0xC)
    sec[0xC:0x10] = hdr

def main():
    argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter).parse_args()
    src = os.path.join(CUEBIN, TRACK1)
    problem = check(TRACK1)
    if problem:
        sys.exit(f'{problem}. Put the CyberSled (USA) disc image in cuebin/ (see cuebin/readme.txt).')
    for d in (OUT, RELEASE, DEBUG):
        os.makedirs(d, exist_ok=True)
    exe_lba, exe_size = Image(src).find(EXE_NAME)
    with open(src, 'rb') as f:
        original = f.read()
    img = bytearray(original)
    nsec = (exe_size + 2047) // 2048
    exe = b''.join(img[(exe_lba + i) * 2352 + 24:(exe_lba + i) * 2352 + 24 + 2048] for i in range(nsec))[:exe_size]
    assert exe[:8] == b'PS-X EXE'
    # sanity: unpatched sectors must already have valid EDC
    s0 = img[exe_lba * 2352:(exe_lba + 1) * 2352]
    assert struct.unpack('<I', s0[0x818:0x81c])[0] == edc(s0[0x10:0x818])
    new, cave = build_exe(exe)
    open(os.path.join(DEBUG, 'SLUS_patched.exe'), 'wb').write(new)
    for i in range(nsec):
        a, b = i * 2048, min((i + 1) * 2048, exe_size)
        if new[a:b] == exe[a:b]:
            continue
        o = (exe_lba + i) * 2352
        sec = img[o:o + 2352]
        sec[24:24 + (b - a)] = new[a:b]
        fix_sector(sec)
        img[o:o + 2352] = sec
        print(f'patched sector {exe_lba + i}')
    with open(os.path.join(OUT, TRACK1), 'wb') as f:
        f.write(img)
    with open(os.path.join(RELEASE, BPS_NAME), 'wb') as f:
        f.write(bps.create(original, bytes(img)))
    for name in os.listdir(CUEBIN):
        if name.endswith('.bin') and name != TRACK1:
            dst = os.path.join(OUT, name)
            if not os.path.exists(dst):
                try:
                    os.link(os.path.join(CUEBIN, name), dst)
                except OSError:
                    shutil.copy(os.path.join(CUEBIN, name), dst)
    shutil.copy(os.path.join(CUEBIN, 'CyberSled (USA).cue'), OUT)
    print(f'cave: {len(cave)} of {CAVE_END - CAVE} bytes')
    try:
        import capstone
    except ImportError:
        print('capstone is not installed: no listing in debugcopies/cave.lst')
    else:
        md = capstone.Cs(capstone.CS_ARCH_MIPS, capstone.CS_MODE_MIPS32 | capstone.CS_MODE_LITTLE_ENDIAN)
        with open(os.path.join(DEBUG, 'cave.lst'), 'w') as f:
            for ins in md.disasm(cave, CAVE):
                f.write(f'{ins.address:08x}: {ins.mnemonic} {ins.op_str}\n')
    print(f'wrote out/, release/{BPS_NAME} and debugcopies/')

if __name__ == '__main__':
    main()
