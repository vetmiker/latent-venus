# ProRes open gate for the upstream S9 menu

For DC-S9 firmware 2.1 (0210) with State 8 installed. Choose either this menu build or the [standalone SD pack](../../02_sd_autostart_packs/prores_og/README.md). Both use the same startup filename.

## Menu build

The existing ProRes + All-I profile adds three full-frame ProRes 422 qualities at 23.98p and 59.94 Hz. They appear in descending order at 5952 × 3968, 4096 × 2736 and 3840 × 2560. All 43 All-I entries and the other 16 profiles are preserved.

The upstream startup flag enables ProRes on each fresh package start. Turning it off lasts until restart. Stop recording and select MOV before disabling ProRes. The upstream NR + sharpening switch is independent and **video only**. Disable it before taking still photos.

## Build and test

From this directory, use Python 3.10+, Clang with AArch64 support, llvm-readobj, llvm-objcopy and Unicorn 2 for tests.

```sh
python -B test_combined.py
python -B combined.py ./card --english
```

Use a new output directory. Omit `--english` for the original Chinese labels. Back up existing mod files and copy all four generated files together to the card root. When changing builds, disconnect USB and remove the battery for 30 seconds with the camera off to clear the previous worker. See [rollback](../../README.md#rollback).

The [loader and core](../q_restart/README.md) recheck the profile on startup even with cached settings. The code and tables fit inside the existing 8 KiB ProRes workspace.

On one S9 with the English build, C4K OG survived a power-switch restart and closing Q with Back or a shutter half-press. Earlier builds could lose Q or revert to MOV. The current build still needs sustained recording tests.

### Restoring a saved OG quality

The 0210 stock descriptors for the three OG slots resolve to missing mode `0x264` until the ProRes profile loads. The profile adds one checked call site in the native UI loop. If an idle camera still has the original size and aspect cached for a selected OG row, it refreshes five derived fields and requests Panasonic's time calculation and settings flush. It leaves the saved quality ID alone.

Run `python -B test_preview.py /path/to/ramdump --card /path/to/staged/files` with local 0210 images `full/p05_full.bin`, `full/p06_full.bin` and `p09_full.bin`. The replay models volatile RAM, RTOS calls and media readiness. It checks firmware output fields and the mode sent to the estimator. Actual boot timing, framing, time remaining and clip output require a camera check.
