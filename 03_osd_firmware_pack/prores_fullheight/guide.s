// Only the desqueeze-aware UI rectangle, excluding the 960x720 alternate path.
.text
guide:
    cmp w0,#0x200
    b.ne native
    cbz w26,native
    cmp w23,#0xfe
    b.eq native
    stp x9,x30,[sp,#-16]!
    bl guide+{selector}
    b choose
native:
    b guide+{original}
.text
choose:
    cmp w9,#2
    b.eq six
    cmp w9,#3
    mov w9,#0x100
    csel w0,w9,w0,eq
    ldp x9,x30,[sp],#16
    b guide+{original}
.text
six:
    mov w9,#6
    strh w9,[x1]
    mov w9,#5
    strh w9,[x2]
    ldp x9,x30,[sp],#16
    ret
