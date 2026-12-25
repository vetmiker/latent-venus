// Arrive from the two custom ISP paths with height in w0 and profile in w9.
.text
width:
    str w0,[x1,#4]
    cmp w9,#2
    mov w0,#1296
    mov w10,#1440
    csel w0,w0,w10,eq
    msr nzcv,x12
    ldr x30,[sp,#32]
    ldp x11,x12,[sp,#16]
    ldp x9,x10,[sp],#48
    b width+{resume}

.org 0x40
ratio:
    stp x19,x30,[sp,#-16]!
    mov x19,x0
    bl width+{native}
    ldp w9,w10,[x19]
    cmp w9,#3
    ccmp w10,#2,#0,eq
    b.ne done
    bl width+{selector}
    cmp w9,#2
    b.ne aspect43
    mov w9,#6
    mov w10,#5
    b store
aspect43:
    cmp w9,#3
    b.ne done
    mov w9,#4
    mov w10,#3
store:
    stp w9,w10,[x19]
done:
    ldp x19,x30,[sp],#16
    ret
