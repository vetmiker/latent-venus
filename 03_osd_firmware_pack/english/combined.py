"""Add open gate to the upstream DC-S9 0210 OSD profile package."""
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
sys.path.insert(0, str(HERE.parent / 'q_restart'))
import restart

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
    """Use only the 8 KiB range owned by upstream's ProRes reset."""
    _, key, ops = list(profiles(pkg))[14]
    if key != 11 or [op[0] for op in ops[:2]] != [2, 2]:
        raise ValueError('Unexpected ProRes profile')
    base = BASE + ops[0][1]
    if base != 0x11E5B4000:
        raise ValueError('Unexpected ProRes scratch address')
    image, plan = og.fixed_layout(base)
    quality, formats = [pkg[start:start + size] for _, _, start, size in ops[:2]]
    rows = og.quality_list(quality)
    if rows != image[og.OG_LIST:og.OG_LIST + len(rows)] or formats != image[og.OG_FMT:og.OG_LIST]:
        raise ValueError('Upstream tables no longer match OG')
    # Preserve all 43 All-I rows and the terminator after the OG rows.
    image = image[:og.OG_LIST] + rows[:-12] + quality[142 * 12:186 * 12]
    if len(image) > 0x2000 or image[-12:] != rows[-12:]:
        raise ValueError('Invalid ProRes table')
    # Unused gap between live-view code and the format table. Publish the
    # callback last, after all quality descriptors and pointers are ready.
    site, offset = 0x11c9e75d4, 0x1200
    start = base + offset
    calls = dict(selector=base + 0x4f0, special=0x11c972d90, quality=0x11c96d630,
                 aspect=0x11c99c890, size=0x11c99c800, fps=0x11c99ca30,
                 profile=0x11c99cdc0, last=0x11c99ce50, remaining=0x11cbb9780,
                 dirty=0x11c8c57b0, original=0x11c8c5650)
    code = og.assemble((HERE / 'preview.s').read_text().format(
        **{name: addr - start for name, addr in calls.items()}))
    end = offset + len(code)
    if end > og.OG_FMT or any(image[offset:end]):
        raise ValueError('No room for preview refresh')
    image = image[:offset] + code + image[end:]
    plan += ((site, bytes.fromhex('1f78fb97'),
                 struct.pack('<I', og.branch(site, start) | 0x80000000), 'preview'),)
    return base, image, plan


def combine(pkg):
    base, image, plan = merged_layout(pkg)
    entries = list(profiles(pkg))
    # One native bulk copy followed by native checked word operations.
    # The HEVC reference is read-only. The preview callback follows the menu pointers.
    words = []
    for addr, old, new, label in plan:
        if label == 'stock HEVC':
            continue
        for off in range(0, len(old), 4):
            a, b = (struct.unpack_from('<I', data, off)[0] for data in (old, new))
            if a != b:
                words.append((0x101, addr + off - BASE, a, b))
    targets = {op[1] for op in words}
    if len(targets) != len(words):
        raise ValueError('Overlapping OG records')
    result = bytearray(pkg[:PROFILE.unpack_from(pkg, entries[0][0])[3]])
    for pos, key, ops in entries:
        if key == 11:
            result[pos + 3] = 1  # Native boot default, independent of saved toggles.
            bulk = len(result)
            ops = [(2, base - BASE, 0, len(image)), *words]
        elif any(t & 255 != 1 or v in targets or base <= BASE + v < base + 0x2000
                 for t, v, _, _ in ops):
            raise ValueError(f'Conflicting profile {key}')
        struct.pack_into('<II', result, pos + 28, len(result), len(ops))
        result.extend(b''.join(OP.pack(*op) for op in ops))
    struct.pack_into('<I', result, bulk + 8, len(result))
    struct.pack_into('<I', result, 28, len(result))
    result.extend(image)
    struct.pack_into('<II', result, 8, len(result), fnv1a32(result[32:]))
    return bytes(result)


def build(*, english_labels=False):
    files = source()
    # Only OG is boot-enabled. A cached settings header doesn't prove that
    # the firmware sites survived. Re-run native preflight and boot apply.
    core = bytearray(restart.candidate(files['S9CORE.BIN']))
    if struct.unpack_from('<I', core, 0x2dc)[0] != 0x54000820:
        raise ValueError('Unexpected startup cache check')
    struct.pack_into('<I', core, 0x2dc, og.branch(0x2dc, 0x2e0))
    core = restart.seal(core)
    if english_labels:
        core = english(core)
    pkg = combine(files['S9MOD.PKG'])
    if [key for pos, key, _ in profiles(pkg) if pkg[pos+3]] != [11]:
        raise ValueError('Only the ProRes profile should start automatically')
    loader = restart.loader(files['S9AUTO.BIN'], core)
    for name, data in [('S9MOD.PKG', pkg), ('S9CORE.BIN', bytes(core)), ('S9AUTO.BIN', loader)]:
        def stamp(blob):
            return f'{len(blob):5} B  {hashlib.sha256(blob).hexdigest()}'.encode()
        if files['S9MOD.TXT'].count(stamp(files[name])) != 1:
            raise ValueError('Unexpected manifest')
        files['S9MOD.TXT'] = files['S9MOD.TXT'].replace(stamp(files[name]), stamp(data))
        files[name] = data
    return files


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='Build upstream OSD with ProRes open gate')
    parser.add_argument('directory', type=Path)
    parser.add_argument('--english', action='store_true', help='Use English OSD labels')
    args = parser.parse_args()
    out = args.directory
    package = build(english_labels=args.english)
    out.mkdir()
    for filename, contents in package.items():
        (out / filename).write_bytes(contents)
