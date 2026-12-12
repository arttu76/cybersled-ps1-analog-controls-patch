"""Create and apply BPS patches.

BPS is a common patch format for disc and ROM images. Floating IPS (Flips) and
Rom Patcher JS can apply it. A BPS patch stores CRC32 checksums of the source
file and the result, so a patcher refuses a wrong source file.

The encoder uses only the SourceRead and TargetRead actions. That is enough
for a patch that changes bytes in place and keeps the file size.
"""
import zlib

SOURCE_READ, TARGET_READ, SOURCE_COPY, TARGET_COPY = range(4)


def _number(n):
    out = bytearray()
    while True:
        x = n & 0x7f
        n >>= 7
        if n == 0:
            out.append(0x80 | x)
            return bytes(out)
        out.append(x)
        n -= 1


def _read_number(data, pos):
    value, shift = 0, 1
    while True:
        x = data[pos]
        pos += 1
        value += (x & 0x7f) * shift
        if x & 0x80:
            return value, pos
        shift <<= 7
        value += shift


def create(source, target, metadata=b''):
    if len(source) != len(target):
        raise ValueError('this encoder needs source and target of the same size')
    out = bytearray(b'BPS1')
    out += _number(len(source)) + _number(len(target)) + _number(len(metadata)) + metadata
    pos, size = 0, len(target)

    def action(kind, length):
        out.extend(_number(((length - 1) << 2) | kind))

    while pos < size:
        start = pos
        while pos < size and source[pos] == target[pos]:
            pos += 1
        if pos > start:
            action(SOURCE_READ, pos - start)
        start = pos
        # end a changed run only at 8 equal bytes, so short gaps stay in it
        while pos < size and source[pos:pos + 8] != target[pos:pos + 8]:
            pos += 1
        while pos < size and source[pos] != target[pos]:
            pos += 1
        if pos > start:
            action(TARGET_READ, pos - start)
            out += target[start:pos]
    out += zlib.crc32(source).to_bytes(4, 'little')
    out += zlib.crc32(target).to_bytes(4, 'little')
    out += zlib.crc32(out).to_bytes(4, 'little')
    return bytes(out)


def apply(source, patch):
    if patch[:4] != b'BPS1':
        raise ValueError('not a BPS patch')
    if zlib.crc32(patch[:-4]) != int.from_bytes(patch[-4:], 'little'):
        raise ValueError('the patch file is damaged')
    if zlib.crc32(source) != int.from_bytes(patch[-12:-8], 'little'):
        raise ValueError('the source file is not the expected file')
    pos = 4
    source_size, pos = _read_number(patch, pos)
    target_size, pos = _read_number(patch, pos)
    meta_size, pos = _read_number(patch, pos)
    pos += meta_size
    if source_size != len(source):
        raise ValueError('the source file has the wrong size')
    target = bytearray()
    source_rel = target_rel = 0
    end = len(patch) - 12
    while pos < end:
        data, pos = _read_number(patch, pos)
        kind, length = data & 3, (data >> 2) + 1
        if kind == SOURCE_READ:
            target += source[len(target):len(target) + length]
        elif kind == TARGET_READ:
            target += patch[pos:pos + length]
            pos += length
        else:
            d, pos = _read_number(patch, pos)
            delta = -(d >> 1) if d & 1 else d >> 1
            if kind == SOURCE_COPY:
                source_rel += delta
                target += source[source_rel:source_rel + length]
                source_rel += length
            else:
                target_rel += delta
                for _ in range(length):
                    target.append(target[target_rel])
                    target_rel += 1
    if len(target) != target_size or zlib.crc32(target) != int.from_bytes(patch[-8:-4], 'little'):
        raise ValueError('the result does not have the expected checksum')
    return bytes(target)
