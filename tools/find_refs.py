"""Find loads, stores and address calculations that use an address range.

The tool matches "lui reg, HI" followed (within 12 instructions) by a load,
store or addiu with "LO(reg)", which is how the compiler accesses globals.

Usage: venv/bin/python tools/find_refs.py START [END]
Example: venv/bin/python tools/find_refs.py 8014a554 8014a574
"""
import argparse

import game_exe

OPS = {0x09: 'addiu', 0x20: 'lb', 0x21: 'lh', 0x22: 'lwl', 0x23: 'lw', 0x24: 'lbu',
       0x25: 'lhu', 0x26: 'lwr', 0x28: 'sb', 0x29: 'sh', 0x2a: 'swl', 0x2b: 'sw', 0x2e: 'swr'}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('start', type=game_exe.hex_address, help='first address in hex')
    ap.add_argument('end', type=game_exe.hex_address, nargs='?', help='end address in hex, not included (default START+4)')
    args = ap.parse_args()
    end = args.end if args.end is not None else args.start + 4
    words = game_exe.words()
    for i, w in enumerate(words):
        op = w >> 26
        if op not in OPS:
            continue
        rs = (w >> 21) & 31
        lo = w & 0xffff
        lo = lo - 0x10000 if lo & 0x8000 else lo
        for k in range(1, 13):
            p = words[i - k]
            if p >> 26 == 0x0f and (p >> 16) & 31 == rs:     # lui rs, HI
                target = (((p & 0xffff) << 16) + lo) & 0xffffffff
                if args.start <= target < end:
                    print(f'{game_exe.addr(i):08x}: {OPS[op]:5} {target:08x}')
                break


if __name__ == '__main__':
    main()
