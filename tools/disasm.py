"""Disassemble the original game executable.

Usage: venv/bin/python tools/disasm.py ADDRESS [COUNT]
Example: venv/bin/python tools/disasm.py 80034ac8 100
"""
import argparse

import capstone

import game_exe


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('address', type=game_exe.hex_address, help='start address in hex')
    ap.add_argument('count', type=int, nargs='?', default=32, help='number of instructions (default 32)')
    args = ap.parse_args()
    data = game_exe.load()
    md = capstone.Cs(capstone.CS_ARCH_MIPS, capstone.CS_MODE_MIPS32 | capstone.CS_MODE_LITTLE_ENDIAN)
    for i in range(args.count):
        a = args.address + 4 * i
        o = a - game_exe.LOAD
        w = data[o:o + 4]
        if len(w) < 4:
            break
        ins = next(md.disasm(w, a), None)
        text = f'{ins.mnemonic} {ins.op_str}' if ins else '??'
        print(f'{a:08x}: {w[::-1].hex()}  {text}')


if __name__ == '__main__':
    main()
