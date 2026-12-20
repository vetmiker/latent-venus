// Configuration B only. Offsets from the start of S9CORE.BIN, header included.
// Keep the original handler and restoration flag (+0x33c) intact. +0x42c
// is a separate readiness word after the display cleanup result (+0x428).
.text
start:
    b enter
    b check_task
    b input
    b closed
    b opened
    b allocate

enter:
    add x9, x22, #8, lsl #12
    str wzr, [x9, #0x42c]
    ldr w9, [x22]
    b start+0x6e0-{offset}

check_task:
    ldr w10, [sp, #8]
    cbnz w9, resume
    // DC-S9 0210 task status. P05 0x10f943d38 tests bit 4 for dormant.
    ldr w11, [sp, #16]
    tbnz w11, #4, restart
    // Compare the firmware slot and RTOS ID recorded by the original
    // creator at 0x850..0x874. Never trust a priority match alone.
    ldr w11, [x22, #0x14]
    sub w12, w11, #1
    cmp w12, #0x3fe
    b.hi restart
    mov w12, #24
    ldr x13, =0x10fae4d84
    madd x13, x11, x12, x13
    ldr w12, [x13]
    ldr w11, [x22, #0x10]
    cmp w11, w12
    b.eq resume
restart:
    mov w9, #1
resume:
    b start+0x8e0-{offset}

// A retained handler must not consume any input until the worker polls.
input:
    ldr w9, [x8, #0x42c]
    cbnz w9, ready
    b start+0x3358-{offset}
ready:
    ldr w9, [x8, #0x350]
    b start+0x306c-{offset}
closed:
    ldr w9, [x28, #0x348]
    cbnz w9, 1f
    mov w10, #1
    str w10, [x28, #0x42c]
1:  b start+0x3cc8-{offset}
opened:
    ldr w9, [x28, #0x348]
    cbnz w9, 1f
    mov w10, #1
    str w10, [x28, #0x42c]
1:  b start+0x3aa0-{offset}

// Only retry transient pool creation/allocation failure. The stock
// allocator frees failed allocations before returning. Preserve all errors.
allocate:
    stp x23, x30, [sp, #-16]!
    mov w23, #3
1:  str w23, [sp]
    bl start+0x161c-{offset}
    ldr w9, =0x53396f14
    cmp w0, w9
    b.ne 2f
    ldr w23, [sp]
    subs w23, w23, #1
    b.eq 2f
    mov w0, #200
    ldr x9, =0x10f959f40
    blr x9
    b 1b
2:  ldr x30, [sp, #8]
    add sp, sp, #16
    b start+0x544-{offset}
.ltorg
