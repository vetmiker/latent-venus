// Configuration B, DC-S9 0210. Enter after upstream's cache bounds check.
// Never load from SD into a cached pointer. Only a new RTOS allocation
// reaches the file read. The old worker may still be executing there.
.text
start:
    b retained
    b initialize
    b fresh
    b pair
pair:
    // Keep the upstream payload check and reject mixed card versions.
    ldr w13, [x23, #8]
    ldr w10, ={checksum}
    cmp w13, w10
    b.ne start+0x3b0-{offset}
    b start+0x2d4-{offset}
retained:
    ldr x25, =0x11c9e6d90
    ldr w26, =0x97fcc734
    add x9, x24, #3, lsl #12
    add x9, x9, #0x58
    sub x9, x9, x25
    asr x9, x9, #2
    sbfx x10, x9, #0, #26
    cmp x9, x10
    b.ne fresh
    and w28, w9, #0x3ffffff
    mov w10, #0x94000000
    orr w28, w28, w10
    ldr w9, [x25]
    cmp w9, w28
    b.eq inspect
    cmp w9, w26
    b.ne refused
inspect:
    add x22, x24, #16, lsl #12
    ldr w9, [x22]
    ldr w10, =0x42433953
    cmp w9, w10
    b.ne stale
    ldr x9, [x22, #0x30]
    cmp x9, x24
    b.ne stale
    ldr w11, [x22, #0x14]
    sub w12, w11, #1
    cmp w12, #0x3fe
    b.hi stale
    mov w12, #24
    ldr x13, =0x10fae4d84
    madd x13, x11, x12, x13
    ldr w0, [x22, #0x10]
    cbz w0, stale
    ldr w12, [x13]
    cmp w0, w12
    b.ne stale
    sub sp, sp, #0x60
    mov x1, sp
    ldr x9, =0x10f959e80
    blr x9
    ldr w10, [sp, #16]
    add sp, sp, #0x60
    cbnz w0, uncertain
    tbnz w10, #4, stale
    // Don't start a second worker over a live or ambiguous task.
    ldr w9, [x24, #8]
    ldr w10, ={checksum}
    cmp w9, w10
    b.ne uncertain
    add x22, x22, #8, lsl #12
    ldr w23, [x22, #0x42c]
    mov w0, #100
    ldr x9, =0x10f959f40
    blr x9
    ldr w9, [x22, #0x42c]
    cmp w9, w23
    b.eq uncertain
    ldr w9, [x25]
    cmp w9, w28
    b.ne uncertain
    ldr w22, =0x53396f00
    b start+0x33c-{offset}
uncertain:
    mov w23, #1
    b detach
stale:
    mov w23, #0
detach:
    // Restore only this slot's exact branch. Leave other handlers alone.
    ldr w9, [x25]
    cmp w9, w28
    b.ne detached
    str w26, [x25]
    dc cvau, x25
    dsb ish
    ic ivau, x25
    dsb ish
    isb
detached:
    cbnz w23, refused
fresh:
    ldr x9, =0x11c9e6d90
    ldr w10, [x9]
    ldr w11, =0x97fcc734
    cmp w10, w11
    b.ne refused
    adr x1, start+0x444-{offset}
    b start+0x100-{offset}
refused:
    ldr w21, =0x53395b0b
    b start+0x410-{offset}
initialize:
    // Newly allocated pages can contain the last task's ID and CFG.
    add x9, x24, #16, lsl #12
    add x10, x24, #32, lsl #12
1:  stp xzr, xzr, [x9], #16
    cmp x9, x10
    b.lo 1b
    mov x0, x24
    b start+0x1fc-{offset}
.ltorg
