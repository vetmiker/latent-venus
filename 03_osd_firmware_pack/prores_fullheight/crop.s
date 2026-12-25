.text
crop:
    stp x9,x10,[sp,#-32]!
    mrs x10,nzcv
    stp x10,x30,[sp,#16]
    ldr x9,=0x11e3d7a38
    cmp x2,x9
    b.ne done
    ldr x9,[x2]
    ldr x10,=0x00000f8000001740
    cmp x9,x10
    b.ne done
    bl crop+{selector}
    cmp w9,#2
    b.ne check43
    mov w0,#4768
    b done
check43:
    cmp w9,#3
    b.ne done
    mov w0,#5280
done:
    ldp x10,x30,[sp,#16]
    msr nzcv,x10
    ldp x9,x10,[sp],#32
    str w0,[x20]
    b crop+{resume}
.ltorg
