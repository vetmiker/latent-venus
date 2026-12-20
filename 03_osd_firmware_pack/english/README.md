# English OSD with ProRes open gate · DC-S9 0210

**Offline experiment only.** Runs in memory and produces no camera files. The existing OG SD pack and upstream OSD archive remain unchanged.

The English menu uses the existing 114 string slots. **Quality → ProRes OG + All-I** keeps all 43 All-I rows and adds 5952 × 3968, 4096 × 2736 and 3840 × 2560 ProRes 422 at 23.98p to the same menu. One profile owns the shared gates and menu pointers. The separate **NR + Sharp Off** switch uses upstream S1 unchanged. S1 is video-only. Still photos can be corrupted while it is active.

The 14 video profiles remain mutually exclusive. The tests cover RAM coexistence with each one individually. They cannot establish sensor behavior, actual recording, OSD appearance or persistence across boots.

## Run

Requires Python 3.10+, Unicorn 2, Clang with AArch64 support, llvm-readobj and llvm-objcopy. Run from this directory.

```sh
python -B test_combined.py
```

The test uses the bundled OSD core's ARM64 profile routines and synthetic memory. An optional `--capture FILE` accepts a local JSON object keyed by hexadecimal address, containing the 6,864-byte scratch snapshot in hex. Keep captures private.

## Why deployment is blocked

The last test stops the original menu toggle at its restore call. It reaches restore even when the current scratch state matches neither the snapshot nor the active image. This matters because the scratch contents can change across boots. Upstream bulk restore also clears the destination, so it cannot reproduce the original sparse contents.

The host model accepts only a fully stock or fully applied profile. A camera implementation still needs that check on every transition, a fresh per-boot snapshot, idle and MOV checks, read-only HEVC validation, and recovery from interrupted writes. Confirm LCD layout and profile persistence on hardware before release.
