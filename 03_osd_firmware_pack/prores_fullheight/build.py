"""Build the shared RC31 / RC31_EN ProRes profile from the upstream archive."""
import argparse
import hashlib
from pathlib import Path
import struct
import sys
import zipfile

import open_gate as og

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / '01_state8_base'))
from kit.s9mod.card import fnv1a32

BASE = 0x10F000000
PROFILE = struct.Struct('<HH24sIII')
OP = struct.Struct('<IIII')


def source():
    with zipfile.ZipFile(HERE.parent / 'S9_0210_B_RC31.zip') as archive:
        pkg = archive.read('S9MOD.PKG')
    if hashlib.sha256(pkg).hexdigest() != '34f37acf1e96389509b7efb62ad8eb893b26dd388babf6a8acd4cd31dbad7d10':
        raise ValueError('Unexpected RC31 package')
    return pkg


def profiles(pkg):
    count = struct.unpack_from('<H', pkg, 18)[0]
    table = struct.unpack_from('<I', pkg, 24)[0]
    for index in range(count):
        pos = table + index * PROFILE.size
        key, kind, name, start, length, flags = PROFILE.unpack_from(pkg, pos)
        yield pos, key, list(OP.iter_unpack(pkg[start:start + length * OP.size]))


def layout(quality, formats):
    base = og.FIXED_BASE
    record, entries = og.recording(base)
    if len(record) != og.RATIOS:
        raise ValueError('Unexpected recording section size')
    image = bytearray(record)
    _, plan = og.mode_records()

    def hook(site, old, target, link=False):
        op = og.branch(site, target) | (int(link) << 31)
        plan.append((site, struct.pack('<I', old), struct.pack('<I', op), 'hook'))

    def emit(name, **symbols):
        start = base + len(image)
        text = (HERE / (name + '.s')).read_text()
        image.extend(og.assemble(text.format(selector=base + og.SELECTOR - start,
                                            **{k: v - start for k, v in symbols.items()})))
        image.extend(bytes(-len(image) % 8))
        return start

    for site, target in entries.items():
        hook(site, og.STOCK_HOOKS[site], target, site == og.ISP_ACTIVE_SITE)
    ratios = emit('live_ratios', resume=0x11ca8e060, native=0x11cc85d30)
    for site in (0x11cb97b00, 0x11cb97c44):
        hook(site, og.branch(site, 0x11cc85d30) | 0x80000000, ratios + 0x40, True)
    hook(0x11cbea984, 0xb9000280, emit('crop', resume=0x11cbea988))
    native = 0x11cc5fb10
    monitor = emit('monitor', native_plain=native, native_scaled=native, native_common=native)
    for site in (0x11ca83b24, 0x11ca7f568, 0x11ca883e4, 0x11ca89428, 0x11ca9730c):
        link = site != 0x11ca83b24
        hook(site, og.branch(site, native) | (int(link) << 31), monitor + (32 if link else 0), link)
    site, original = 0x11e7962a8, 0x11e783870
    hook(site, og.branch(site, original) | 0x80000000, emit('guide', original=original), True)
    refresh = emit('preview', special=0x11c972d90, quality=0x11c96d630,
                   aspect=0x11c99c890, size=0x11c99c800, fps=0x11c99ca30,
                   profile=0x11c99cdc0, last=0x11c99ce50, remaining=0x11cbb9780,
                   dirty=0x11c8c57b0, original=0x11c8c5650)
    hud, sites = og.live_view(base + len(image))
    image.extend(hud)
    for site, old, target in sites:
        hook(site, old, target)
    headers, art, _ = og.badges(base + len(image))
    image.extend(art)
    ui, sites, _ = og.display(base + len(image), headers)
    image.extend(ui)
    for site, old in [(og.OG_LABEL_LIST, '8befff97'), (og.OG_LABEL_DETAIL, 'e1ab40b9')]:
        plan.append((site, bytes.fromhex(old), sites[site], 'display'))
    plan.append((og.RING128_ADDRESS, struct.pack('<I', og.RING128_STOCK),
                 struct.pack('<I', og.RING128_PATCH), 'ring'))
    hook(0x11c9e75d4, 0x97fb781f, refresh, True)
    rows = og.quality_list(quality)
    if len(image) > og.OG_FMT or len(formats) != og.OG_LIST - og.OG_FMT:
        raise ValueError(f'Image overflow at {len(image):#x}')
    image.extend(bytes(og.OG_FMT - len(image)) + formats + rows[:-12] + quality[142*12:186*12])
    if len(image) > og.IMAGE_SIZE or image[-12:] != rows[-12:]:
        raise ValueError('Invalid quality list')
    return bytes(image), plan


def combine(pkg):
    ops = next(ops for _, key, ops in profiles(pkg) if key == 11)
    image, plan = layout(*(pkg[start:start+size] for _, _, start, size in ops[:2]))
    words = []
    for addr, old, new, _ in plan:
        for off in range(0, len(old), 4):
            a, b = (struct.unpack_from('<I', data, off)[0] for data in (old, new))
            if a != b:
                words.append((0x101, addr + off - BASE, a, b))
    # Retain native checks and redirect the two menu tables inside the same arena.
    for kind, delta, old, new in ops[2:]:
        if BASE + delta in (0x11C99E7D0, 0x11C99E7F8):
            new = 0x7100281F
        elif new in (0x1e5b4000, 0x1e5b5f00):
            new = 0x1e5b4000 + (og.OG_LIST if new == 0x1e5b4000 else og.OG_FMT)
        words.append((kind, delta, old, new))
    targets = {op[1] for op in words}
    if len(targets) != len(words):
        raise ValueError('Duplicate target')
    for _, key, other in profiles(pkg):
        if key != 11:
            for kind, delta, _, value in other:
                for offset in range(delta, delta + (value if kind == 2 else 4), 4):
                    if offset in targets or og.FIXED_BASE <= BASE + offset < og.FIXED_BASE + og.IMAGE_SIZE:
                        raise ValueError(f'Conflict with profile {key} at {BASE+offset:#x}')
    # Repack all operation lists and relocate the shared LogC3 blobs once.
    result = bytearray(pkg[:680])
    blobs = bytearray()
    offsets = {}
    for at, key, other in profiles(pkg):
        if key == 11:
            other = [(2, og.FIXED_BASE - BASE, 0, len(image)), *words]
        struct.pack_into('<II', result, at + 28, len(result), len(other))
        for kind, delta, old, new in other:
            if kind == 2:
                if old not in offsets:
                    offsets[old] = len(blobs)
                    blobs.extend(image if key == 11 else pkg[old:old+new])
                old = offsets[old]
            result.extend(OP.pack(kind, delta, old, new))
    struct.pack_into('<I', result, 28, len(result))
    for off in range(680, len(result), 16):
        kind, _, start, _ = OP.unpack_from(result, off)
        if kind == 2:
            struct.pack_into('<I', result, off + 8, start + len(result))
    result.extend(blobs)
    struct.pack_into('<II', result, 8, len(result), fnv1a32(result[32:]))
    return bytes(result)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    args = parser.parse_args()
    data = combine(source())
    args.directory.mkdir(exist_ok=True)
    with (args.directory / 'S9MOD.PKG').open('xb') as output:
        output.write(data)
