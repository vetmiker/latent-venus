"""Replay the installed 6K65 display branches with simulated UI inputs."""

import struct
import unittest

from camera_model import Camera, L, STACK, STACK_SIZE
from unicorn.arm64_const import UC_ARM64_REG_SP, UC_ARM64_REG_PC
import preview


class Preview(unittest.TestCase):
    def test_routes(self):
        cam = Camera("6K65").boot()
        u = cam.uc
        self.assertEqual(cam.state(L.S_VID), 1)
        for page, size in (
            (0x116527000, 0x3000),
            (0x11CC85000, 4096),
            (0x11CC5F000, 4096),
            (0x11E783000, 4096),
        ):
            u.mem_map(page, size)
        # Stub only the stock setup getter. The monitor and guide fallbacks
        # stop on entry to the native calculators.
        u.mem_write(0x11CC85D30, bytes.fromhex("c0035fd6"))
        sp, buf = STACK + STACK_SIZE - 256, STACK + 256
        monitor = 0x116A9EF80
        for qid, fmt, override in [
            (0x13A, 6, 0),
            (0x13B, 6, 0),
            (0x13C, 6, 0),
            (0x13A, 9, 0),
            (0x13B, 6, 1),
        ]:
            active = fmt == 6 and not override and qid in (0x13A, 0x13B)
            u.mem_write(0x116528928, struct.pack("<H", qid))
            u.mem_write(0x116527E42, bytes([fmt]))
            u.mem_write(0x11652999A, bytes([override]))
            for site, _, entry in preview.SITES:
                for control in (False, True):
                    pair = (4, 3) if control else (3, 2)
                    u.mem_write(buf, struct.pack("<II", *pair))
                    u.mem_write(buf + 0xA4, struct.pack("<II", *pair))
                    scale = 100 if entry == 2 else 1
                    packed = (600 | 200 << 32) if entry == 2 else (3 | 2 << 32)
                    args = [
                        (buf, 0, 0),
                        (monitor, packed, buf),
                        (monitor, packed, buf),
                        (0x200, buf, buf + 2),
                    ][entry]
                    if control and entry == 1:
                        args = (monitor + 8, packed, buf)
                    for i, v in enumerate(args):
                        u.reg_write(cam.X[i], v)
                    u.reg_write(cam.X[26], int(not control))
                    u.reg_write(cam.X[23], 0)
                    u.reg_write(UC_ARM64_REG_SP, sp)
                    changed = active and not control
                    end = [
                        site + 4,
                        0x11CC5FB10,
                        0x11CC5FB10,
                        site + 4 if changed else 0x11E783870,
                    ][entry]
                    u.emu_start(site, end, count=120)
                    self.assertEqual(u.reg_read(UC_ARM64_REG_PC), end)
                    self.assertEqual(u.reg_read(UC_ARM64_REG_SP), sp)
                    if entry == 0:
                        self.assertEqual(
                            struct.unpack("<II", cam.rd(buf, 8)),
                            (6, 5) if changed else pair,
                        )
                    elif entry == 3:
                        if changed:
                            self.assertEqual(
                                struct.unpack("<HH", cam.rd(buf, 4)), (6, 5)
                            )
                    else:
                        self.assertEqual(
                            u.reg_read(cam.X[1]),
                            (6 * (200 if entry == 2 else 1) | (5 * scale) << 32)
                            if changed
                            else packed,
                        )


if __name__ == "__main__":
    unittest.main()
