"""Check the disc image in cuebin/ against cuebin/checksums.md5.

Usage: python tools/check_image.py
"""
import argparse
import hashlib
import os
import sys

from iso_files import ROOT

CUEBIN = os.path.join(ROOT, 'cuebin')
SUMS = os.path.join(CUEBIN, 'checksums.md5')


def expected():
    sums = {}
    with open(SUMS, encoding='utf-8') as f:
        for line in f:
            if line.strip():
                digest, name = line.rstrip('\n').split(None, 1)
                sums[name.lstrip('*')] = digest
    return sums


def md5(path):
    h = hashlib.md5()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def check(name):
    """Return None if the file is correct, else a message."""
    path = os.path.join(CUEBIN, name)
    if not os.path.exists(path):
        return f'{name}: missing'
    if md5(path) != expected()[name]:
        return f'{name}: wrong checksum (not the expected CyberSled (USA) image)'
    return None


def main():
    argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter).parse_args()
    errors = [e for e in (check(n) for n in expected()) if e]
    for e in errors:
        print(e)
    if errors:
        sys.exit(f'{len(errors)} of {len(expected())} files are not correct.')
    print(f'All {len(expected())} files are correct.')


if __name__ == '__main__':
    main()
