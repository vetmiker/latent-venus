### Keep the mode selector stable in Q

From this folder run `python -B build.py RC31_EN out` (or use `RC31`).
Replace only S9CORE.BIN in the matching extracted RC31 pack. Restore the
original file to undo. This experimental change preserves all four switch
bytes at +0x3c during Q and key release, including the selector at +0x3e.
Dial deltas are still cleared. Run `python -B test_filter.py` with Unicorn
to compare the two instruction pairs against stock. On camera, check Q
followed by Back and by half-shutter with a custom video preset selected.
