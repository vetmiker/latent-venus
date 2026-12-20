"""Run only in emulated RAM. No card output or camera access."""
import argparse
import json
import struct
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm64_const import (UC_ARM64_REG_X0, UC_ARM64_REG_X19, UC_ARM64_REG_X21,
                                UC_ARM64_REG_X22, UC_ARM64_REG_SP, UC_ARM64_REG_LR,
                                UC_ARM64_REG_PC, UC_ARM64_REG_X23, UC_ARM64_REG_X28,
                                UC_ARM64_REG_X14)
import combined as c

if not __debug__:
    raise SystemExit('Assertions required')

parser = argparse.ArgumentParser()
parser.add_argument('--capture', help='Optional local address-to-hex JSON for scratch replay')
args = parser.parse_args()
source = c.source()
files = c.build()
core = files["S9CORE.BIN"]
assert source["S9AUTO.BIN"] == files["S9AUTO.BIN"]
original = source['S9MOD.PKG']
image, plan = c.merged_layout(original)
before = bytes(len(image))
if args.capture:
    with open(args.capture) as f:
        before = bytes.fromhex(json.load(f)[hex(c.og.FIXED_BASE)])
pkg = files["S9MOD.PKG"]
for data, start, off in [(core, 64, 8), (pkg, 32, 12)]:
    assert c.fnv1a32(data[start:]) == struct.unpack_from('<I', data, off)[0]
assert len(core) == 64 + struct.unpack_from("<I", core, 4)[0]
assert len(pkg) <= 0x2e000 and struct.unpack_from('<I', pkg, 8)[0] == len(pkg)
for i, (a, b) in enumerate(zip(source['S9CORE.BIN'], core)):
    assert a == b or 4 <= i < 12 or i & ~3 in (0x298, 0xfb8, 0x101c, 0x141c, 0x14f8, 0x15b4) or c.TEXT <= i < c.END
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
    u.emu_start(base + entry, end, count=6000000)
    assert u.reg_read(UC_ARM64_REG_PC) == end
    return u.reg_read(UC_ARM64_REG_X0)


resident = base + 0x20000
scratch = c.og.FIXED_BASE
put(0x116527e42, b'\x06')
put(0x12161e290, struct.pack('<Q', 0x111000000))
put(0x111000018, struct.pack('<QQ', *[0x111000010]*2))
for addr in (0x121606810, 0x12169305c, 0x11652999a):
    put(addr, bytes(8))
for addr in (0x11c339188, base + 0x1b14, base + 0x1bb4):
    put(addr, bytes.fromhex('c0035fd6'))  # mock external cache and UI refresh
put(base + 0x18000, bytes(4096))
u.reg_write(UC_ARM64_REG_X28, base + 0x18000)


def boot(data, payload=pkg, valid=True):
    put(scratch, data)
    put(resident, payload + bytes(12))
    put(base + 0x10054, bytes(4))
    u.reg_write(UC_ARM64_REG_X23, len(payload))
    u.reg_write(UC_ARM64_REG_X19, base + 0x10000)
    u.reg_write(UC_ARM64_REG_X22, resident)
    u.reg_write(UC_ARM64_REG_SP, end)
    stop = base + (0x2a0 if valid else 0x624)
    u.ctl_flush_tb()
    u.emu_start(base + 0x214, stop, count=2000000)
    assert u.reg_read(UC_ARM64_REG_PC) == stop
    assert u.mem_read(base + 0x10054, 4) == struct.pack('<I', valid)
    assert u.mem_read(scratch, len(data)) == data
    if valid:
        expected = bytearray(pkg)
        slots = struct.unpack_from('<I', pkg, profiles[14][0] + 28)[0] + 8
        for i, (word,) in enumerate(struct.iter_unpack('<I', data)):
            struct.pack_into('<I', expected, slots + 16*i, word)
        assert u.mem_read(resident, len(pkg)) == expected


assert core[0x214:0x298] == source['S9CORE.BIN'][0x214:0x298]
for data in (b'BAD!' + before[4:], bytes(4) + b'\xff' * (len(before)-4),
             image[:-1] + bytes([image[-1] ^ 1])):
    boot(data)
    assert call(0x141c, 14) != 0
    assert call(0x14f8, 0) != 0
    assert call(0x141c, 15) == 0
    assert call(0x141c, 15) == 0
    assert u.mem_read(scratch, len(data)) == data

# Replay the camera's retained image, stock firmware sites and selected ProRes.
# Invoke the actual upstream saved-selection loop with OG enabled.
put(0x116527e42, b'\x09')
for data in (image, before):
    boot(data)
    put(base + 0x18324, struct.pack('<II', 14, 3))
    put(base + 0x18238, struct.pack('<III', 14, 15, 16))
    put(base + 0x18418, struct.pack('<I', 3))
    call(0x1f38, 0)
    for _, delta, old, new in profiles[15][2]:
        assert u.mem_read(c.BASE + delta, 4) == struct.pack('<I', new)
    assert call(0x141c, 15) == 0
    assert u.mem_read(scratch, len(data)) == image
    assert call(0x141c, 14) != 0  # cannot remove while selected
    for va, old, new, _ in plan:
        assert u.mem_read(va, len(new)) == new
    put(0x116527e42, b'\x06')
    assert call(0x141c, 14) == 0
    assert u.mem_read(scratch, len(data)) == data
    put(0x116527e42, b'\x09')
put(0x116527e42, b'\x06')
print('PASS upstream verifier, unknown scratch isolation and saved ProRes reload')
boot(before, pkg[:18] + bytes(2) + pkg[20:], False)
boot(before, pkg[:-1] + bytes([pkg[-1] ^ 1]), False)
for data in (bytes(len(image)), b'\xf0\xff\xff\xff' * (len(image)//4), before):
    boot(data)
    assert call(0x141c, 14) == 0
    assert u.mem_read(scratch, len(image)) == image
    assert call(0x141c, 14) == 0
    assert u.mem_read(scratch, len(data)) == data
print('PASS loader, changed boot contents, native toggle and exact restoration')

def check(og_on, nr_on):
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


def refused(addr, data, idx=14):
    saved = bytes(u.mem_read(addr, len(data)))
    assert saved != data
    put(addr, data)
    assert call(0x141c, idx) != 0
    assert call(0x14f8, 0) != 0
    assert u.mem_read(addr, len(data)) == data
    put(addr, saved)


profiles = list(c.profiles(u.mem_read(resident, len(pkg))))
for addr, old, new, _ in plan:
    refused(addr, b'BAD!')
refused(scratch, b'BAD!')
refused(resident + profiles[14][0] + 28, b"BAD!")
refused(resident + len(pkg), b'BAD!')
refused(resident + len(pkg) - 4, b'BAD!')
refused(0x116527e42, b'\x03')
for addr in (0x12161e290, 0x111000018, 0x121606810, 0x12169305c, 0x11652999a):
    for idx in (14, 15):
        refused(addr, b'\x01', idx)
check(False, False)
for idx in (14, 15):
    assert call(0x141c, idx) == 0
    _, delta, old, new = next(op for op in profiles[idx][2] if op[2] != op[3])
    refused(c.BASE + delta, struct.pack('<I', old), idx)
check(True, True)
for _, delta, old, new in profiles[16][2]:
    put(c.BASE + delta, struct.pack('<I', old))
put(0x11e5b4000, b'KEEP')
assert call(0x14f8, 0) == 0
assert u.mem_read(0x11e5b4000, 4) == b'KEEP'
check(False, False)
print('PASS real toggle and Reset All reject mixed profiles, busy camera and damaged package')

# Simulate a dropped store immediately before native read-back.
for idx in (14, 15):
    for restoring in (False, True):
        if restoring:
            assert call(0x141c, idx) == 0
        ops = profiles[idx][2]
        changed = [op for op in ops if op[2] != op[3]]
        _, delta, old, new = changed[len(changed)//2]
        site = base + (0x1150 if restoring else 0xc7c)
        def drop(uc, address, size, user):
            if uc.reg_read(UC_ARM64_REG_X14) == c.BASE + delta:
                put(c.BASE + delta, struct.pack('<I', new if restoring else old))
        hook = u.hook_add(UC_HOOK_CODE, drop, begin=site, end=site)
        u.ctl_flush_tb()
        assert call(0x141c, idx) != 0
        u.hook_del(hook)
        u.ctl_flush_tb()
        check(restoring and idx == 14, restoring and idx == 15)
        if restoring:
            assert call(0x141c, idx) == 0
check(False, False)
print('PASS recovery after failed apply and restore stores in both profiles')
