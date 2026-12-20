"""Offline, snapshot-bound DC-S9 0210 English OSD and open-gate integration."""
import hashlib
from pathlib import Path
import struct
import sys
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / '01_state8_base'))
sys.path.insert(0, str(ROOT / '02_sd_autostart_packs/prores_og/src'))
from kit.s9mod.card import fnv1a32
import open_gate as og

ARCHIVE = '93202c28d34550c3494d88a8bef77855f3359c6ffcadc68de99a126c161c482a'
BASE = 0x10F000000
PROFILE = struct.Struct('<HH24sIII')
OP = struct.Struct('<IIII')
TEXT, END = 15956, 17794


def source():
    archive = next(HERE.parent.glob('*.zip'))
    if hashlib.sha256(archive.read_bytes()).hexdigest() != ARCHIVE:
        raise ValueError('Unexpected upstream OSD version')
    with zipfile.ZipFile(archive) as z:
        return {Path(n).name: z.read(n) for n in z.namelist() if '/卡配置B_' in n}


def english(core):
    """Use only the existing ASCII font. Preserve all offsets and code."""
    result = bytearray(core)
    labels = (HERE / 'labels.txt').read_bytes().splitlines()
    original = core[TEXT:END].split(b'\0')
    if len(labels) != 114 or len(original) != 115 or original[-1]:
        raise ValueError('Invalid string count')
    pos = TEXT
    for index, (label, slot) in enumerate(zip(labels, original)):
        if not label or len(label) > len(slot) or not all(32 <= c <= 126 for c in label):
            raise ValueError(f'Invalid translation at line {index + 1}')
        result[pos:pos + len(slot)] = label.ljust(len(slot), b'\0')
        pos += len(slot) + 1
    struct.pack_into('<I', result, 8, fnv1a32(result[64:]))
    return bytes(result)


def profiles(pkg):
    count = struct.unpack_from('<H', pkg, 18)[0]
    table = struct.unpack_from('<I', pkg, 24)[0]
    for index in range(count):
        pos = table + index * PROFILE.size
        key, kind, name, start, length, flags = PROFILE.unpack_from(pkg, pos)
        yield pos, key, list(OP.iter_unpack(pkg[start:start + length * OP.size]))


def merged_layout(pkg):
    """Keep the recording and display code fixed. Move only the two menu tables."""
    image, plan = og.fixed_layout()
    _, key, ops = list(profiles(pkg))[14]
    if key != 11 or [op[0] for op in ops[:2]] != [2, 2]:
        raise ValueError('Unexpected ProRes profile')
    quality, formats = [pkg[start:start + size] for _, _, start, size in ops[:2]]
    # OG removes five unsupported donor entries from the first 142 rows.
    # Append the 43 upstream All-I entries and the original terminator.
    base_rows = og.quality_list(quality)
    if base_rows != image[og.OG_LIST:og.OG_LIST + len(base_rows)] or formats != image[og.OG_FMT:og.OG_LIST]:
        raise ValueError('Upstream tables no longer match OG')
    rows = base_rows[:-12] + quality[142 * 12:186 * 12]
    if len(rows) != 181 * 12 or rows[-12:] != base_rows[-12:]:
        raise ValueError('Unexpected quality list')
    fmt, listing = 0x1200, 0x1250
    if any(image[fmt:og.OG_FMT]) or listing + len(rows) > len(image):
        raise ValueError('Menu space unavailable')
    merged = (image[:fmt] + formats + rows).ljust(len(image), b'\0')
    targets = {og.FIXED_BASE + og.OG_FMT: fmt, og.FIXED_BASE + og.OG_LIST: listing}
    records = []
    for va, old, new, label in plan:
        if label in ('alli_add', 'prores_add'):
            new = struct.pack('<Q', og.FIXED_BASE + targets[int.from_bytes(new, 'little')])
        records.append((va, old, new, label))
    return merged, records


def combine(pkg, before):
    """Use checked word operations for scratch so reverse restore preserves its exact contents."""
    image, plan = merged_layout(pkg)
    if len(before) != len(image) or (any(before) and any(
        (v ^ 0xffffffff).bit_count() > 4 for v, in struct.iter_unpack('<I', before)
    )):
        raise ValueError('Unexpected scratch snapshot')
    records = [(og.FIXED_BASE, before, image, 'image'), *plan]
    replacements = []
    for address, old, new, name in records:
        for off in range(0, len(old), 4):
            a, b = (struct.unpack_from('<I', data, off)[0] for data in (old, new))
            # The original HEVC reference must remain read-only.
            if name != 'stock HEVC':
                replacements.append((0x101, address + off - BASE, a, b))
    targets = {op[1] for op in replacements}
    if len(targets) != len(replacements):
        raise ValueError('Overlapping OG records')
    table = list(profiles(pkg))
    if len(table) != 17 or table[14][1] != 11 or table[15][1] != 26:
        raise ValueError('Unknown profile directory')
    result = bytearray(pkg[:760])
    for pos, key, ops in table:
        if key == 11:
            ops = replacements
        elif any(op[0] & 255 != 1 or op[1] in targets for op in ops):
            raise ValueError(f'Conflicting profile {key}')
        struct.pack_into('<II', result, pos + 28, len(result), len(ops))
        result.extend(b''.join(OP.pack(*op) for op in ops))
    struct.pack_into('<I', result, 28, len(result))
    struct.pack_into('<II', result, 8, len(result), fnv1a32(result[32:]))
    return bytes(result)


def checked_action(read, image, plan, before):
    """Host-side specification for the missing on-camera transition guard."""
    guards = [(va, old) for va, old, _, tag in plan if tag == 'stock HEVC']
    for va, old in guards:
        if read(va, len(old)) != old:
            return 'refuse'
    states = [(og.FIXED_BASE, before, image)]
    states.extend((va, old, new) for va, old, new, tag in plan if tag != 'stock HEVC')
    current = [read(va, len(old)) for va, old, _ in states]
    if current == [old for _, old, _ in states]:
        return 'enable'
    if current == [new for _, _, new in states]:
        return 'restore'
    return 'refuse'
