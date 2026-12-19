// Latent Venus card feature only. No boot-base or flash changes.
// x19 = staging buffer, x20 = current row, x21 = end, x22 = first.
// x23 = return status, x24 = next row to undo.
.text
entry:
    stp x29, x30, [sp, #-64]!
    stp x19, x20, [sp, #16]
    stp x21, x22, [sp, #32]
    stp x23, x24, [sp, #48]
    mov x19, xzr
    mov w23, #1
    cbz x1, finish
    cmp w0, #2
    b.ne finish
    ldr x9, =0x11cb2abe0
    blr x9
    cmp w0, #1
    b.ne finish
    mov w23, #3
    mov w0, #{allocation}
    ldr x9, =0x11ca5eee0
    blr x9
    cbz x0, finish
    mov x19, x0
    mov w23, #4
    adr x0, filename
    mov x1, x19
    mov w2, #{size}+1
    ldr x9, =0x11cb246a0
    blr x9
    mov w2, #{size}
    cmp w0, w2
    b.ne finish
    mov x0, x19
    ldr w3, =2166136261
    ldr w4, =16777619
hash:
    ldrb w5, [x0], #1
    eor w3, w3, w5
    mul w3, w3, w4
    subs w2, w2, #1
    b.ne hash
    ldr w4, ={checksum}
    cmp w3, w4
    b.ne finish

    // Require stock MOV and a stopped recorder. Refuse other sessions.
    mov w23, #9
    ldr x0, =0x116527e42
    ldrb w0, [x0]
    cmp w0, #6
    b.ne finish
    ldr x0, =0x12161e290
    ldr x0, [x0]
    and x1, x0, #7
    cbnz x1, finish
    ldr x1, =0x110000000
    cmp x0, x1
    b.lo finish
    ldr x1, =0x11fffffd8
    cmp x0, x1
    b.hi finish
    add x1, x0, #16
    ldp x2, x3, [x0, #24]
    cmp x2, x1
    b.ne finish
    cmp x3, x1
    b.ne finish
    ldr x0, =0x121606810
    ldr x0, [x0]
    cbnz x0, finish
    ldr x0, =0x12169305c
    ldr w0, [x0]
    cbnz w0, finish
    ldr x0, =0x11652999a
    ldrb w0, [x0]
    cbnz w0, finish

    // Accept all-zero scratch or only FF-like words, as in FixedGate.
    adr x22, records
    add x21, x22, #16*{count}
    ldr x0, ={base}
    // Store the fill and only deviations from it. Reserve the last
    // tuple for a terminator. No firmware writes on snapshot overflow.
    mov w10, #{snapshot}
    add x10, x19, x10
    ldr w12, [x0]
    cbz w12, fill
    mov w12, #-1
fill:
    str w12, [x10]
    add x11, x10, #8
    mov w9, #{capacity}
    mov x2, xzr
    mov w8, #{image}
snapshot_loop:
    ldr w3, [x0, x2]
    cmp w3, w12
    b.eq snapshot_next
    cbz w12, finish
    mvn w4, w3
    .rept 4
    sub w5, w4, #1
    and w4, w4, w5
    .endr
    cbnz w4, finish
    cbz w9, finish
    stp w2, w3, [x11]
    add x11, x11, #8
    sub w9, w9, #1
snapshot_next:
    add x2, x2, #4
    cmp x2, x8
    b.ne snapshot_loop
    str w8, [x11]

// Read original words in order without expanding the snapshot. All other
// sources (including the desired image) remain plain byte strings.
.macro read_source
    cmp x2, x10
    b.ne 1f
    mov w6, w12
    ldr w7, [x11]
    cmp w7, w4
    b.ne 2f
    ldr w6, [x11, #4]
    add x11, x11, #8
    b 2f
1:
    ldr w6, [x2, x4]
2:
.endm
preflight:
    mov x20, x22
precheck:
    bl row
    bl compare
    b.ne finish
    add x20, x20, #16
    cmp x20, x21
    b.ne precheck
    mov w23, #11
    mov x20, x22
publish:
    mov x24, x20
    bl row
    bl compare
    b.ne undo
    // Row 1 is the read-only stock HEVC reference.
    add x9, x22, #16
    cmp x20, x9
    b.eq advance
    add x24, x20, #16
    mov x2, x3
    bl copy
    bl compare
    b.ne undo
advance:
    add x20, x20, #16
    cmp x20, x21
    b.ne publish
    mov x20, x22
verify:
    bl row
    mov x2, x3
    bl compare
    b.ne undo
    add x20, x20, #16
    cmp x20, x21
    b.ne verify
    mov w23, wzr
    b finish
undo:
    cmp x24, x22
    b.eq finish
    sub x24, x24, #16
    mov x20, x24
    add x9, x22, #16
    cmp x20, x9
    b.eq undo
    bl row
    bl compare
    b.eq undo
    // A dropped word can leave a mix of old and new words. Stop on
    // any third value instead of overwriting an unrelated change.
    add x11, x10, #8
    mov x4, xzr
owned:
    ldr w5, [x0, x4]
    read_source
    cmp w5, w6
    b.eq next_word
    ldr w6, [x3, x4]
    cmp w5, w6
    b.ne finish
next_word:
    add x4, x4, #4
    cmp x4, x1
    b.ne owned
    bl copy
    bl compare
    b.eq undo
finish:
    cbz x19, done
    mov x0, x19
    ldr x9, =0x11ca5ef00
    blr x9
done:
    ldr w0, =0x53396d00
    add w0, w0, w23
    ldp x23, x24, [sp, #48]
    ldp x21, x22, [sp, #32]
    ldp x19, x20, [sp, #16]
    ldp x29, x30, [sp], #64
    ret

row:
    ldp w0, w1, [x20]
    ldp w2, w3, [x20, #8]
    movk x0, #1, lsl #32
    add x2, x19, x2
    add x3, x19, x3
    ret
compare:
    add x11, x10, #8
    mov x4, xzr
again:
    ldr w5, [x0, x4]
    read_source
    cmp w5, w6
    b.ne compared
    add x4, x4, #4
    cmp x4, x1
    b.ne again
compared:
    ret
copy:
    cmp w1, #8
    b.ne words
    ldr x5, [x2]
    str x5, [x0]
    b clean
words:
    add x11, x10, #8
    mov x4, xzr
word:
    read_source
    str w6, [x0, x4]
    add x4, x4, #4
    cmp x4, x1
    b.ne word
clean:
    and x4, x0, #-32
    add x5, x0, x1
    mov x6, x4
flush:
    dc cvac, x4
    add x4, x4, #32
    cmp x4, x5
    b.lo flush
    dsb sy
invalidate:
    ic ivau, x6
    add x6, x6, #32
    cmp x6, x5
    b.lo invalidate
    dsb sy
    isb
    ret
.ltorg
filename:
    .asciz "A:\\S9OG.DAT"
.balign 8
records:
{table}
