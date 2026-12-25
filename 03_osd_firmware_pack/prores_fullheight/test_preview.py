"""Run the packaged OG callback with local DC-S9 0210 RAM images, offline."""
import argparse
from pathlib import Path
import struct
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_INTR, UC_HOOK_MEM_UNMAPPED
from unicorn.arm64_const import (UC_ARM64_REG_X0, UC_ARM64_REG_X19, UC_ARM64_REG_X23, UC_ARM64_REG_PC,
                                UC_ARM64_REG_LR, UC_ARM64_REG_SP)
import build as c

if not __debug__:
    raise SystemExit('Assertions required')
parser = argparse.ArgumentParser()
parser.add_argument('ramdump', type=Path)
parser.add_argument('--card', type=Path, help='Also compare with the staged package')
args = parser.parse_args()
files = {"S9MOD.PKG": c.combine(c.source())}
if args.card:
    for filename, data in files.items():
        assert (args.card / filename).read_bytes() == data, filename
pkg = files['S9MOD.PKG']
u = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
for name, addr in [('full/p05', 0x10f925e00), ('full/p06', 0x11c336000), ('p09', 0x11ecf6000)]:
    data = (args.ramdump / (name + '_full.bin')).read_bytes()
    u.mem_map(addr & ~4095, (len(data) + (addr & 4095) + 4095) & ~4095)
    u.mem_write(addr, data)

site, cache, qid = 0x11c9e75d4, 0x116524462, 0x11652892a
stack, stop, queue = 0x20010000, 0x20002000, 0x116100000
u.mem_map(0x20000000, 0x20000)
u.mem_map(0x11e5b4000, 0x2000)
for addr in (0x116527e42, qid, 0x11652999a, cache, 0x12161e290, 0x121606810,
             0x12169305c, queue, 0x1164193c0):
    u.mem_map(addr & ~4095, 4096)


def get(addr, n=4):
    return int.from_bytes(u.mem_read(addr, n), 'little')


def put(addr, value, n=4):
    u.mem_write(addr, value.to_bytes(n, 'little'))


def missing(uc, access, addr, size, value, user):
    # Zero-filled volatile state outside captured images. No device access.
    if (0x100000000 <= addr < 0x10f925000 or 0x1125e6000 <= addr < 0x11c336000
            or 0x120000000 <= addr < 0x123000000):
        uc.mem_map(addr & ~4095, 4096)
        return True
    return False


def svc(uc, number, user):
    assert 0x10f959000 <= uc.reg_read(UC_ARM64_REG_PC) < 0x10f95b000
    uc.reg_write(UC_ARM64_REG_X0, 0)


def trace(uc, addr, size, user):
    if addr == 0x11cb282b0:
        # Model media ready only at the remaining-time calculation.
        if uc.reg_read(UC_ARM64_REG_LR) == 0x11c77ae80:
            uc.reg_write(UC_ARM64_REG_X0, 0)
            uc.reg_write(UC_ARM64_REG_PC, 0x11c77ae80)
    else:
        events.append((addr, uc.reg_read(UC_ARM64_REG_X0)))


events = []
u.hook_add(UC_HOOK_MEM_UNMAPPED, missing)
u.hook_add(UC_HOOK_INTR, svc)
for addr in (0x11cb282b0, 0x11cbb9780, 0x11f1282b0, 0x11c783cd0, 0x11c8c5650, 0x11c8c57b0):
    u.hook_add(UC_HOOK_CODE, trace, begin=addr, end=addr)


def run(pc, end, *values):
    for i, value in enumerate(values):
        u.reg_write(UC_ARM64_REG_X0+i, value)
    u.reg_write(UC_ARM64_REG_SP, stack)
    u.reg_write(UC_ARM64_REG_LR, stop)
    u.reg_write(UC_ARM64_REG_X19, 0xfeed)
    u.emu_start(pc, end, count=3000000)
    assert u.reg_read(UC_ARM64_REG_PC) == end and u.reg_read(UC_ARM64_REG_SP) == stack
    assert u.reg_read(UC_ARM64_REG_X19) == 0xfeed
    return u.reg_read(UC_ARM64_REG_X0)


def fields(q):
    return [run(a, stop, q) for a in (0x11c99ca30, 0x11c99c800, 0x11c99c890, 0x11c99cdc0, 0x11c99ce50)]


def tick():
    events.clear()
    run(site, site+4)
    assert sum(a == 0x11c8c5650 for a, _ in events) == 1


def unchanged():
    before = bytes(u.mem_read(cache, 8))
    tick()
    assert before == u.mem_read(cache, 8)
    assert all(a == 0x11c8c5650 for a, _ in events)


put(0x116527e42, 9, 1)
put(0x12161e290, queue, 8)
for offset in (24, 32):
    put(queue+offset, queue+16, 8)
assert get(site) == 0x97fb781f
upstream = c.source()
ops = list(c.profiles(upstream))[10][2]
def apply(operations, package):
    for op, delta, old, new in operations:
        addr = c.BASE + delta
        if op == 2:
            u.mem_write(addr, package[old:old+new])
        elif not 0x11e5b6000 <= addr < 0x11ecf6000:
            assert get(addr) == old, hex(addr)
            put(addr, new)
    u.ctl_flush_tb()


def native_fields(q):
    # Execute Panasonic's own field stores with the original register base.
    put(qid, q, 2)
    put(cache, 0, 8)
    u.reg_write(UC_ARM64_REG_X23, 0x116523000)
    run(0x11c952a3c, 0x11c952a90)
    return bytes(u.mem_read(cache, 8))


apply(ops, upstream)
_, _, start, length = ops[0]
rows = [q for q, fmt, area in struct.iter_unpack('<III', upstream[start:start+length-length%12]) if fmt == 9]
original = {q: fields(q) for q in rows}
modes = {q: run(0x11c8ba3c0, stop, q, 0, 0, 0, 0) for q in rows}
assert modes[0x1f1] == 0x3e1
stale = {q: native_fields(q) for _, q, *_ in c.og.OG_PROFILES}
print('Upstream ProRes rows', len(rows), 'missing 0x264', [hex(q) for q in rows if modes[q] == 0x264])
for op, delta, old, new in reversed(ops):
    if op == 2:
        u.mem_write(c.BASE + delta, bytes(new))
    else:
        put(c.BASE + delta, old)
apply(list(c.profiles(pkg))[10][2], pkg)
for _, q, desc, mode, *_ in c.og.OG_PROFILES:
    assert modes[q] == (0x467 if q == 0x1dd else 0x264)
    correct = native_fields(q)
    u.mem_write(cache, stale[q])
    for addr, size, value in [(0x116527e42, 1, 6), (0x11652999a, 1, 1),
                              (0x121606810, 8, 1), (0x12169305c, 4, 1),
                              (0x12161e290, 8, 0), (queue+24, 8, 0),
                              (desc+40, 4, 0x264), (qid, 2, 0x1f1)]:
        saved = get(addr, size)
        put(addr, value, size)
        unchanged()
        put(addr, saved, size)
    put(cache+4, 0x300 if q == 0x1dd else 0x100, 2)
    unchanged()
    u.mem_write(cache, stale[q])
    tick()
    assert u.mem_read(cache, 8) == correct
    assert get(qid, 2) == q and get(0x116527e42, 1) == 9
    assert (0x11f1282b0, mode) in events and (0x11c783cd0, mode) in events
    assert sum(a == 0x11cbb9780 for a, _ in events) == 1
    assert sum(a == 0x11c8c57b0 for a, _ in events) == 1
    output = get(0x11c430c58, 8)
    expected = fields(q)
    assert expected == [0, 10, 0x200, 1, 1]
    for base, offsets in [(cache, (0, 2, 4, 6, 7)), (output, (0x1f9, 0x1fc, 0x1fa, 0x1ff, 0x200))]:
        assert [get(base+off, 2 if i == 2 else 1) for i, off in enumerate(offsets)] == expected
    unchanged()
    print('PASS', hex(q), 'native cache, output, estimator', hex(mode), 'guards and second pass')
for q in rows:
    if q not in (0x1db, 0x1d4, 0x1d8, 0x1d7, 0x1dd):
        assert fields(q) == original[q]
        put(qid, q, 2)
        put(cache+2, 11, 1)
        put(cache+4, 0x300, 2)
        unchanged()
print('PASS other ProRes rows unchanged')
