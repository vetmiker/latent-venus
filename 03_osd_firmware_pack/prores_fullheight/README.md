# Full-height ProRes for DC-S9 0210

Experimental RC31 profile for a State 8 camera. Enable ProRes + All-I in Q,
then choose ProRes in Rec. File Format at 59.94 Hz. These five full-frame
ProRes 422 rows run at 23.98p, ordered by output pixel count.

| Badge | Recorded pixels | Nominal Mbps |
| --- | ---: | ---: |
| 6K | 5952 × 3968 | 1015 |
| 6:5 | 3840 × 3200 | 529 |
| C4K | 4096 × 2736 | 482 |
| 4:3 | 3840 × 2880 | 476 |
| UHD | 3840 × 2560 | 423 |

6:5 and 4:3 crop the sides of the full-height frame. The LCD preview and
white guide follow the crop, including with 2× desqueeze. The live bar
uses native width badges. Check Rec Quality for the exact aspect.

## Build and verify

Use Python 3.10+, Clang with AArch64 support, llvm-readobj and llvm-objcopy.
Tests require Unicorn 2. Run from this directory.

```sh
python -B test_package.py
python -B build.py out
python -B test_preview.py /path/to/ramdump --card out
```

The optional preview replay needs local 0210 captures at
`full/p05_full.bin`, `full/p06_full.bin` and `p09_full.bin`. It models OS
calls and media readiness. Test clips, startup timing and actual framing
still need verification on camera with this combined build.

Back up the card's mod files. Replace only S9MOD.PKG in the extracted
RC31 or RC31_EN pack with the generated file. Use one startup pack per
card. The standalone gyro/HEVC pack uses its own S9AUTO.BIN. Keep RC31's
normal startup settings. Before rollback select MOV and disable ProRes,
then power down and restore the original package.

## Scope

Only profile 11 changes. It reuses quality IDs 1DB, 1D4, 1D7, 1D8 and
1DD, including the original 1DD mapping to mode 467. Reselect the
desired quality after switching builds. The mode and setup records
include two repurposed 29.97p donors (3B7 and 3B3). The native engine
owns the entire 8 KiB ProRes workspace. All 43 All-I rows are retained.
