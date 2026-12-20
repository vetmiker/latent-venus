// Linked into the pinned config B core. All code offsets include its header.
.text
start:
    b capture
    b enable
    b restore
    b reset
    b toggle

// The original loader verified the payload. Pin its directory header too.
header:
    adr x9, expected
    mov x10, #0
1:  ldr w11, [x9, x10]
    ldr w12, [x22, x10]
    cmp w11, w12
    b.ne invalid
    add x10, x10, #4
    cmp x10, #32
    b.lo 1b
    mov w0, #0
    ret
invalid:
    ldr w0, =0x53396f1d
    ret

// Keep a checksum and its complement after the resident package.
digest:
    ldr w9, =0x811c9dc5
    ldr w10, =0x1000193
    ldr w11, ={size}
    add x11, x22, x11
    add x12, x22, #32
1:  ldrb w13, [x12], #1
    eor w9, w9, w13
    mul w9, w9, w10
    cmp x12, x11
    b.lo 1b
    ldr w14, [x11, #8]
    eor w9, w9, w14
    mvn w10, w9
    ret

capture:
    stp x30, x9, [sp, #-16]!
    bl header
    cbnz w0, reject
    ldr x9, ={scratch}
    ldr w10, ={slots}
    add x10, x22, x10
    mov w11, #{words}
    // An exact retained image is its own baseline. Never infer the
    // previous boot's original padding or erase the retained image.
    mov w17, #7 // possible matches: zero, FF-like, installed
1:  ldr w13, [x9], #4
    cbz w13, sparse
    bic w17, w17, #1
sparse:
    mvn w14, w13
    mov w15, #4
2:  sub w16, w14, #1
    and w14, w14, w16
    subs w15, w15, #1
    b.ne 2b
    cbz w14, installed
    bic w17, w17, #2
installed:
    ldr w14, [x10, #4]
    cmp w13, w14
    b.eq save
    bic w17, w17, #4
save:
    str w13, [x10], #16
    subs w11, w11, #1
    b.ne 1b
    dmb ish
    mov w11, #{words}
3:  ldr w13, [x9, #-4]!
    ldr w14, [x10, #-16]!
    cmp w13, w14
    b.eq stable
    mov w17, wzr
stable:
    subs w11, w11, #1
    b.ne 3b
    ldr w11, ={size}
    add x11, x22, x11
    str w17, [x11, #8] // Include scratch classification in resident checksum
    bl digest
    stp w9, w10, [x11]
    ldp x30, x9, [sp], #16
    mov w9, #1
    b start+0x29c-{offset}
reject:
    ldp x30, x9, [sp], #16
    b start+0x624-{offset}

// Check controller list and all three activity indicators from the OG pack.
idle:
    ldr x9, =0x12161e290
    ldr x9, [x9]
    tst x9, #7
    b.ne invalid
    ldr x10, =0x110000000
    cmp x9, x10
    b.lo invalid
    ldr x10, =0x11fffffd8
    cmp x9, x10
    b.hi invalid
    add x10, x9, #16
    ldp x11, x12, [x9, #24]
    cmp x11, x10
    b.ne invalid
    cmp x12, x10
    b.ne invalid
    ldr x9, =0x121606810
    ldr x9, [x9]
    cbnz x9, invalid
    ldr x9, =0x12169305c
    ldr w9, [x9]
    cbnz w9, invalid
    ldr x9, =0x11652999a
    ldrb w9, [x9]
    cbnz w9, invalid
    mov w0, #0
    ret

// Return w0 = error, w8 = 1 stock or 2 active, x17/w16 = ops/count.
inspect:
    stp x30, x0, [sp, #-16]!
    bl header
    cbnz w0, inspected
    bl digest
    ldp w12, w13, [x11]
    cmp w12, w9
    b.ne bad
    cmp w13, w10
    b.ne bad
    bl idle
    cbnz w0, inspected
    ldr w0, [sp, #8]
    cmp w0, #14
    b.ne scan
    cbz w14, bad
    ldr x9, ={hevc}
    adr x10, reference
    mov w11, #{refwords}
1:  ldr w12, [x9], #4
    ldr w13, [x10], #4
    cmp w12, w13
    b.ne bad
    subs w11, w11, #1
    b.ne 1b
scan:
    bl start+0xf3c-{offset}
    mov w8, #3
    mov x9, x17
    mov w10, w16
    ldr x11, ={base}
2:  ldr w12, [x9, #4]
    ldr w12, [x11, x12]
    ldp w13, w14, [x9, #8]
    cmp w12, w13
    b.eq 3f
    and w8, w8, #2
3:  cmp w12, w14
    b.eq 4f
    and w8, w8, #1
4:  cbz w8, bad
    add x9, x9, #16
    subs w10, w10, #1
    b.ne 2b
    ldr w9, [sp, #8]
    cmp w9, #14
    b.ne ready
    ldr x9, =0x116527e42
    ldrb w9, [x9]
    cmp w9, #6
    b.eq ready
    // Reapply a saved profile when the camera retained ProRes.
    // Never remove the recording profile while ProRes is selected.
    cmp w9, #9
    b.ne bad
    cmp w8, #1
    b.ne bad
ready:
    mov w0, #0
    b inspected
bad:
    ldr w0, =0x53396f1d
inspected:
    ldr x30, [sp], #16
    ret

// Validate before the native toggle dereferences any operation.
toggle:
    sub w9, w0, #14
    cmp w9, #1
    b.hi passthrough
    stp x30, x0, [sp, #-16]!
    bl inspect
    ldp x30, x9, [sp], #16
    cbnz w0, invalid
    mov w0, w9
passthrough:
    sub sp, sp, #0x20
    b start+0x1420-{offset}

reset:
    stp x30, x0, [sp, #-16]!
    mov w0, #14
    bl inspect
    cbnz w0, reset_done
    mov w0, #15
    bl inspect
reset_done:
    ldr x30, [sp], #16
    cbnz w0, invalid
    sub sp, sp, #0x30
    b start+0x14fc-{offset}

enable:
    sub w9, w0, #14
    cmp w9, #1
    b.ls forward
    sub sp, sp, #0x20
    b start+0xfbc-{offset}
restore:
    sub w9, w0, #14
    cmp w9, #1
    b.ls reverse
    sub sp, sp, #0x20
    b start+0x1020-{offset}
forward:
    mov w9, #1
    b transition
reverse:
    mov w9, #2
transition:
    stp x30, x23, [sp, #-64]!
    stp x24, x25, [sp, #16]
    stp x26, x27, [sp, #32]
    stp w0, w9, [sp, #48]
    bl inspect
    cbnz w0, done
    ldr w24, [sp, #52]
    cmp w8, w24
    b.ne done // already at destination
    mov x23, x17
    mov w25, w16
    mov w26, #0
    mov x27, #16
    cmp w24, #2
    b.eq backwards
    ldr w0, [sp, #48]
    bl start+0xf60-{offset}
    cbnz w0, done
    b step
backwards:
    add x23, x23, x25, lsl #4
    sub x23, x23, #16
    neg x27, x27
step:
    ldp w9, w10, [x23, #8]
    cmp w9, w10
    b.ne change
    add w26, w26, #1
    add x23, x23, x27
    b advance
change:
    bl owned
    b.ne rollback
    add w26, w26, #1
    bl write
    add x23, x23, x27
    cbnz w0, rollback
    ldr w9, [x19, #0x7c]
    add w9, w9, #1
    str w9, [x19, #0x7c]
advance:
    cmp w26, w25
    b.lo step
    b done
rollback:
    eor w24, w24, #3
1:  cbz w26, failed
    sub x23, x23, x27
    ldp w9, w10, [x23, #8]
    cmp w9, w10
    b.eq 2f
    bl owned
    b.ne 2f
    bl write
2:  sub w26, w26, #1
    b 1b
failed:
    dsb ish
    ldr x9, =0x11c339188
    blr x9
    ldr w0, =0x53396f1d
done:
    ldp x26, x27, [sp, #32]
    ldp x24, x25, [sp, #16]
    ldp x30, x23, [sp], #64
    ret
owned:
    ldr x9, ={base}
    ldr w10, [x23, #4]
    ldr w10, [x9, x10]
    ldp w11, w12, [x23, #8]
    cmp w24, #1
    csel w11, w11, w12, eq
    cmp w10, w11
    ret
write:
    mov x0, x23
    mov x1, x22
    cmp w24, #1
    b.ne 1f
    b start+0xbfc-{offset}
1:  b start+0x10e0-{offset}
.balign 4
expected: .byte {header}
reference: .byte {reference}
.ltorg
