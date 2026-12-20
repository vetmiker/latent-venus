# ProRes open gate for the upstream S9 menu

**Do not install build 8328c81.** A DC-S9 running firmware 2.1 rebooted unexpectedly after the first load and lost Q-button operation. The cause is unresolved. The replacement is an offline candidate. The emulator did not reproduce the hardware restart.

For recovery, power off after card activity stops, disconnect USB, remove the SD card and take the battery out for 30 seconds. Boot normally without the card. Keep the affected card out until its root `S9AUTO.BIN` is disabled. See [upstream rollback](../../README.md#rollback).

## Offline investigation

The existing ProRes + All-I profile adds three full-frame ProRes 422 qualities at 23.98p and 59.94 Hz. They appear in descending order at 5952 × 3968, 4096 × 2736 and 3840 × 2560. All 43 All-I entries and the other 16 profiles are preserved.

The upstream startup flag enables ProRes on each fresh package start. Turning it off lasts until restart. Stop recording and select MOV before disabling ProRes. The upstream NR + sharpening switch is independent and **video only**. Disable it before taking still photos.

## Test

From this directory, use Python 3.10+, Clang with AArch64 support, llvm-readobj, llvm-objcopy and Unicorn 2 for tests.

```sh
python -B test_combined.py
```

Omit `--english` for the original Chinese menu. English changes only text slots and their checksum. Both builds pair the [revised loader and core](../q_restart/README.md). Keep the generated files together. The OG build also runs the original startup preflight and apply loop when cached settings exist. A cached menu selection alone cannot establish that the recording sites are still installed. The package places the OG code and tables inside the existing 8 KiB ProRes workspace.

The emulator checks the native profile engine and live-view dispatch. It cannot verify the LCD, physical Q button, recording or power-switch behavior. Test these on the camera before relying on the build.
