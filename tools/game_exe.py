"""Shared access to the original game executable for the analysis tools.

The executable is extracted from Track 01 to work/SLUS.exe the first time a
tool needs it.
"""
import os
import struct
import sys

from iso_files import ROOT, TRACK1, Image

EXE_NAME = '/SLUS_000.08'
EXE_PATH = os.path.join(ROOT, 'work', 'SLUS.exe')
LOAD = 0x80030000          # t_addr in the PS-X EXE header
HEADER = 0x800


def load():
    """Return the executable's text section as bytes, loaded at LOAD."""
    if not os.path.exists(EXE_PATH):
        if not os.path.exists(TRACK1):
            sys.exit(f'{TRACK1} was not found. Put the disc image in cuebin/ (see cuebin/readme.txt).')
        img = Image()
        os.makedirs(os.path.dirname(EXE_PATH), exist_ok=True)
        with open(EXE_PATH, 'wb') as f:
            f.write(img.read(*img.find(EXE_NAME)))
    with open(EXE_PATH, 'rb') as f:
        data = f.read()
    assert data[:8] == b'PS-X EXE', EXE_PATH
    return data[HEADER:]


def words():
    """Return the text section as a tuple of 32-bit little-endian words."""
    data = load()
    n = len(data) // 4
    return struct.unpack(f'<{n}I', data[:n * 4])


def addr(index):
    return LOAD + 4 * index


def hex_address(text):
    value = int(text, 16)
    if not LOAD <= value < 0x80200000:
        raise ValueError(f'{text} is not a RAM address')
    return value
