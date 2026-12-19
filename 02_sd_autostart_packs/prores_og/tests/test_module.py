"""Check the compiled feature independently of the Latent Venus interpreter."""

import struct
import sys
from pathlib import Path

from unicorn import (
    UC_ARCH_ARM64,
    UC_HOOK_CODE,
    UC_HOOK_MEM_READ,
    UC_HOOK_MEM_WRITE,
    UC_MODE_ARM,
    Uc,
)
from unicorn.arm64_const import (
    UC_ARM64_REG_LR,
    UC_ARM64_REG_SP,
    UC_ARM64_REG_X0,
    UC_ARM64_REG_X1,
    UC_ARM64_REG_X2,
    UC_ARM64_REG_X19,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import build

if not __debug__:
    raise SystemExit("Assertions required")
image, plan = build.og.fixed_layout()
files = build.build(image, plan)
body = files["S9AUTO.BIN"][16:]
data = files["S9OG.DAT"]
base = build.og.FIXED_BASE
scratch = b"\xfb" + b"\xff" * (len(image) - 1)
stock = {base: scratch, **{v: a for v, a, b, k in plan}}
active = {base: image, **{v: b for v, a, b, k in plan}}
order = [addr for addr in stock if stock[addr] != active[addr]]
code, stack, buf, end = 0x11F200010, 0x120100000, 0x11F210010, 0x11F310000
init, alloc, read, free = 0x11CB2ABE0, 0x11CA5EEE0, 0x11CB246A0, 0x11CA5EF00


def test(lost=None, partial=False):
    u = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    pages = set()

    def put(addr, value):
        for p in range(addr & ~4095, addr + len(value), 4096):
            if p not in pages:
                u.mem_map(p, 4096)
                pages.add(p)
        u.mem_write(addr, value)

    for va, v in stock.items():
        put(va, v)
    put(code, body)
    put(stack - 4096, bytes(4096))
    put(0x116527E42, b"\x06")
    put(0x12161E290, struct.pack("<Q", 0x111000000))
    put(0x111000018, struct.pack("<QQ", 0x111000010, 0x111000010))
    for addr in [0x121606810, 0x12169305C, 0x11652999A]:
        put(addr, bytes(8))
    freed = []

    def api(uc, pc, size, user):
        x = uc.reg_read(UC_ARM64_REG_X0)
        if pc == init:
            result = 1
        elif pc == alloc:
            assert x == build.ALLOCATION and x + 2048 + 32 <= 16384
            put(buf - 16, b"\xa5" * (x + 32))
            result = buf
        elif pc == read:
            assert bytes(uc.mem_read(x, 12)) == b"A:\\S9OG.DAT\x00"
            assert uc.reg_read(UC_ARM64_REG_X1) == buf
            assert uc.reg_read(UC_ARM64_REG_X2) == len(data) + 1
            put(buf, data)
            result = len(data)
        else:
            freed.append(x)
            result = 0
        uc.reg_write(UC_ARM64_REG_X0, result)

    for va in (init, alloc, read, free):
        put(va, bytes.fromhex("c0035fd6"))
        u.hook_add(UC_HOOK_CODE, api, begin=va, end=va)
    writes = []

    def track(uc, access, addr, size, val, user):
        if addr in stock:
            writes.append(addr)

    u.hook_add(UC_HOOK_MEM_WRITE, track)
    if lost is not None:

        def drop(uc, access, addr, size, val, user):
            if writes and writes[-1] == lost and writes.count(lost) == 1:
                if partial:
                    i = next(
                        j
                        for j in range(0, len(stock[lost]), 4)
                        if stock[lost][j : j + 4] != active[lost][j : j + 4]
                    )
                    uc.mem_write(lost + i, stock[lost][i : i + 4])
                else:
                    uc.mem_write(lost, stock[lost])

        u.hook_add(UC_HOOK_MEM_READ, drop, begin=lost, end=lost)
    for reg, val in (
        (UC_ARM64_REG_SP, stack),
        (UC_ARM64_REG_LR, end),
        (UC_ARM64_REG_X0, 2),
        (UC_ARM64_REG_X1, 1),
        (UC_ARM64_REG_X19, 123),
    ):
        u.reg_write(reg, val)
    u.emu_start(code, end, count=400000)
    for edge in (buf - 16, buf + build.ALLOCATION):
        assert u.mem_read(edge, 16) == b"\xa5" * 16
    assert freed == [buf] and u.reg_read(UC_ARM64_REG_X19) == 123
    assert u.reg_read(UC_ARM64_REG_SP) == stack
    assert u.reg_read(UC_ARM64_REG_X0) == (0x53396D00 if lost is None else 0x53396D0B)
    if lost is None:
        assert writes == order
    else:
        i = order.index(lost)
        assert writes == order[: i + 1] + order[: i + int(partial)][::-1], (
            hex(lost),
            writes,
        )
    for a, b in (active if lost is None else stock).items():
        assert u.mem_read(a, len(b)) == b, hex(a)


test()
for site in order:
    test(site)
print(
    "PASS Unicorn: exact image, publication order, ABI and 40 dropped-record rollbacks"
)

for site in (base, next(a for a in order if len(stock[a]) == 60)):
    assert (
        sum(
            stock[site][i : i + 4] != active[site][i : i + 4]
            for i in range(0, len(stock[site]), 4)
        )
        > 1
    )
    test(site, partial=True)
print("PASS partial image and mode rollback")

# Nonuniform fill, including exceptions at both ends, must be reversible.
limit = (build.ALLOCATION - len(data) - 16) // 8
sparse = bytearray(b"\xff" * len(image))
for j in range(limit):
    sparse[4 * (j * (len(image) // 4 - 1) // (limit - 1))] = 0xF0
samples = [bytes(len(image)), bytes(sparse)]
if len(sys.argv) == 2:
    import json

    samples.append(bytes.fromhex(json.loads(Path(sys.argv[1]).read_text())[hex(base)]))
for sample in samples:
    stock[base] = sample
    test()
    test(order[-1])
    test(base, partial=True)
print(
    "PASS exact scratch rollback with",
    len(samples),
    "fill patterns and allocation bounds",
)
