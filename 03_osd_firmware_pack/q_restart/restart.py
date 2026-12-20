"""Offline candidate for the pinned DC-S9 0210 configuration B core."""
import hashlib
import struct
import subprocess
import tempfile
from pathlib import Path

CORE_SHA = '4defe98a9f59ab82cd54102062f863d9c07e5365f1a4288ac70efb28af534699'
SITES = ((0x6dc, 0xb94002c9), (0x8dc, 0xb9400bea), (0x3068, 0xb9435109),
         (0x3cc4, 0xb9434b89), (0x3a9c, 0xb9434b89), (0x540, 0x94000437))


def seal(result):
    checksum = 0x811c9dc5
    for byte in result[64:]:
        checksum = ((checksum ^ byte) * 0x1000193) & 0xffffffff
    struct.pack_into('<II', result, 4, len(result) - 64, checksum)
    return bytes(result)


def candidate(core):
    if hashlib.sha256(core).hexdigest() != CORE_SHA:
        raise ValueError('Expected unmodified configuration B')
    source = Path(__file__).with_suffix('.s').read_text().format(offset=len(core))
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / 'restart.s'
        obj, raw = src.with_suffix('.o'), src.with_suffix('.bin')
        src.write_text(source)
        subprocess.run(['clang', '--target=aarch64-none-elf', '-c', src, '-o', obj], check=True)
        if b'R_AARCH64' in subprocess.check_output(['llvm-readobj', '--relocations', obj]):
            raise ValueError('Unresolved reference')
        subprocess.run(['llvm-objcopy', '-O', 'binary', '--only-section=.text', obj, raw], check=True)
        result = bytearray(core + raw.read_bytes())
    if len(result) > 49152:
        raise ValueError('Core size limit')
    for index, (site, expected) in enumerate(SITES):
        if struct.unpack_from('<I', core, site)[0] != expected:
            raise ValueError('Unexpected instruction')
        delta = len(core) + 4 * index - site
        struct.pack_into('<I', result, site, 0x14000000 | (delta // 4))
    return seal(result)
