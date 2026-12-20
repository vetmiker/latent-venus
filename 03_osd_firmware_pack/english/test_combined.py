"""Exercise the unmodified upstream ARM64 profile engine offline."""
import argparse
import struct
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM
from unicorn.arm64_const import (UC_ARM64_REG_X23, UC_ARM64_REG_X27, UC_ARM64_REG_X20, UC_ARM64_REG_X25,
                                UC_ARM64_REG_X0, UC_ARM64_REG_X19, UC_ARM64_REG_X21,
                                UC_ARM64_REG_X22, UC_ARM64_REG_X28, UC_ARM64_REG_SP,
                                UC_ARM64_REG_LR, UC_ARM64_REG_PC)
import combined as c
import test_loader

if not __debug__:
    raise SystemExit('Assertions required')
parser = argparse.ArgumentParser()
parser.add_argument('--capture', help='Optional DC-S9 stock capture directory')
args = parser.parse_args()
source = c.source()
files = c.build()
translated = c.build(english_labels=True)
core = files['S9CORE.BIN']
pkg = files['S9MOD.PKG']
original = source['S9MOD.PKG']
scratch, image, plan = c.merged_layout(original)
assert len(core) - 64 == struct.unpack_from('<I', core, 4)[0]
assert c.fnv1a32(core[64:]) == struct.unpack_from('<I', core, 8)[0]
q_only = c.restart.candidate(source['S9CORE.BIN'])
assert core[12:0x2dc] == q_only[12:0x2dc] and core[0x2e0:] == q_only[0x2e0:]
for package in (files, translated):
    loader = package['S9AUTO.BIN']
    test_loader.verify(loader, package['S9CORE.BIN'])
    assert loader == c.restart.loader(source['S9AUTO.BIN'], package['S9CORE.BIN'])
    assert struct.unpack_from('<II', loader, 4) == (len(loader)-16, c.fnv1a32(loader[16:]))
assert translated['S9MOD.PKG'] == pkg
assert set(files) == {'S9AUTO.BIN', 'S9CORE.BIN', 'S9MOD.PKG', 'S9MOD.TXT'}
# No standalone workspace writes, old menu pointers or stale companion file.
for _, _, ops in c.profiles(pkg):
    for op, delta, _, value in ops:
        addr = c.BASE + delta
        size = value if op == 2 else 4
        assert addr + size <= c.og.FIXED_BASE or addr >= c.og.FIXED_BASE + c.og.IMAGE_SIZE
for _, _, new, label in plan:
    if label in ('alli_add', 'prores_add'):
        assert scratch <= int.from_bytes(new, 'little') < scratch + len(image)
assert b'S9OG.DAT' not in files['S9AUTO.BIN']
print('PASS no standalone OG files, targets or menu pointers')
for i, (a, b) in enumerate(zip(core, translated['S9CORE.BIN'], strict=True)):
    assert a == b or 8 <= i < 12 or c.TEXT <= i < c.END
assert len(pkg) <= 0x2e000 and struct.unpack_from('<I', pkg, 8)[0] == len(pkg)
for data, start, off in [(translated['S9CORE.BIN'], 64, 8), (pkg, 32, 12)]:
    assert c.fnv1a32(data[start:]) == struct.unpack_from('<I', data, off)[0]
rows = list(struct.iter_unpack('<III', image[c.og.OG_LIST:]))
assert [q for q, fmt, area in rows if fmt == 9 and area == 0][:3] == [0x1db, 0x1d4, 0x1d8]
assert rows[-44:] == list(struct.iter_unpack('<III', original[0xbbf8+142*12:0xbbf8+186*12]))
profiles = list(c.profiles(pkg))
for (_, key, ops), (_, old_key, old_ops) in zip(profiles, c.profiles(original), strict=True):
    assert key == old_key and (key == 11 or ops == old_ops)
if args.capture:
    for va, old, _, _ in plan:
        path = c.Path(args.capture) / hex(va)
        if va == 0x11c9e75d4 and not path.exists():
            # The earlier service capture predates the extra UI call site.
            dump = c.Path(args.capture).parent / 'ramdump/full/p06_full.bin'
            with dump.open('rb') as f:
                f.seek(va - 0x11c336000)
                assert f.read(4) == old
        else:
            assert path.read_bytes() == old, hex(va)
    print('PASS all OG firmware sites match the camera capture')

u = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
mapped = set()


def put(addr, data):
    for page in range(addr & ~4095, addr + len(data), 4096):
        if page not in mapped:
            u.mem_map(page, 4096)
            mapped.add(page)
    u.mem_write(addr, data)


base = 0x1195bf000
end = base + 0x60000
put(base, translated["S9CORE.BIN"])
put(base + 0x20000, pkg)
put(base + 0x10000, bytes(4096))
put(base + 0x18000, bytes(4096))
put(end - 4096, bytes(8192))
put(scratch, bytes(0x2000))
put(0x11c339188, bytes.fromhex('c0035fd6'))  # external cache service
for va, old, _, _ in plan:
    put(va, old)
for idx in (15, 16):
    for _, delta, old, _ in profiles[idx][2]:
        put(c.BASE + delta, struct.pack('<I', old))


def call(entry, index=0):
    for reg, value in [(UC_ARM64_REG_SP, end), (UC_ARM64_REG_LR, end),
                       (UC_ARM64_REG_X19, base + 0x10000), (UC_ARM64_REG_X21, base),
                       (UC_ARM64_REG_X22, base + 0x20000), (UC_ARM64_REG_X0, index),
                       (UC_ARM64_REG_X28, base + 0x18000)]:
        u.reg_write(reg, value)
    u.emu_start(base + entry, end, count=3000000)
    assert u.reg_read(UC_ARM64_REG_PC) == end
    return u.reg_read(UC_ARM64_REG_X0)


def check(active, nr=None):
    if nr is None:
        nr = active
    assert u.mem_read(scratch, len(image)) == (image if active else bytes(len(image)))
    for va, old, new, _ in plan:
        assert u.mem_read(va, len(old)) == (new if active else old), hex(va)
    for _, delta, old, new in profiles[15][2]:
        assert u.mem_read(c.BASE + delta, 4) == struct.pack('<I', new if nr else old)


assert call(0xdbc) == 0  # upstream profile directory
put(base + 0x18410, struct.pack('<I', 1))  # suppress external config writes
put(base + 0x18418, struct.pack('<I', 3))  # saved OG and S1
put(base + 0x1bb4, bytes.fromhex('c0035fd6'))  # mock SD config save
check(False)
call(0x1f38)
check(True)
for idx in range(14):
    for _, delta, old, _ in profiles[idx][2]:
        put(c.BASE + delta, struct.pack('<I', old))
    assert call(0xf60, idx) == call(0xfb8, idx) == 0
    check(True)
    assert call(0x101c, idx) == call(0x1080, idx) == 0
check(True)
assert call(0x14f8) == 0
check(False)
print('PASS saved OG + S1, 14 video profiles, upstream Reset All and 43 All-I rows')


def boot_memory(data, saved=3, cached=False, stop=0x41c):
    put(scratch, data)
    put(base + 0x10000, bytes(4096))
    put(base + 0x18000, bytes(4096))
    if cached:
        magic = 0x53394f53
        put(base + 0x18480, struct.pack('<7I', magic, 0, saved, 0, 0, magic ^ saved, magic))
    u.reg_write(UC_ARM64_REG_SP, end)
    u.reg_write(UC_ARM64_REG_X19, base + 0x10000)
    u.reg_write(UC_ARM64_REG_X21, base)
    u.reg_write(UC_ARM64_REG_X22, base + 0x20000)
    u.reg_write(UC_ARM64_REG_X23, len(pkg))
    u.ctl_flush_tb()
    u.emu_start(base + 0x214, base + stop, count=2000000)
    assert u.reg_read(UC_ARM64_REG_PC) == base + stop
    if stop != 0x41c:
        return
    assert call(0xdbc)  ==  0
    put(base + 0x18418, struct.pack('<I', saved))
    call(0x1f38)
    check(True, bool(saved & 2))


# Saved OG and S1 bits, nonzero padding and selective P06 retention.
for cached in (False, True):
    for saved in range(4):
        for mem in (bytes(len(image)), b'\xff' * len(image), image):
            for retained in ('none', 'P06', 'all'):
                for va, old, new, _ in plan:
                    keep = retained == 'all' or (retained == 'P06' and 0x11c336000 <= va < 0x11e5aa2d0)
                    put(va, new if keep else old)
                boot_memory(mem, saved, cached)
                assert call(0x14f8) == 0
                check(False)
print('PASS all 72 boot combinations and resets')
# A bad checksum or a conflicting target must fail before publishing OG.
blank = bytes(len(image))
put(base + 0x20000 + len(pkg) - 1, bytes([pkg[-1] ^ 1]))
boot_memory(blank, cached=True, stop=0x624)
check(False)
put(base + 0x20000, pkg)
for _, delta, old, new in profiles[14][2][1:]:
    foreign = next(v for v in range(3) if v not in (old, new))
    addr = c.BASE + delta
    put(addr, struct.pack('<I', foreign))
    boot_memory(blank, cached=True, stop=0x63c)
    assert u.mem_read(addr, 4) == struct.pack('<I', foreign)
    put(addr, struct.pack('<I', old))
    check(False)
print('PASS checksum failure and', len(profiles[14][2])-1, 'conflicting targets')
boot_memory(image)
for qid, resource in [(0x1db, 0x3d39), (0x1d4, 0x3d3c), (0x1d8, 0x46b2)]:
    u.reg_write(UC_ARM64_REG_X22, qid)
    u.reg_write(UC_ARM64_REG_X0, 64)
    u.ctl_flush_tb()
    u.emu_start(0x11e8acb1c, 0x11e8accb0, count=100)
    assert u.reg_read(UC_ARM64_REG_PC) == 0x11e8accb0
    assert u.reg_read(UC_ARM64_REG_X27) == resource
    u.reg_write(UC_ARM64_REG_X20, 0)
    u.reg_write(UC_ARM64_REG_X25, 0x4357)
    u.emu_start(0x11e8ace84, 0x11e8acedc, count=100)
    assert u.reg_read(UC_ARM64_REG_PC) == 0x11e8acedc
print('PASS live view dispatch for all three OG qualities')
