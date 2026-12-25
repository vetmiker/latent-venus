// x0 display, x1 packed aspect, x2 rectangle. Tail-call the stock calculator.
.text
plain:
    mov w9,#3
    movk x9,#2,lsl #32
    cmp x1,x9
    b.ne fallback
    mov w10,#1
    mov w11,#1
    b monitor
fallback:
    b plain+{native_plain}
.text
scaled:
    // All four callers supply layer+0xc. Verify its unscaled +0xb0 pair.
    ldp w9,w10,[x2,#0xa4]
    cmp w9,#3
    ccmp w10,#2,#0,eq
    b.ne scaled_fallback
    lsr x9,x1,#32
    cmp x9,#200
    b.ne scaled_fallback
    mov w9,#3
    udiv w10,w1,w9
    msub w11,w10,w9,w1
    cbnz w11,scaled_fallback
    sub w9,w10,#1
    cmp w9,#254
    b.hi scaled_fallback
    mov w11,#100
    b monitor
scaled_fallback:
    b plain+{native_scaled}
.text
monitor:
    ldr x9,=0x116a9ef80
    cmp x0,x9
    b.ne native
    stp x9,x30,[sp,#-16]!
    bl plain+{selector}
    cmp w9,#2
    b.eq six
    cmp w9,#3
    b.ne done
    lsl w10,w10,#2
    add w11,w11,w11,lsl #1
    b pack
six:
    add w10,w10,w10,lsl #1
    lsl w10,w10,#1
    add w11,w11,w11,lsl #2
pack:
    orr x1,x10,x11,lsl #32
done:
    ldp x9,x30,[sp],#16
native:
    b plain+{native_common}
.ltorg
