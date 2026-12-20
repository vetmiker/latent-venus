"""Offline candidate for the pinned DC-S9 0210 configuration B core."""
import hashlib
import struct
import subprocess
import tempfile
from pathlib import Path

CORE_SHA = '4defe98a9f59ab82cd54102062f863d9c07e5365f1a4288ac70efb28af534699'
SITES = ((0x3068, 0xb9435109),
         (0x3cc4, 0xb9434b89), (0x3a9c, 0xb9434b89), (0x540, 0x94000437),
         (0x33fc, 0xb9000149))


def seal(result, header=64):
    checksum = 0x811c9dc5
    for byte in result[header:]:
        checksum = ((checksum ^ byte) * 0x1000193) & 0xffffffff
    struct.pack_into('<II', result, 4, len(result) - header, checksum)
    return bytes(result)


def candidate(core):
    if hashlib.sha256(core).hexdigest() != CORE_SHA:
        raise ValueError('Expected unmodified configuration B')
    result = extend(core, 'restart.s', SITES, 49152)
    # The store at +0x3c clears the mode selector (+0x3e) along with
    # other switches. Keep the separate dial delta clear at +0x40.
    for site in (0x31c0, 0x3350):  # key release and open menu
        if struct.unpack_from('<II', result, site) != (0xb9003c3f, 0xb900403f):
            raise ValueError('Unexpected input filter')
        struct.pack_into('<I', result, site, 0xd503201f)  # nop
    return seal(result)


def loader(original, core):
    if hashlib.sha256(original).hexdigest() != '068fcbf9a0cb7a88432dd85a84e4b335dfb81cfaad7e17f681306fb9487c1536':
        raise ValueError('Expected configuration B loader')
    sites = ((0xf8, 0x14000040), (0x1f8, 0xaa1803e0), (0xfc, 0x10001a41),
             (0x2d0, 0xb9400aed))
    result = extend(original, 'loader.s', sites, 2048, checksum=struct.unpack_from('<I', core, 8)[0])
    return seal(result, 16)


def extend(core, filename, sites, limit, **values):
    source = Path(__file__).with_name(filename).read_text().format(offset=len(core), **values)
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / 'restart.s'
        obj, raw = src.with_suffix('.o'), src.with_suffix('.bin')
        src.write_text(source)
        subprocess.run(['clang', '--target=aarch64-none-elf', '-c', src, '-o', obj], check=True)
        if b'R_AARCH64' in subprocess.check_output(['llvm-readobj', '--relocations', obj]):
            raise ValueError('Unresolved reference')
        subprocess.run(['llvm-objcopy', '-O', 'binary', '--only-section=.text', obj, raw], check=True)
        result = bytearray(core + raw.read_bytes())
    if len(result) > limit:
        raise ValueError('Module size limit')
    for index, (site, expected) in enumerate(sites):
        if struct.unpack_from('<I', core, site)[0] != expected:
            raise ValueError('Unexpected instruction')
        delta = len(core) + 4 * index - site
        struct.pack_into('<I', result, site, 0x14000000 | (delta // 4))
    return result
