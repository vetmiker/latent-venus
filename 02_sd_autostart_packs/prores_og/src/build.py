"""Offline build of the three pinned DC-S9 0210 profiles for the Latent Venus card API."""

import hashlib
import json
import struct
import sys
from pathlib import Path

import open_gate as og

PACK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACK.parents[1] / "01_state8_base"))
from kit.s9mod import card

IMAGE = "f8691dcbc797ec2380270575f0571af4a08d7ab5e20f182147b8183eb174b75a"
PLAN = "fa667cc94aaab123fea4d8c5bfec7e5cc53a4ef1394c94e13b9178510998255c"


# The loader and feature share a 16 KiB pool. Leave room for both
# allocation headers, the live 2 KiB loader buffer and other users.
ALLOCATION = 0x2C00


def digest(data):
    return hashlib.sha256(data).hexdigest()


def build(image, plan):
    raw = b"".join(struct.pack("<QI", va, len(a)) + a + b for va, a, b, _ in plan)
    if digest(image) != IMAGE or digest(raw) != PLAN or og.FIXED_BASE != 0x11E5AC000:
        raise ValueError("unreviewed image or firmware plan")
    # Only the compiled module knows the destinations. The companion file
    # contains the exact tested image followed by the expected and new values.
    data = bytearray(image)
    table = []
    for va, old, new, _ in plan:
        table.append(
            f".word {va - 2**32}, {len(old)}, {len(data)}, {len(data) + len(old)}"
        )
        data.extend(old + new)
    # Scratch has no static preimage. Reserve a private snapshot for rollback.
    snapshot = (len(data) + 15) & ~15
    table.insert(0, f".word {og.FIXED_BASE - 2**32}, {len(image)}, {snapshot}, 0")
    if snapshot + 16 > ALLOCATION:
        raise ValueError("no space for snapshot header and terminator")
    source = (
        (PACK / "src/feature.s")
        .read_text()
        .format(
            table="\n".join(table),
            size=len(data),
            snapshot=snapshot,
            allocation=ALLOCATION,
            capacity=(ALLOCATION - snapshot - 16) // 8,
            image=len(image),
            count=len(table),
            checksum=card.fnv1a32(data),
            base=og.FIXED_BASE,
        )
    )
    body = og.assemble(source)
    if len(body) > 2016:
        raise ValueError(f"oversize card module: {len(body)}")
    auto = card.pack(card.build(body, kind="autorun"))
    if card.verify(card.parse(auto)):
        raise ValueError("bad module")
    return {"S9AUTO.BIN": auto, "S9OG.DAT": bytes(data)}


def manifest(files, image, plan):
    return {
        "target_firmware": "DC-S9 FW 0210",
        "sd_root_files": {
            name: {
                "size": len(data),
                "sha256": digest(data),
                "payload_fnv1a32": hex(card.fnv1a32(data[16:] if name == "S9AUTO.BIN" else data)),
            }
            for name, data in files.items()
        },
        "image": {"va": hex(og.FIXED_BASE), "size": len(image)},
        "write_addresses": [hex(va) for va, old, new, _ in plan if old != new],
    }


if __name__ == "__main__":
    image, plan = og.fixed_layout()
    files = build(image, plan)
    out = PACK / "sd_root"
    out.mkdir(exist_ok=True)
    for name, data in files.items():
        (out / name).write_bytes(data)
    (PACK / "build_manifest.json").write_text(json.dumps(manifest(files, image, plan), indent=2) + "\n")
