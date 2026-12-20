"""Experimental DC-S9 0210 English OSD and open-gate integration."""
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


def combine(pkg):
    """Use checked word operations for scratch so reverse restore preserves its exact contents."""
    image, plan = merged_layout(pkg)
    before = bytes(len(image))  # Filled in resident RAM at boot.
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


def build():
    files = source()
    image, plan = merged_layout(files['S9MOD.PKG'])
    pkg = combine(files['S9MOD.PKG'])
    core = bytearray(english(files['S9CORE.BIN']))
    [(hevc, ref)] = [(va, old) for va, old, _, tag in plan if tag == 'stock HEVC']
    entries = list(profiles(pkg))
    if len(pkg) + 12 > 0x2e000 or any(pkg[pos + 3] for pos, _, _ in entries):
        raise ValueError('Invalid package size or direct boot operations')
    slots = struct.unpack_from('<I', pkg, entries[14][0] + 28)[0] + 8
    offset = len(core)
    core.extend(og.assemble((HERE / 'guard.s').read_text().format(
        offset=offset, size=len(pkg), slots=slots, scratch=og.FIXED_BASE,
        words=len(image)//4, base=BASE, hevc=hevc, refwords=len(ref)//4,
        reference=','.join(map(str, ref)), header=','.join(map(str, pkg[:32])))))
    if len(core) > 49152:
        raise ValueError('Core too large')
    for site, expected, target in [
        (0x298, 0x52800029, offset), (0xfb8, 0xd10083ff, offset + 4),
        (0x101c, 0xd10083ff, offset + 8), (0x14f8, 0xd100c3ff, offset + 12),
        (0x141c, 0xd10083ff, offset + 16),
        # Reset no longer owns the previous bulk ProRes table area.
        (0x15b4, 0xd2880000, 0x15d4),
    ]:
        if struct.unpack_from('<I', core, site)[0] != expected:
            raise ValueError(f'Unexpected core instruction at {site:#x}')
        struct.pack_into('<I', core, site, og.branch(site, target))
    struct.pack_into('<II', core, 4, len(core) - 64, fnv1a32(core[64:]))
    for name, data in [('S9MOD.PKG', pkg), ('S9CORE.BIN', bytes(core))]:
        def stamp(blob):
            return f'{len(blob):5} B  {hashlib.sha256(blob).hexdigest()}'.encode()
        if files['S9MOD.TXT'].count(stamp(files[name])) != 1:
            raise ValueError('Unexpected manifest')
        files['S9MOD.TXT'] = files['S9MOD.TXT'].replace(stamp(files[name]), stamp(data))
        files[name] = data
    return files


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='Stage experimental English OSD in a new directory')
    parser.add_argument('directory', type=Path)
    out = parser.parse_args().directory
    package = build()
    out.mkdir()
    for filename, contents in package.items():
        (out / filename).write_bytes(contents)
