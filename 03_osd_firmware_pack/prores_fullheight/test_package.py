"""Exercise the native RC31 directory, apply and restore paths offline."""
import struct
import zipfile
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM
from unicorn.arm64_const import (UC_ARM64_REG_SP, UC_ARM64_REG_LR, UC_ARM64_REG_PC,
    UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X16, UC_ARM64_REG_X19,
    UC_ARM64_REG_X21, UC_ARM64_REG_X22, UC_ARM64_REG_X28)
import build as c


def normalized(pkg, ops):
    for kind, delta, start, size in ops:
        yield kind, delta, pkg[start:start+size] if kind == 2 else start, size


stock = c.source()
pkg = c.combine(stock)
assert struct.unpack_from('<II', pkg, 8) == (len(pkg), c.fnv1a32(pkg[32:]))
for (pos, key, ops), (before, old_key, old_ops) in zip(c.profiles(pkg), c.profiles(stock), strict=True):
    assert (pos, key) == (before, old_key)
    assert pkg[pos:pos+28] == stock[pos:pos+28]
    if key != 11:
        assert list(normalized(pkg, ops)) == list(normalized(stock, old_ops))
    else:
        index = (pos-80)//40
        changes = list(normalized(pkg, ops))
        quality = list(normalized(stock, old_ops))[0][2]
image = changes[0][2]
assert len(image) <= c.og.IMAGE_SIZE
rows = list(struct.iter_unpack('<III', image[c.og.OG_LIST:]))
assert [q for q, fmt, area in rows if fmt == 9 and area == 0][:5] == [0x1db,0x1d4,0x1d7,0x1d8,0x1dd]
stock_rows = list(struct.iter_unpack('<III', quality[:186*12]))
blanks = {(0x1e2, 9, 0), (0x1e0, 9, 0), (0x1e5, 9, 0)}
custom = {(p[1], 9, 0) for p in c.og.OG_PROFILES}
assert len(rows) == len(stock_rows) - len(blanks)
assert [r for r in rows if r not in custom] == [
    r for r in stock_rows if r not in custom and r not in blanks
]
assert image[-44*12:] == quality[142*12:186*12]


def replay(core):
    cpu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    base = 0x1195bf000
    end = base + 0x60000
    cpu.mem_map(base, 0x61000)
    cpu.mem_write(base, core)
    cpu.mem_write(base + 0x20000, pkg)
    pages = set()
    for kind, delta, old, new in changes:
        addr = c.BASE + delta
        for page in range(addr & ~4095, addr + (new if kind == 2 else 4), 4096):
            if page not in pages:
                cpu.mem_map(page, 4096)
                pages.add(page)
        if kind != 2:
            cpu.mem_write(addr, struct.pack('<I', old))

    def call(entry, arg=index):
        for reg, val in [(UC_ARM64_REG_SP,end), (UC_ARM64_REG_LR,end),
                         (UC_ARM64_REG_X0,arg), (UC_ARM64_REG_X1,len(pkg)),
                         (UC_ARM64_REG_X19,base+0x10000), (UC_ARM64_REG_X21,base),
                         (UC_ARM64_REG_X22,base+0x20000), (UC_ARM64_REG_X28,base+0x18000)]:
            cpu.reg_write(reg, val)
        cpu.emu_start(base+entry, end, count=1000000)
        assert cpu.reg_read(UC_ARM64_REG_PC) == end
        return cpu.reg_read(UC_ARM64_REG_X0)

    call(0xaac, base+0x20000)
    assert cpu.reg_read(UC_ARM64_REG_X16) == 0
    assert call(0x1030) == 0
    for entry, active in [(0x11d4,False), (0x122c,True), (0x11d4,True),
                          (0x1290,False), (0x12f4,False)]:
        assert call(entry) == 0, hex(entry)
        for kind, delta, old, new in changes:
            if kind == 2:
                expected = old if active else bytes(new)
            else:
                expected = struct.pack('<I', new if active else old)
            assert cpu.mem_read(c.BASE+delta, len(expected)) == expected, hex(delta)


for name in ('RC31', 'RC31_EN'):
    with zipfile.ZipFile(c.HERE.parent / f'S9_0210_B_{name}.zip') as archive:
        assert archive.read('S9MOD.PKG') == stock
        replay(archive.read('S9CORE.BIN'))
    print(name, 'package, apply and rollback passed')
