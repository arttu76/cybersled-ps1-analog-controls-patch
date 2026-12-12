"""List or extract files from the ISO 9660 file system of a Mode 2 disc track.

Usage:
    venv/bin/python tools/iso_files.py                      list all files
    venv/bin/python tools/iso_files.py /SLUS_000.08 OUTFILE  extract one file

By default the tool reads Track 01 in cuebin/. Use --bin to read another track.
"""
import argparse
import os
import struct
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
TRACK1 = os.path.join(ROOT, 'cuebin', 'CyberSled (USA) (Track 01).bin')
SECTOR = 2352
DATA_OFFSET = 24          # Mode 2 Form 1: sync 12 + header 4 + subheader 8
DATA_SIZE = 2048


class Image:
    def __init__(self, path=TRACK1):
        self.f = open(path, 'rb')

    def sector(self, lba):
        self.f.seek(lba * SECTOR)
        return self.f.read(SECTOR)[DATA_OFFSET:DATA_OFFSET + DATA_SIZE]

    def read(self, lba, size):
        count = (size + DATA_SIZE - 1) // DATA_SIZE
        return b''.join(self.sector(lba + i) for i in range(count))[:size]

    def _walk(self, lba, size, path):
        data = self.read(lba, size)
        o = 0
        while o < len(data):
            length = data[o]
            if length == 0:                       # rest of this sector is padding
                o = (o // DATA_SIZE + 1) * DATA_SIZE
                continue
            extent, = struct.unpack('<I', data[o + 2:o + 6])
            fsize, = struct.unpack('<I', data[o + 10:o + 14])
            flags = data[o + 25]
            name = data[o + 33:o + 33 + data[o + 32]].decode('latin1')
            if name not in ('\0', '\1'):          # skip "." and ".."
                full = path + '/' + name.split(';')[0]
                if flags & 2:
                    yield from self._walk(extent, fsize, full)
                else:
                    yield full, extent, fsize
            o += length

    def files(self):
        pvd = self.sector(16)
        root = pvd[156:156 + 34]
        lba, = struct.unpack('<I', root[2:6])
        size, = struct.unpack('<I', root[10:14])
        return list(self._walk(lba, size, ''))

    def find(self, name):
        for path, lba, size in self.files():
            if path.upper() == name.upper():
                return lba, size
        raise KeyError(f'{name} is not on the disc')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('name', nargs='?', help='file to extract, for example /SLUS_000.08')
    ap.add_argument('outfile', nargs='?', help='where to write the extracted file')
    ap.add_argument('--bin', default=TRACK1, help='disc track to read (default: Track 01 in cuebin/)')
    args = ap.parse_args()
    if not os.path.exists(args.bin):
        sys.exit(f'{args.bin} was not found. Put the disc image in cuebin/ (see cuebin/readme.txt).')
    img = Image(args.bin)
    if args.name is None:
        for path, lba, size in img.files():
            print(f'{path:28} lba {lba:7} size {size:9}')
        return
    if args.outfile is None:
        ap.error('give OUTFILE to extract a file')
    try:
        lba, size = img.find(args.name)
    except KeyError as e:
        sys.exit(str(e.args[0]))
    with open(args.outfile, 'wb') as f:
        f.write(img.read(lba, size))
    print(f'wrote {size} bytes to {args.outfile}')


if __name__ == '__main__':
    main()
