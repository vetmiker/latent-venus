# English OSD with ProRes open gate · DC-S9 0210

**Experimental. This revision has only been tested in ARM64 emulation.** This builds one SD pack from upstream configuration B. It uses the existing State 8 base and unchanged OSD autorun loader. Keep the four generated files together. The standalone OG pack uses the same startup filename.

- **Quality → ProRes OG + All-I** adds 5952 × 3968, 4096 × 2736 and 3840 × 2560 ProRes 422 at 23.98p alongside 43 All-I entries. Select MOV and stop recording before changing this switch or resetting all profiles.
- **NR + Sharp Off** uses upstream S1 independently. **Video only. Still photos can be corrupted while S1 is active.** Switch Photo Style away and back after changing S1.
- Select one video profile at a time. The upstream saved-mode startup option controls automatic reapplication.

## Build and test

Requires Python 3.10+, Unicorn 2, Clang with AArch64 support, llvm-readobj and llvm-objcopy. Run from this directory with a new local output path.

```sh
python -B test_combined.py
python -B combined.py /tmp/s9-english
```

The builder pins the upstream archive. Each fresh package load checks two reads of 6,864 bytes of scratch RAM and fills the restore values in memory only. After upstream package verification, OG accepts all zeros, FF-like words with up to four cleared bits each, or the exact installed image. A retained image stays in place on restore. Unrecognized scratch blocks OG and Reset All while leaving the menu available.

OG and S1 transitions require idle recording controllers, an intact resident package and a fully original or fully applied profile. OG also checks the stock HEVC row. Saved profiles can reapply with ProRes selected. Switch to MOV before disabling OG. Reset All checks both profiles first. On a failed store the guard attempts to reverse its own changes, leaving unfamiliar words alone. This cannot guarantee recovery after power loss or concurrent firmware changes.

The emulator runs the loader validation, toggles, profile operations and reset with mocked display and cache calls. Use `--capture FILE` on the test to replay a private address-to-hex JSON scratch capture. Actual startup, saved selections, menu layout and recording still need camera verification.
