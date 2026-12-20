# ProRes open gate for the upstream S9 menu

Experimental SD build for the DC-S9 on firmware 2.1 (0210) with the State 8 base installed.

The existing ProRes + All-I profile adds three full-frame ProRes 422 qualities at 23.98p and 59.94 Hz. They appear in descending order at 5952 × 3968, 4096 × 2736 and 3840 × 2560. All 43 All-I entries and the other 16 profiles are preserved.

The upstream startup flag enables ProRes on each fresh package start. Turning it off lasts until restart. Stop recording and select MOV before disabling ProRes. The upstream NR + sharpening switch is independent and **video only**. Disable it before taking still photos.

## Build

From this directory, use Python 3.10+, Clang with AArch64 support, llvm-readobj, llvm-objcopy and Unicorn 2 for tests.

```sh
python -B test_combined.py
python -B combined.py --english /tmp/s9-og
```

Omit `--english` for the original Chinese menu. English changes only text slots and their checksum. Both builds use configuration B's original loader, button handling, verification and reset code. The package places the OG code and tables inside the existing 8 KiB ProRes workspace.

Back up the previous SD files and copy the four output files together to the card root. Keep `S9MOD.CFG` for saved options. For the first start after changing builds, power off, wait for card activity to stop and remove the battery briefly to clear the previous build from RAM.

The emulator checks the native profile engine and live-view dispatch. It cannot verify the LCD, physical Q button, recording or power-switch behavior. Test these on the camera before relying on the build.
