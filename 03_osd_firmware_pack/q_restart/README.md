# DC-S9 0210 Q-button restart regression

Offline candidate for configuration B. It takes the original core as input and produces bytes in memory. No card writer, firmware image, translation or ProRes changes are included here.

## Reproduce

With Python 3.10+, Unicorn 2, Clang for AArch64, llvm-readobj and llvm-objcopy, run from this directory.

```sh
python -B test_osd_restart.py ../*.zip
```

An optional `--english FILE` repeats each case with a label-only translation of the same core. The test rejects executable changes in that input.

## Findings

On one DC-S9, Q worked after battery removal but stopped opening either menu after a power-switch restart with the card inserted. Disabling SD autorun restored Panasonic Q. This also occurred with an English-only translation and upstream profiles disabled. An unexpected restart was observed. No failed-session task dump is available.

In the bundled core, the call at file offset `0x500` installs the key handler before the display pool is allocated at `0x540`. Allocation failure exits the worker at `0x5e4` without uninstalling the handler. The handler consumes Q and queues a request even though no worker is polling. Forced failures reproduce this in the untranslated core too.

A second path at `0x8a8` accepts a successful task query and matching priority without checking task status or the firmware slot. The 0210 P05 dump shows the task registry update at `0x10f943ad8` and a status bit 4 check before starting a task at `0x10f943d38`. The core itself reads the slot at `0x854..0x874`.

## Candidate

Clear a readiness word on entry, forward keys until a worker polls, reject dormant tasks and stale slot mappings, and retry only allocation error `0x53396f14` twice at 200 ms intervals. Preserve other errors. No tasks are killed. An unresponsive task that still matches the slot and priority leaves Panasonic Q available until polling resumes.

Tests use simulated RTOS responses, a modeled Q press and release, and stubbed layer services, drawing and cleanup. They run the handler and startup branches, not a physical power cycle. The failure injections explain ways to lose Q. Neither is established as the cause of the reported hardware restart. The readiness word at UI offset `0x42c` is unused by the examined build. Recheck its ownership before porting. Hardware acceptance remains pending.
