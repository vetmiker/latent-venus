"""Preserve physical switch state in both RC31 Q input filters."""
import argparse
import hashlib
from pathlib import Path
import struct
import sys
import zipfile

PACK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PACK.parent / '01_state8_base'))
from kit.s9mod.card import fnv1a32

ARCHIVES = {
    'RC31': 'd85781117f6902de6d31830cedb0a5b6f8c0689732ed225450d02714bd38e10c',
    'RC31_EN': 'b3fd55240697a2b1906644382c8b4630be2d96d9c71f9213ac35fba6d7bea298',
}
SITES = (0x4af0, 0x4d0c)


def build(version):
    path = PACK / f'S9_0210_B_{version}.zip'
    if hashlib.sha256(path.read_bytes()).hexdigest() != ARCHIVES[version]:
        raise ValueError('Unexpected RC31 archive')
    with zipfile.ZipFile(path) as archive:
        core = bytearray(archive.read('S9CORE.BIN'))
    for site in SITES:
        # Preserve the word containing the mode selector at +0x3e.
        # Leave the adjacent dial-delta clear at +0x40 intact.
        if struct.unpack_from('<II', core, site) != (0xb9003c3f, 0xb900403f):
            raise ValueError('Unexpected input filter')
        struct.pack_into('<I', core, site, 0xd503201f)
    struct.pack_into('<I', core, 8, fnv1a32(core[64:]))
    return bytes(core)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('version', choices=ARCHIVES)
    parser.add_argument('directory', type=Path)
    args = parser.parse_args()
    data = build(args.version)
    args.directory.mkdir(exist_ok=True)
    with (args.directory / 'S9CORE.BIN').open('xb') as output:
        output.write(data)
