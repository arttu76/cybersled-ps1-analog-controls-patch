"""List the BIOS call stubs in the executable.

A stub is "li t2, 0xA0/0xB0/0xC0 ; jr t2 ; li t1, FUNCTION".

Usage: venv/bin/python tools/find_bios_calls.py
"""
import argparse

import game_exe


def main():
    argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter).parse_args()
    words = game_exe.words()
    for i in range(len(words) - 2):
        if (words[i] in (0x240a00a0, 0x240a00b0, 0x240a00c0)
                and words[i + 1] == 0x01400008 and words[i + 2] >> 16 == 0x2409):
            print(f'{game_exe.addr(i):08x}: BIOS {words[i] & 0xff:02X}h:{words[i + 2] & 0xffff:02X}h')


if __name__ == '__main__':
    main()
