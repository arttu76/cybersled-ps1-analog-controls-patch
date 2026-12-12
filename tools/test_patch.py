"""Test the patched executable in a small MIPS interpreter.

The test runs the game's pad decoder (0x80034ac8) with simulated pad data and
checks the button word at 0x801480c4 and the speed scales. It also runs the
speed helpers that the move functions call.

Usage: venv/bin/python tools/test_patch.py  (after tools/patch.py)
"""
import argparse
import os
import struct

argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter).parse_args()

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
EXE_PATH = os.path.join(ROOT, 'debugcopies', 'SLUS_patched.exe')
if not os.path.exists(EXE_PATH):
    raise SystemExit(f'{EXE_PATH} was not found. Run tools/patch.py first.')
EXE = open(EXE_PATH, 'rb').read()
LOAD = 0x80030000
M = 0xffffffff

class CPU:
    def __init__(self):
        self.mem = {}
        for i, b in enumerate(EXE[0x800:]):
            self.mem[LOAD + i] = b
        self.r = [0] * 32
        self.lo = 0
    def rb(self, a): return self.mem.get(a & M, 0)
    def wb(self, a, v): self.mem[a & M] = v & 0xff
    def rw(self, a): return sum(self.rb(a + i) << (8 * i) for i in range(4))
    def ww(self, a, v):
        for i in range(4): self.wb(a + i, v >> (8 * i))
    def run(self, pc, ret=0xdead0000, limit=5000):
        self.r[31] = ret
        npc = pc + 4
        for _ in range(limit):
            if pc == ret:
                return
            w = self.rw(pc)
            op, rs, rt, rd = w >> 26, (w >> 21) & 31, (w >> 16) & 31, (w >> 11) & 31
            sh, fn, imm = (w >> 6) & 31, w & 63, w & 0xffff
            simm = imm - 0x10000 if imm & 0x8000 else imm
            R = self.r
            nnpc = npc + 4
            br = (npc + (simm << 2)) & M
            def s32(x): return x - (1 << 32) if x & 0x80000000 else x
            res = None; dst = None
            if op == 0:
                dst = rd
                if fn == 0x00: res = R[rt] << sh
                elif fn == 0x02: res = R[rt] >> sh
                elif fn == 0x03: res = s32(R[rt]) >> sh
                elif fn == 0x04: res = R[rt] << (R[rs] & 31)
                elif fn == 0x08: nnpc = R[rs]; dst = None
                elif fn == 0x12: res = self.lo
                elif fn == 0x18:
                    self.lo = (s32(R[rs]) * s32(R[rt])) & M; dst = None
                elif fn == 0x21: res = R[rs] + R[rt]
                elif fn == 0x23: res = R[rs] - R[rt]
                elif fn == 0x24: res = R[rs] & R[rt]
                elif fn == 0x25: res = R[rs] | R[rt]
                elif fn == 0x27: res = ~(R[rs] | R[rt])
                elif fn == 0x2a: res = int(s32(R[rs]) < s32(R[rt]))
                elif fn == 0x2b: res = int(R[rs] < R[rt])
                else: raise Exception(f'fn {fn:#x} at {pc:#x}')
            elif op == 1:
                c = s32(R[rs]) >= 0 if rt in (1, 0x11) else s32(R[rs]) < 0
                if rt & 0x10: R[31] = (pc + 8) & M
                if c: nnpc = br
            elif op == 2: nnpc = (npc & 0xf0000000) | ((w & 0x3ffffff) << 2)
            elif op == 3:
                R[31] = (pc + 8) & M
                nnpc = (npc & 0xf0000000) | ((w & 0x3ffffff) << 2)
            elif op == 4:
                if R[rs] == R[rt]: nnpc = br
            elif op == 5:
                if R[rs] != R[rt]: nnpc = br
            elif op == 9: dst, res = rt, R[rs] + simm
            elif op == 0x21:
                v = self.rb(R[rs] + simm) | self.rb(R[rs] + simm + 1) << 8
                dst, res = rt, v - 0x10000 if v & 0x8000 else v
            elif op == 0x0a: dst, res = rt, int(s32(R[rs]) < simm)
            elif op == 0x0b: dst, res = rt, int(R[rs] < (simm & M))
            elif op == 0x0c: dst, res = rt, R[rs] & imm
            elif op == 0x0d: dst, res = rt, R[rs] | imm
            elif op == 0x0f: dst, res = rt, imm << 16
            elif op == 0x24: dst, res = rt, self.rb(R[rs] + simm)
            elif op == 0x23: dst, res = rt, self.rw(R[rs] + simm)
            elif op == 0x28: self.wb(R[rs] + simm, R[rt])
            elif op == 0x2b: self.ww(R[rs] + simm, R[rt])
            else: raise Exception(f'op {op:#x} at {pc:#x}')
            if dst:
                R[dst] = res & M
            pc, npc = npc, nnpc
        raise Exception('timeout')

P1, P2 = 0x8014a554, 0x8014a564
WORD = 0x801480c4

def pad(cpu, base, pid, buttons=0xffff, rx=0x80, ry=0x80, lx=0x80, ly=0x80):
    data = [0, pid, buttons >> 8, buttons & 0xff, rx, ry, lx, ly]
    for i, v in enumerate(data):
        cpu.wb(base + i, v)

def frame(cpu):
    cpu.run(0x80034ac8)
    return cpu.rw(WORD)

UP, RIGHT, DOWN, LEFT, L1, R1 = 0x1000, 0x2000, 0x4000, 0x8000, 0x4, 0x8
fails = 0
def check(name, got, want):
    global fails
    ok = got == want
    fails += not ok
    f = lambda v: f'{v:#010x}' if isinstance(v, int) and not isinstance(v, bool) else repr(v)
    print(f"{'ok  ' if ok else 'FAIL'} {name}: {f(got)} (want {f(want)})")

cpu = CPU()
cpu.wb(0x8011cbb5, 1); cpu.wb(0x8011cbb6, 1)
pad(cpu, P2, 0xff)
pad(cpu, P1, 0x41, buttons=0xffff ^ 0x1000)          # digital, Up held
check('digital up', frame(cpu) & 0xffff, UP)
pad(cpu, P1, 0x73)                                    # analog centred
check('analog centred', frame(cpu) & 0xffff, 0)
check('control type forced 0', cpu.rb(0x8011cbb5), 0)
pad(cpu, P1, 0x73, ly=0x00); check('LY up', frame(cpu) & 0xffff, UP)
pad(cpu, P1, 0x73, ly=0xff); check('LY down', frame(cpu) & 0xffff, DOWN)
pad(cpu, P1, 0x73, lx=0x00); check('LX left', frame(cpu) & 0xffff, LEFT)
pad(cpu, P1, 0x73, lx=0xff, ly=0x10); check('LX right+up', frame(cpu) & 0xffff, RIGHT | UP)
pad(cpu, P1, 0x73, buttons=0xffff ^ 0x40); check('analog X button', frame(cpu) & 0xffff, 0x40)
pad(cpu, P1, 0x73, rx=0xff)
hits = sum(bool(frame(cpu) & R1) for _ in range(20)); check('RX full right duty', hits, 20)
pad(cpu, P1, 0x73, rx=0x00)
hits = sum(bool(frame(cpu) & L1) for _ in range(20)); check('RX full left duty', hits, 20)
pad(cpu, P1, 0x73, rx=0x80 + 0x34)
hits = sum(bool(frame(cpu) & R1) for _ in range(40)); check('RX half right duty ~50% (19-21 of 40)', min(max(hits, 19), 21) if 19 <= hits <= 21 else -1, min(max(hits, 19), 21))
pad(cpu, P1, 0x73, rx=0x90)
hits = sum(bool(frame(cpu) & (R1 | L1)) for _ in range(40)); check('RX deadzone', hits, 0)
# shoulders -> weapons (button byte: L2=0x01 R2=0x02 L1=0x04 R1=0x08)
X, CIRCLE = 0x40, 0x20
for name, b, want in (('R1 gun', 0x08, X), ('L2 gun', 0x01, X), ('R2 missile', 0x02, CIRCLE),
                      ('L1 missile', 0x04, CIRCLE), ('R1+L1 both', 0x0c, X | CIRCLE)):
    pad(cpu, P1, 0x73, buttons=0xffff ^ b); check(name, frame(cpu) & 0xffff, want)
pad(cpu, P1, 0x73, buttons=0xffff ^ 0x08, rx=0x00)
check('R1 gun + stick turn left', frame(cpu) & 0xffff, X | L1)
pad(cpu, P1, 0x41, buttons=0xffff ^ 0x08); check('digital R1 unchanged', frame(cpu) & 0xffff, R1)
# player 2
pad(cpu, P1, 0x41)
pad(cpu, P2, 0x73, ly=0x00, rx=0x00, buttons=0xffff ^ 0x02)
w = frame(cpu)
check('P2 up+turn left+missile', w >> 16, UP | L1 | 0x20)
check('P1 untouched', w & 0xffff, 0)
check('P2 control type forced 0', cpu.rb(0x8011cbb6), 0)
pad(cpu, P2, 0xff)
check('P2 unplugged', frame(cpu) >> 16, 0)
# proportional left stick: scale bytes (0x80 = full) at 0x80068cfa..cfd
DATA = 0x80068cf8
def scale(p, axis): return cpu.rb(DATA + (2 if axis == 'y' else 4) + p)
cpu = CPU(); pad(cpu, P2, 0xff)
pad(cpu, P1, 0x41); frame(cpu); check('digital scale full', scale(0, 'y'), 0x80)
pad(cpu, P1, 0x73, ly=0x00); frame(cpu); check('full up scale', scale(0, 'y'), 0x80)
pad(cpu, P1, 0x73, ly=0xff); frame(cpu); check('full down scale', scale(0, 'y'), 0x80)
pad(cpu, P1, 0x73, ly=0x80 - 0x18 - 0x2c); w = frame(cpu)
check('half up pressed', w & UP, UP); v = scale(0, 'y'); check('half up scale ~0x48 = ' + hex(v), 0x40 <= v <= 0x50, True)
pad(cpu, P1, 0x73, ly=0x80 - 0x19); w = frame(cpu)
v = scale(0, 'y'); check('just outside deadzone scale = ' + hex(v), 0x10 <= v <= 0x12, True)
pad(cpu, P1, 0x73, ly=0x80 - 0x10); w = frame(cpu)
check('inside deadzone not pressed', w & 0xffff, 0)
v = scale(0, 'y'); check('inside deadzone keeps last scale = ' + hex(v), 0x10 <= v <= 0x12, True)
pad(cpu, P1, 0x73, buttons=0xffff ^ 0x1000); frame(cpu)
check('D-pad up in analog mode gives full scale', scale(0, 'y'), 0x80)
pad(cpu, P1, 0x73, lx=0x40); w = frame(cpu)
check('strafe left pressed', w & LEFT, LEFT); v = scale(0, 'x'); check('strafe scale = ' + hex(v), 0x40 <= v <= 0x44, True)
check('y scale unchanged by x', scale(0, 'y'), 0x80)
pad(cpu, P2, 0x73, ly=0xff, lx=0x80 - 0x18 - 0x2c); w = frame(cpu)
check('P2 down', w >> 16 & DOWN, DOWN); check('P2 y scale', scale(1, 'y'), 0x80)
v = scale(1, 'x'); check('P2 x scale = ' + hex(v), 0x40 <= v <= 0x50, True)
v = scale(0, 'x'); check('P1 x scale unchanged = ' + hex(v), 0x40 <= v <= 0x44, True)
pad(cpu, P2, 0xff); frame(cpu); check('P2 unplugged resets scale', scale(1, 'x'), 0x80)

# speed helpers (patched lhu at 0x80044194 / 0x800441f4)
def speed(tank, hook, value):
    cpu.wb(tank + 0x18, value & 0xff); cpu.wb(tank + 0x19, value >> 8)
    cpu.r[16] = tank; cpu.r[4], cpu.r[5] = 0x111, 0x222
    w = cpu.rw(hook); target = (w & 0x3ffffff) << 2 | 0x80000000
    cpu.run(target)
    check('helper keeps a0/a1', (cpu.r[4], cpu.r[5]), (0x111, 0x222))
    return cpu.r[2] & 0xffff
cpu.wb(DATA + 2, 0x40); cpu.wb(DATA + 4, 0x20); cpu.wb(DATA + 3, 0x80); cpu.wb(DATA + 5, 0x10)
check('P1 forward speed half', speed(0x8014a5b8, 0x80044194, 1000), 500)
check('P1 strafe speed quarter', speed(0x8014a5b8, 0x800441f4, 1000), 250)
check('P2 forward speed full', speed(0x8014a668, 0x80044194, 1000), 1000)
check('P2 strafe speed 1/8', speed(0x8014a668, 0x800441f4, 1000), 125)
check('other tank unchanged', speed(0x8014a700, 0x80044194, 1000), 1000)
# BPS patch: applying it to the original Track 01 gives the built Track 01
import hashlib
import bps
TRACK1 = 'CyberSled (USA) (Track 01).bin'
patch_path = os.path.join(ROOT, 'release', 'CyberSled (USA) (Track 01) - analog controls.bps')
original = open(os.path.join(ROOT, 'cuebin', TRACK1), 'rb').read()
built = open(os.path.join(ROOT, 'out', TRACK1), 'rb').read()
patched = bps.apply(original, open(patch_path, 'rb').read())
check('BPS patch result equals out/ Track 01', hashlib.md5(patched).hexdigest(), hashlib.md5(built).hexdigest())
try:
    bps.apply(built, open(patch_path, 'rb').read())
    refused = False
except ValueError:
    refused = True
check('BPS patch refuses a wrong source file', refused, True)
print('FAILURES:', fails)
raise SystemExit(fails != 0)
