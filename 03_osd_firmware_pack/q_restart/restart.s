// Configuration B only. Offsets from the start of S9CORE.BIN, header included.
// Keep the original handler and restoration flag (+0x33c) intact. +0x42c
// is a poll counter after the display cleanup result (+0x428).
.text
start:
    b input
    b closed
    b opened
    b allocate
    b publish

// The first check (w14=1) runs before display allocation. Only the
// second call from the initialized polling loop may publish the handler.
publish:
    cbnz w14, start+0x3428-{offset}
    str w9, [x10]
    b start+0x3400-{offset}

// A retained handler must not consume any input until the worker polls.
input:
    ldr w9, [x8, #0x42c]
    cbnz w9, ready
    b start+0x3358-{offset}
ready:
    ldr w9, [x8, #0x350]
    b start+0x306c-{offset}
closed:
    adr x15, start+0x3cc8-{offset}
    b poll
opened:
    adr x15, start+0x3aa0-{offset}
poll:
    ldr w9, [x28, #0x348]
    cbnz w9, stopping
    // The running worker alone can republish its own handler after
    // P06 is restored. Use upstream's stock-or-self comparison.
    ldr x10, =0x11c9e6d90
    ldr w10, [x10]
    ldr w11, =0x97fcc734
    cmp w10, w11
    b.ne tick
    stp x15, x30, [sp, #-16]!
    mov w0, wzr
    bl start+0x3368-{offset}
    ldp x15, x30, [sp], #16
tick:
    ldr w10, [x28, #0x42c]
    adds w10, w10, #1
    csinc w10, w10, wzr, ne
    str w10, [x28, #0x42c]
    mov w9, wzr
    br x15
stopping:
    str wzr, [x28, #0x42c]
    br x15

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
