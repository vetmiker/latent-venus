"""Run only in emulated RAM. No card output or camera access."""
import argparse
import json
import struct
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM
from unicorn.arm64_const import (UC_ARM64_REG_X0, UC_ARM64_REG_X19, UC_ARM64_REG_X21,
                                UC_ARM64_REG_X22, UC_ARM64_REG_SP, UC_ARM64_REG_LR,
                                UC_ARM64_REG_PC)
import combined as c

if not __debug__:
    raise SystemExit('Assertions required')

parser = argparse.ArgumentParser()
parser.add_argument('--capture', help='Optional local address-to-hex JSON for scratch replay')
args = parser.parse_args()
source = c.source()
core = c.english(source['S9CORE.BIN'])
original = source['S9MOD.PKG']
image, plan = c.merged_layout(original)
before = bytes(len(image))
if args.capture:
    with open(args.capture) as f:
        before = bytes.fromhex(json.load(f)[hex(c.og.FIXED_BASE)])
pkg = c.combine(original, before)
for data, start, off in [(core, 64, 8), (pkg, 32, 12)]:
    assert c.fnv1a32(data[start:]) == struct.unpack_from('<I', data, off)[0]
assert len(core) == len(source['S9CORE.BIN'])
assert len(pkg) <= 0x2e000 and struct.unpack_from('<I', pkg, 8)[0] == len(pkg)
for i, (a, b) in enumerate(zip(source['S9CORE.BIN'], core)):
    assert a == b or 8 <= i < 12 or c.TEXT <= i < c.END
rows = list(struct.iter_unpack('<III', image[0x1250:0x1250 + 181 * 12]))
assert [q for q, fmt, area in rows if fmt == 9 and area == 0][:3] == [0x1db, 0x1d4, 0x1d8]
assert rows[-1] == (65535, 0, 0)
assert rows[-44:-1] == list(struct.iter_unpack('<III', original[0xbbf8+142*12:0xbbf8+185*12]))
profiles = list(c.profiles(pkg))
for (_, key, ops), (_, old_key, old_ops) in zip(profiles, c.profiles(original), strict=True):
    assert key == old_key and (key == 11 or ops == old_ops)
assert len(profiles[15][2]) == 28
assert len(profiles) == 17
print('PASS English strings, checksums, three OG modes, 43 All-I rows and 16 unchanged profiles')

u = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
mapped = set()
def put(addr, data):
    for page in range(addr & ~4095, addr + len(data), 4096):
        if page not in mapped:
            u.mem_map(page, 4096)
            mapped.add(page)
    u.mem_write(addr, data)


base = 0x30000000
end = base + 0x60000
put(base, core)
put(base + 0x20000, pkg)
put(base + 0x10000, bytes(4096))
put(end - 4096, bytes(8192))
for index in (14, 15):
    for _, va, old, new in profiles[index][2]:
        put(c.BASE + va, struct.pack('<I', old))
for va, old, new, kind in plan:
    if kind == 'stock HEVC':
        put(va, old)


def call(entry, index):
    for reg, value in [(UC_ARM64_REG_SP, end), (UC_ARM64_REG_LR, end),
                       (UC_ARM64_REG_X19, base + 0x10000), (UC_ARM64_REG_X21, base),
                       (UC_ARM64_REG_X22, base + 0x20000), (UC_ARM64_REG_X0, index)]:
        u.reg_write(reg, value)
    u.emu_start(base + entry, end, count=1000000)
    assert u.reg_read(UC_ARM64_REG_PC) == end
    return u.reg_read(UC_ARM64_REG_X0)


def action():
    return c.checked_action(u.mem_read, image, plan, before)


def check(og_on, nr_on):
    assert action() == ('restore' if og_on else 'enable')
    assert u.mem_read(c.og.FIXED_BASE, len(image)) == (image if og_on else before)
    for va, old, new, _ in plan:
        assert u.mem_read(va, len(old)) == (new if og_on else old), hex(va)
    for _, va, old, new in profiles[15][2]:
        assert u.mem_read(c.BASE + va, 4) == struct.pack('<I', new if nr_on else old)


check(False, False)
for first, second in [(14, 15), (15, 14)]:
    for idx in [first, second]:
        assert call(0x1080, idx) == 0  # stock check
        assert call(0xf60, idx) == 0   # preflight
        assert call(0xfb8, idx) == 0   # apply
        check(idx == 14 or idx == second, idx == 15 or idx == second)
    assert call(0x101c, first) == 0    # reverse restore
    check(second == 14, second == 15)
    assert call(0x101c, second) == 0
    check(False, False)
print('PASS native profile routines, OG and NR on together, independent restore in both orders')
# Exercise each video profile individually while both enhancements are on.
for idx in (14, 15):
    assert call(0xf60, idx) == 0
    assert call(0xfb8, idx) == 0
for idx in range(14):
    ops = profiles[idx][2]
    for op, va, old, new in ops:
        put(c.BASE + va, struct.pack('<I', old))
    assert call(0xf60, idx) == 0, idx
    assert call(0xfb8, idx) == 0, idx
    check(True, True)
    for op, va, old, new in ops:
        assert u.mem_read(c.BASE + va, 4) == struct.pack('<I', new)
    assert call(0x101c, idx) == 0
    assert call(0x1080, idx) == 0
    check(True, True)
for idx in (15, 14):
    assert call(0x101c, idx) == 0
check(False, False)
print('PASS all 14 video profiles individually, synthetic preimages, both enhancements active')
for va, old, new, _ in plan:
    put(va, b'BAD!')
    assert action() == 'refuse'
    put(va, old)
put(c.og.FIXED_BASE, b'BAD!')
assert action() == 'refuse'
print('PASS host guard refuses changed scratch and firmware records')
assert call(0xf60, 14) != 0
assert u.mem_read(c.og.FIXED_BASE, 4) == b'BAD!'
print('PASS standalone preflight refuses mismatched scratch')
# Characterize the upstream toggle separately. Stop at the restore boundary
# before it can write. A mismatched snapshot MUST NOT be treated as active.
u.reg_write(UC_ARM64_REG_X0, 14)
u.reg_write(UC_ARM64_REG_SP, end)
u.reg_write(UC_ARM64_REG_LR, end)
u.ctl_flush_tb()
u.emu_start(base + 0x141c, base + 0x101c, count=1000000)
if u.reg_read(UC_ARM64_REG_PC) == base + 0x101c:
    print('BLOCKED: upstream toggle enters restore on unknown scratch. Offline only.')
else:
    raise AssertionError('Re-evaluate changed toggle behavior')
