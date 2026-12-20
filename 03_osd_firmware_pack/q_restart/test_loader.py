"""Replay from SD entry through task launch. RTOS and SD services are modeled."""
import struct
import zipfile
from pathlib import Path

from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm64_const import UC_ARM64_REG_X0, UC_ARM64_REG_LR, UC_ARM64_REG_PC, UC_ARM64_REG_SP
import restart
from test_osd_restart import BASE, CTRL, UI, KEY, STOCK, ACTIVE, QUERY, CREATE, ALLOC

CACHE, ENTRY, FRESH = 0x11e5aa840, 0x11f200000, BASE + 0x60000
TASK, SLOT = 0x1000209, 322
REGISTRY = 0x10fae4d84 + 24 * SLOT
END = ENTRY + 0x2000
OK, REFUSED = 0x53396f00, 0x53395b0b
READY, READ, CURRENT, SPAWN, START, WAIT = (
    0x11cb2abe0, 0x11cb246a0, 0x10f959ca0, 0x10f9438f0, 0x10f959fe0, 0x10f959f40)


def replay(loader, core, case):
    u = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    for page, size in [(ENTRY, 0x3000), (BASE, 0xb0000), (0x10f943000, 0x18000),
                       (0x11cb24000, 0x8000), (0x11f60b000, 4096)]:
        u.mem_map(page, size)
    for addr in (REGISTRY, KEY, CACHE):
        u.mem_map(addr & ~4095, 4096)

    def put(addr, value):
        u.mem_write(addr, struct.pack('<I', value))

    def get(addr):
        return int.from_bytes(u.mem_read(addr, 4), 'little')

    def reg(i):
        return u.reg_read(UC_ARM64_REG_X0+i)

    u.mem_write(ENTRY, loader)
    put(KEY, STOCK)
    if case not in ('cold', 'oom', 'mixed'):
        u.mem_write(CACHE, struct.pack('<4sIQ', b'S9LP', 26, BASE))
    if case == 'other':
        put(KEY, 0xd503201f)
    elif case == 'reassigned':
        u.mem_write(BASE, b'OTHER OWNER')
    elif case not in ('cold', 'oom', 'mixed'):
        u.mem_write(BASE, core)
        u.mem_write(CTRL, struct.pack('<4sIII2I', b'S9CB', 14, 0, 0, TASK, SLOT))
        u.mem_write(CTRL+0x30, struct.pack('<Q', BASE))
        put(REGISTRY, TASK + int(case == 'reused'))
        put(UI+0x408, 144)
        put(UI+0x42c, 7)
        if case != 'restored':
            put(KEY, ACTIVE)
        if case == 'previous_error':
            put(CTRL+4, 12)
            put(CTRL+8, 0x53396f09)
        if case == 'changed':
            put(BASE+8, 0)
    # Reissued pages contain stale task and UI bytes even after allocation.
    u.mem_write(FRESH+0x10000, bytes(u.mem_read(CTRL, 0x10000)))
    put(FRESH+0x18480, 0xffffffff)
    old = u.mem_read(BASE, 0x50000)
    events = []

    def stub(uc, addr, size, user):
        result = 0
        if addr == READY:
            result = 1
        elif addr == CREATE:
            assert uc.mem_read(reg(0), 40) == loader[0x444:0x46c]
            result = 0 if case == 'oom' else 27
        elif addr == ALLOC:
            assert reg(1) == 0x50000
            events.append('allocate')
            uc.mem_write(reg(2), struct.pack('<Q', FRESH))
        elif addr == READ:
            assert reg(2) == 0x10000
            events.append('overwrite' if reg(1) == BASE else 'load')
            uc.mem_write(reg(1), core)
            result = len(core)
        elif addr == CURRENT:
            result = 42
        elif addr == QUERY:
            put(reg(1)+8, 144 if reg(0) == TASK else 128)
            put(reg(1)+16, 16 if case == 'dormant' else 2)
            result = int(case == 'query_error')
        elif addr == WAIT:
            if case in ('healthy', 'restored'):
                # Worker poll and exact handler publication tested separately.
                put(UI+0x42c, 8)
                put(KEY, ACTIVE)
        elif addr == SPAWN:
            put(REGISTRY, TASK)
            result = SLOT
        elif addr == START:
            events.append('start')
        uc.reg_write(UC_ARM64_REG_X0, result)
        uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_LR))

    for addr in (READY, CREATE, ALLOC, READ, CURRENT, QUERY, SPAWN, START, WAIT):
        u.hook_add(UC_HOOK_CODE, stub, begin=addr, end=addr)
    u.reg_write(UC_ARM64_REG_X0, 2)
    u.reg_write(UC_ARM64_REG_X0+1, CACHE)
    u.reg_write(UC_ARM64_REG_SP, END)
    u.reg_write(UC_ARM64_REG_LR, END)
    u.emu_start(ENTRY+16, END, count=1000000)
    assert u.reg_read(UC_ARM64_REG_PC) == END and u.reg_read(UC_ARM64_REG_SP) == END
    if 'overwrite' not in events and case not in ('healthy', 'restored'):
        assert u.mem_read(BASE, 0x50000) == old
    if 'allocate' in events:
        assert get(FRESH+0x18480) == 0
    return reg(0), events, get(KEY)


def verify(loader, core):
    new = ['allocate', 'load', 'start']
    for case in ('cold', 'reassigned', 'reused', 'dormant'):
        assert replay(loader, core, case) == (OK, new, STOCK), case
    for case in ('healthy', 'restored'):
        assert replay(loader, core, case) == (OK, [], ACTIVE), case
    for case in ('stalled', 'query_error', 'changed', 'previous_error'):
        assert replay(loader, core, case) == (REFUSED, [], STOCK), case
    assert replay(loader, core, 'other') == (REFUSED, [], 0xd503201f)
    assert replay(loader, core, 'oom') == (0x53395b02, [], STOCK)
    print('PASS 12 loader scenarios')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    with zipfile.ZipFile(next(Path(__file__).resolve().parent.parent.glob('*.zip'))) as z:
        files = {Path(n).name: z.read(n) for n in z.namelist() if '/卡配置B_' in n}
    original, core = files['S9AUTO.BIN'], files['S9CORE.BIN']
    assert replay(original, core, 'reassigned')[1][0] == 'overwrite'
    assert replay(original, core, 'stalled') == (OK, ['overwrite'], ACTIVE)
    patch = restart.candidate(core)
    loader = restart.loader(original, patch)
    assert replay(loader, core, 'mixed') == (0x53395b0a, ['allocate', 'load'], STOCK)
    verify(loader, patch)
