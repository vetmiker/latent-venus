"""Run with Python and Unicorn from this folder."""
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM
from unicorn.arm64_const import UC_ARM64_REG_X1
from build import ARCHIVES, PACK, SITES, build, fnv1a32, struct, zipfile

for version in ARCHIVES:
    with zipfile.ZipFile(PACK / f'S9_0210_B_{version}.zip') as archive:
        stock = archive.read('S9CORE.BIN')
    core = build(version)
    assert struct.unpack_from('<II', core, 4) == (len(stock)-64, fnv1a32(core[64:]))
    assert all(i // 4 * 4 in (8, *SITES) for i, (a,b) in enumerate(zip(stock,core)) if a != b)
    for site in SITES:
        for binary, expected in [(stock, bytes(4)), (core, b'ABCD')]:
            cpu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
            cpu.mem_map(0x1000, 0x2000)
            cpu.mem_write(0x1000, binary[site:site+8])
            cpu.mem_write(0x203c, b'ABCDEFGH')
            cpu.reg_write(UC_ARM64_REG_X1, 0x2000)
            cpu.emu_start(0x1000, 0x1008)
            assert cpu.mem_read(0x203c, 8) == expected + bytes(4)
    print(version, 'passed')
