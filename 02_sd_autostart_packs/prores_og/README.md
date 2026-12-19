# ProRes 422 open gate · DC-S9 firmware 2.1 (0210)

Adds three full-frame modes at 23.98p (59.94 Hz), listed in descending resolution.

| Menu | Recorded pixels |
|---|---|
| 6K OG | 5952 × 3968 |
| C4K OG | 4096 × 2736 |
| UHD OG | 3840 × 2560 |

Live view uses the camera’s separate format, resolution, profile and frame-rate fields for these modes in both display layouts. Firmware replay verified the drawing calls. LCD spacing still needs a camera check.

## Use

Requires the [State 8 base](../../01_state8_base/README.md), a separate flash modification. This pack applies RAM changes at startup. Use it alone. Other packs share the same startup filename.

1. Select MOV and 59.94 Hz. Power off and wait for card activity to stop.
2. Back up any existing startup pack. Copy both files from [sd_root](sd_root/) to the card root.
3. Cold boot with the card inserted. Select **Rec. File Format → Apple ProRes**, then **Rec Quality**.

**Return to MOV before powering off.** The pack runs once at startup and skips installation if another format is selected, the recorder is busy, or memory or firmware checks fail.

To disable, power off in MOV, wait for card activity to stop and remove both pack files. Remove the battery for 5–10 seconds before restarting. The State 8 base remains installed.

## Verification

Before the live-view update, one cold boot produced three short, decodable 10-bit ProRes 422 clips with stereo PCM audio. The 6K sample averaged 174 MB/s. Sustained recording, repeated boots and exclusive use of the fixed RAM region remain unverified. The recording buffer shrinks from 254 to 128 MiB.

## Offline checks

Use Python 3.10+, Clang with AArch64 support, llvm-readobj, llvm-objcopy, Unicorn 2 and Capstone. From this folder run

```sh
python -B tests/test_pack.py
python -B tests/test_module.py
```

The tests rebuild in memory, compare both card files and the manifest, and exercise startup and rollback. To regenerate the files, run `python -B src/build.py`. The builder reuses the [pinned menu specifications](../prores_alli/spec/) and adapts the [MIT-licensed recording code](https://github.com/vetmiker/lumix-s9-mod/tree/0cc03b409f2ed9dc101d0aa2b731ac7808058a91/experimental_prores_og).
