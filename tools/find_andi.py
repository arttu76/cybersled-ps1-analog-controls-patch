"""Find andi instructions with the given masks, for example button tests.

Usage: venv/bin/python tools/find_andi.py MASK [MASK ...]
Example: venv/bin/python tools/find_andi.py 1000 4000
"""
import argparse

import game_exe

REGS = ('zero at v0 v1 a0 a1 a2 a3 t0 t1 t2 t3 t4 t5 t6 t7 '
        's0 s1 s2 s3 s4 s5 s6 s7 t8 t9 k0 k1 gp sp fp ra').split()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('mask', type=lambda t: int(t, 16), nargs='+', help='16-bit mask in hex')
    args = ap.parse_args()
    masks = set(args.mask)
    for i, w in enumerate(game_exe.words()):
        if w >> 26 == 0x0c and w & 0xffff in masks:
            print(f'{game_exe.addr(i):08x}: andi ${REGS[(w >> 16) & 31]}, ${REGS[(w >> 21) & 31]}, 0x{w & 0xffff:x}')


if __name__ == '__main__':
    main()
