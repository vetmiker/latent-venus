# Q menu restart regression · DC-S9 0210, configuration B

Experimental. A power-switch restart with the previous card sometimes triggered a second restart and left Q unresponsive or opening Panasonic's menu. Removing the battery restored the custom menu. The cause of the physical restart remains unconfirmed.

The original loader can read S9CORE.BIN over a cached address before checking the old task. The core can also accept a matching task priority without confirming that the menu is polling. A display allocation failure after early Q installation can leave the button directed to a stopped worker.

## Changes

- Read the core only into a fresh RTOS allocation. Clear its control and UI pages before use. Require the expected core checksum as well as upstream verification.
- For a retained worker, check the task slot, ID, dormant bit, core version, polling counter and Q handler. Sample progress after 100 scheduler delay units. An ambiguous task blocks a duplicate launch and returns `0x53395b0b`. Restore only the branch matching the cached menu address.
- Publish Q after display allocation. The polling loop can restore its handler if the firmware restores the stock instruction. Keep unknown handlers intact.
- Preserve switch positions during menu input and key release. Firmware 0210 compares packet byte `+0x3e` with the previous mode at `0x11c914ea4`. Clearing the word at `+0x3c` creates false mode changes. The separate dial delta filter at `+0x40` stays in place.

No old pool is freed by address. Repeated task loss with a surviving allocator could exhaust memory. One S9 retained Q after a power-switch restart. Long-term behavior and exclusive use of the UI word at +0x42c remain unverified. The tests model RTOS calls, storage and display services. They do not simulate power loss, hardware timing or lens startup.

## Reproduce offline

Use Python 3.10+, Unicorn 2, Clang with AArch64 support, llvm-readobj and llvm-objcopy. Run from this directory.

```sh
python -B test_loader.py
python -B test_osd_restart.py ../*.zip
```

The loader test starts at the card entry and stops after task launch or refusal. The worker test exercises Q presses, menu dispatch, restored handlers and allocation failures. The [combined tests](../english/README.md) repeat loader checks on both language builds.
