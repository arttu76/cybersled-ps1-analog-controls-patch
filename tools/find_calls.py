"""Find the jal and j instructions that call or jump to an address.

Usage: venv/bin/python tools/find_calls.py ADDRESS [ADDRESS ...]
Example: venv/bin/python tools/find_calls.py 80034ac8
"""
import argparse

import game_exe


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('address', type=game_exe.hex_address, nargs='+', help='target address in hex')
    args = ap.parse_args()
    words = game_exe.words()
    for target in args.address:
        field = (target >> 2) & 0x3ffffff
        hits = [f'{game_exe.addr(i):08x} {"jal" if w >> 26 == 3 else "j"}'
                for i, w in enumerate(words) if w >> 26 in (2, 3) and w & 0x3ffffff == field]
        print(f'{target:08x}: ' + (', '.join(hits) if hits else 'no calls'))


if __name__ == '__main__':
    main()
