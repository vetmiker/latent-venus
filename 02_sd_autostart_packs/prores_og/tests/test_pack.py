"""Run the upstream ARM64 boot rehearsal against the compiled OG card pair."""

import json
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "01_state8_base"))
from kit.s9mod import bootrehearsal as br

import build

if not __debug__:
    raise SystemExit("Do not disable assertions")
image, plan = build.og.fixed_layout()
files = build.build(image, plan)
assert build.manifest(files, image, plan) == json.loads((build.PACK / "build_manifest.json").read_text())
for name, content in files.items():
    assert (build.PACK / "sd_root" / name).read_bytes() == content, name
base = build.og.FIXED_BASE
data = files["S9OG.DAT"]
heap = 0x11F200810
stock = {addr: old for addr, old, new, _ in plan}
stock[base] = b"\xff" * len(image)
active = {addr: new for addr, old, new, _ in plan}
active[base] = image


def run(
    label,
    cards=files,
    initial=stock,
    expected=None,
    fail=False,
    fmt=6,
    init=1,
    busy=False,
    ready=True,
):
    words = {
        0x116527E40: fmt << 16,
        0x121606810: int(busy),
        0x121606814: 0,
        0x12169305C: 0,
        0x116529998: 0,
    }
    words.update(
        {
            0x12161E290: 0x11000000,
            0x12161E294: int(ready),
            0x111000018: 0x11000010,
            0x11100001C: 1,
            0x111000020: 0x11000010,
            0x111000024: 1,
        }
    )
    for addr, blob in initial.items():
        for i, (word,) in enumerate(struct.iter_unpack("<I", blob)):
            words[addr + 4 * i] = word
    allocs = []
    frees = []

    loader_live = False

    def alloc(m):
        nonlocal loader_live
        size = m.get(0)
        if size == 2048:
            assert not loader_live
            loader_live = True
            return 0x11F200000
        assert loader_live
        if fail or 2048 + 32 + ((size + 15) & ~15) > 16384:
            return 0
        assert size == build.ALLOCATION
        allocs.append(heap)
        m.mem.write_bytes(heap, bytes(size))
        return heap

    def free(m):
        nonlocal loader_live
        if m.get(0) == 0x11F200000:
            loader_live = False
        else:
            frees.append(m.get(0))
        return 0

    r = br.rehearse(
        cards,
        card_init=init,
        firmware_words=words,
        limit=600000,
        alloc_base=0x11F200000,
        extra_hooks={0x11CA5EEE0: ("ALLOC", alloc), 0x11CA5EF00: ("FREE", free)},
    )
    assert not r.unknown and not r.lr_mismatches, (r.unknown, r.lr_mismatches)
    assert (
        r.halt.get("target") == br.ORIGINAL_ENTRY and r.halt["status"] == "tail_jump"
    ), r.halt
    assert allocs == frees, (allocs, frees)
    for addr, blob in (initial if expected is None else expected).items():
        assert r.memory.read_bytes(addr, len(blob)) == blob, (
            label,
            hex(addr),
            r.card_reads,
        )
    print("PASS", label, flush=True)


run("cold boot", expected=active)
run("repeat", initial=active)
run("zero scratch", initial={**stock, base: bytes(len(image))}, expected=active)
run("missing card", cards={})
run("missing data", cards={"S9AUTO.BIN": files["S9AUTO.BIN"]})
run("failed init", init=0)
run("failed allocation", fail=True)
run("other format", fmt=9)
run("recording active", busy=True)
run("registry unavailable", ready=False)
run("recording subsystem unavailable", initial={**stock, build.og.SIXK_SITE: bytes(4)})
run("damaged module", cards={**files, "S9AUTO.BIN": files["S9AUTO.BIN"][:-1] + b"\x7f"})
for label, bad in [
    ("truncated", data[:-1]),
    ("oversize", data + b"x"),
    ("corrupt", b"BAD" + data[3:]),
]:
    run(label, cards={**files, "S9OG.DAT": bad})
for addr in [base, plan[0][0], plan[-1][0], 0x11E8ACB1C, 0x11E8ACE84, build.og.SIXK_SITE]:
    run(f"conflict {addr:x}", initial={**stock, addr: b"\x55" * len(stock[addr])})

limit = (build.ALLOCATION - len(data) - 16) // 8
for count in [limit, limit + 1]:
    patterned = b"\xfe\xff\xff\xff" * count + b"\xff" * (len(image) - 4 * count)
    run(
        f"snapshot capacity {count}",
        initial={**stock, base: patterned},
        expected=active if count == limit else None,
    )
