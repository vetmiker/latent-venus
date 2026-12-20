"""Config B restart failure injection. Offline only. Requires Unicorn 2."""
import restart
import argparse
import hashlib
import struct
import zipfile
from pathlib import Path
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm64_const import (
    UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X2, UC_ARM64_REG_X19,
    UC_ARM64_REG_X21, UC_ARM64_REG_X22, UC_ARM64_REG_X28, UC_ARM64_REG_PC,
    UC_ARM64_REG_LR, UC_ARM64_REG_SP,
)

BASE = 0x1195bf000
CTRL, UI, PKG = BASE + 0x10000, BASE + 0x18000, BASE + 0x20000
KEY, NATIVE = 0x11c9e6d90, 0x11c918a60
STOCK = 0x97fcc734
ACTIVE = 0x94000000 | (((BASE + 0x3058 - KEY) // 4) & 0x3ffffff)
FRAME, PACKET, END = 0x115000000, BASE + 0x50000, BASE + 0x5f000
QUERY, CREATE, ALLOC = 0x10f959e80, 0x10f9597a0, 0x10f959c60
Q = 0x2000


def replay(core, package, prior_q, scenario):
    fixed = len(core) > 43588
    u = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    for start, size in [(BASE, 0x60000), (KEY & ~4095, 4096),
                        (FRAME, 0x260000), (QUERY & ~4095, 4096)]:
        u.mem_map(start, size)
    # Mock only the external layer services, final draw and cleanup.
    for addr in (0x10fa4a000, 0x117b02000, 0x11e7f3000, 0x11c759000,
                 0x11c75a000, 0x11c75b000):
        u.mem_map(addr, 4096)
    u.mem_write(BASE, core)
    u.mem_write(PKG, package)
    # Native status refresh reads stock independent profile targets.
    pages = set()
    for idx in (14, 15, 16):
        start, count = struct.unpack_from("<II", package, 80 + idx*40 + 28)
        for op, delta, old, new in struct.iter_unpack("<IIII", package[start:start+count*16]):
            addr = 0x10f000000 + delta
            for page in range(addr & ~4095, addr + (4 if op & 255 == 1 else new), 4096):
                if page not in pages:
                    u.mem_map(page, 4096)
                    pages.add(page)
            if op & 255 == 1:
                u.mem_write(addr, struct.pack("<I", old))

    def put(addr, value):
        u.mem_write(addr, struct.pack('<I', value))

    def get(addr):
        return int.from_bytes(u.mem_read(addr, 4), 'little')

    def run(start, stop):
        u.ctl_flush_tb()
        u.emu_start(start, stop, count=3000000)
        assert u.reg_read(UC_ARM64_REG_PC) == stop

    def context():
        for reg, value in [(UC_ARM64_REG_X19, CTRL), (UC_ARM64_REG_X21, BASE),
                           (UC_ARM64_REG_X22, PKG), (UC_ARM64_REG_X28, UI),
                           (UC_ARM64_REG_SP, END), (UC_ARM64_REG_LR, END)]:
            u.reg_write(reg, value)

    def key(held, passthrough=False, filtered=False):
        packet = bytearray(0x58)
        struct.pack_into('<II', packet, 0, held, held)
        struct.pack_into('<II', packet, 0x3c, 0x03190201, 0x0001ff00)
        u.mem_write(PACKET, bytes(packet))
        u.reg_write(UC_ARM64_REG_X1, PACKET)
        assert get(KEY) == ACTIVE
        run(KEY, NATIVE)
        assert get(PACKET) == get(PACKET + 4) == (held if passthrough else 0)
        assert get(PACKET + 0x3c) == (0 if filtered and not fixed else 0x03190201)
        assert get(PACKET + 0x40) == (0 if filtered else 0x0001ff00)
        assert get(UI + 0x400) == int(held == Q and not passthrough)

    second = False
    attempts = 0

    def stub(uc, addr, size, user):
        nonlocal attempts
        value = 0
        if addr == CREATE:
            attempts += int(second)
            fail = scenario == 'no_pool' or (scenario == 'transient' and attempts < 3)
            value = 0 if second and fail else 42
        elif addr == ALLOC:
            value = int(second and scenario == 'alloc_fail')
            frame = BASE if second and scenario == 'overlap' else FRAME
            uc.mem_write(uc.reg_read(UC_ARM64_REG_X2), struct.pack('<Q', frame))
        # Config read returns no saved settings. Stub display cleanup on close.
        uc.reg_write(UC_ARM64_REG_X0, value)
        uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_LR))

    for addr in (CREATE, ALLOC, 0x10f9598e0, 0x10f959f40, BASE + 0x1d40,
                 BASE + 0x37ec, BASE + 0x210c, 0x11c759ce0, 0x11c75b3c0,
                 0x11c75ae40, 0x11c7598c0):
        u.hook_add(UC_HOOK_CODE, stub, begin=addr, end=addr)

    put(0x10fa4af40, 1)
    put(0x11e7f341c, 0x2a1303e2)
    put(KEY, STOCK)
    put(CTRL, 0x42433953)
    put(CTRL + 4, 13)
    put(CTRL + 16, 0x1000209)
    put(UI + 0x408, 144)
    context()
    run(BASE + 0x4fc, BASE + 0x3cc8)
    assert get(CTRL + 4) == 14 and get(UI + 0x33c) == 1
    if prior_q:
        key(Q)
        context()
        run(BASE + 0x3cc4, BASE + 0x3d3c)
        assert get(UI + 0x340) == 1 and get(UI + 0x400) == 0
        # Use nonzero switch positions. Zero-filled packets hid a false
        # mode-dial transition while the menu was open.
        for button in (0x100, 0x200, 0x800):
            key(button, passthrough=True, filtered=True)
        key(0x80, filtered=True)
        context()
        run(BASE + 0x3a40, END)
        assert get(UI + 0x344) == 1
        key(0, filtered=True)
        assert get(UI + 0x344) == 0

    second = True
    context()
    if scenario == 'restored':
        if not fixed:
            return 'upstream has no poll repair'
        for begin in (0x3cc4, 0x3a9c):
            context()
            put(KEY, STOCK)
            put(UI + 0x42c, 0xffffffff)
            run(BASE + begin, BASE + begin + 4)
            assert get(KEY) == ACTIVE and get(UI + 0x42c) == 1
            key(Q)
            put(UI + 0x400, 0)
            put(UI + 0x42c, 0)
            key(Q, passthrough=True)
        return 'live poll restores Q, inactive handler passes through'

    # Stage one has already cleared the newly allocated UI pages.
    put(UI + 0x42c, 0)
    if scenario in ('cold_hook', 'no_pool', 'alloc_fail', 'overlap'):
        put(KEY, STOCK)
    put(CTRL + 4, 13)
    put(UI + 0x33c, 0)
    failed = scenario in ('no_pool', 'alloc_fail', 'overlap') or (scenario == 'transient' and not fixed)
    run(BASE + 0x4fc, BASE + (0x5e4 if failed else 0x3cc8))
    if fixed and failed:
        assert get(KEY) == STOCK
    else:
        key(Q)
    assert attempts == (3 if fixed and scenario in ('no_pool', 'transient', 'alloc_fail') else 1)
    if failed:
        assert get(CTRL + 4) == 20 and get(CTRL + 8) == (0x53396f17 if scenario == 'overlap' else 0x53396f14)
        assert get(UI + 0x33c) == 0
        return 'native Q retained' if fixed else 'worker exits, Q still consumed'
    assert get(CTRL + 4) == 14 and get(UI + 0x33c) == 1
    context()
    run(BASE + 0x3cc4, BASE + 0x3d3c)
    assert get(UI + 0x340) == 1 and get(UI + 0x400) == 0
    return 'menu dispatch reached'


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    parser = argparse.ArgumentParser()
    parser.add_argument('archive', type=Path)
    parser.add_argument('--english', type=Path)
    args = parser.parse_args()
    with zipfile.ZipFile(args.archive) as z:
        files = {Path(n).name: z.read(n) for n in z.namelist() if '/卡配置B_' in n}
    core, pkg = files['S9CORE.BIN'], files['S9MOD.PKG']
    assert hashlib.sha256(core).hexdigest() == '4defe98a9f59ab82cd54102062f863d9c07e5365f1a4288ac70efb28af534699'
    assert hashlib.sha256(pkg).hexdigest() == '9e1a624368c8639b0773b4d4b5177e5c8b2cac3340c22c13b53e5a04babc8c49'
    versions = {'upstream': core}
    if args.english:
        translated = args.english.read_bytes()
        assert all(a == b or 8 <= i < 12 or 15956 <= i < 17794
                   for i, (a, b) in enumerate(zip(core, translated, strict=True)))
        versions['English'] = translated
    patch = restart.candidate(core)
    patches = [patch]
    if args.english:
        english = bytearray(patch)
        english[15956:17794] = translated[15956:17794]
        patches.append(restart.seal(english))
    for scenario in ('cold_hook', 'retained', 'restored', 'transient', 'no_pool', 'alloc_fail', 'overlap'):
        results = {replay(data, pkg, pressed, scenario)
                   for data in versions.values() for pressed in (False, True)}
        after = {replay(build, pkg, pressed, scenario) for build in patches for pressed in (False, True)}
        assert len(results) == len(after) == 1
        print('PASS', scenario, results.pop(), '->', after.pop())
