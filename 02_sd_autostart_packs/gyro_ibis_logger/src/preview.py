"""DC-S9 0210. Display geometry for the two MOV 6K qualities in MODE=6K65."""

from s9auto_gyro import assemble, mov64

# Branch table inside the logger extension. Keep the adjoining instruction
# in every checked 64-bit word so the existing transaction can roll back.
BASE = 0x11E675A00
SITES = (
    (0x11CB97B00, 0x9403A54B9403B88C, 0),
    (0x11CB97C44, 0x9403B83BF9000BFE, 0),
    (0x11CA83B24, 0x14076FFBA8C453F3, 1),
    (0x11CA7F568, 0x291652759407816A, 2),
    (0x11CA883E4, 0x94075DCBF95E3BE0, 2),
    (0x11CA89428, 0xD2860612940759BA, 2),
    (0x11CA9730C, 0x94072201F96153E0, 2),
    (0x11E7962A8, 0x7940EFFC97FFB572, 3),
)


def words():
    for site, stock, entry in SITES:
        shift = (site & 4) * 8
        delta = BASE + entry * 4 - site
        if delta % 4 or not -(1 << 27) <= delta < 1 << 27:
            raise ValueError("preview branch out of range")
        opcode = 0x14000000 if entry == 1 else 0x94000000
        branch = opcode | ((delta // 4) & 0x3FFFFFF)
        yield site & ~7, stock, (stock & ~(0xFFFFFFFF << shift)) | (branch << shift)


def code(state, mode, result):
    return assemble(
        f"""
    b ratio
    b plain
    b scaled
    b guide
active:
    {mov64("x9", state)}
    ldr w12, [x9]
    cmp w12, #{mode}
    b.ne inactive
    {mov64("x9", result)}
    ldr w12, [x9]
    cmp w12, #1
    b.ne inactive
    {mov64("x9", 0x11652999A)}
    ldrb w12, [x9]
    cbnz w12, inactive
    {mov64("x9", 0x116527E42)}
    ldrb w12, [x9]
    cmp w12, #6
    b.ne inactive
    {mov64("x9", 0x116528928)}
    ldrh w9, [x9]
    sub w9, w9, #0x13a
    cmp w9, #1
    cset w9, ls
    ret
inactive:
    mov w9, #0
    ret
ratio:
    stp x19,x30,[sp,#-16]!
    mov x19,x0
    bl 0x11cc85d30
    ldp w9,w10,[x19]
    cmp w9,#3
    ccmp w10,#2,#0,eq
    b.ne finish
    bl active
    cbz w9,finish
    mov w9,#6
    mov w10,#5
    stp w9,w10,[x19]
finish:
    ldp x19,x30,[sp],#16
    ret
plain:
    mov w9,#3
    movk x9,#2,lsl #32
    cmp x1,x9
    b.ne native
    mov w10,#1
    mov w11,#1
    b monitor
scaled:
    ldp w9,w10,[x2,#0xa4]
    cmp w9,#3
    ccmp w10,#2,#0,eq
    b.ne native
    lsr x9,x1,#32
    cmp x9,#200
    b.ne native
    mov w9,#3
    udiv w10,w1,w9
    msub w11,w10,w9,w1
    cbnz w11,native
    sub w9,w10,#1
    cmp w9,#254
    b.hi native
    mov w11,#100
monitor:
    {mov64("x9", 0x116A9EF80)}
    cmp x0,x9
    b.ne native
    stp x9,x30,[sp,#-16]!
    bl active
    cbz w9,done
    add w10,w10,w10,lsl #1
    lsl w10,w10,#1
    add w11,w11,w11,lsl #2
    orr x1,x10,x11,lsl #32
done:
    ldp x9,x30,[sp],#16
native:
    b 0x11cc5fb10
guide:
    cmp w0,#0x200
    b.ne stock
    cbz w26,stock
    cmp w23,#0xfe
    b.eq stock
    stp x9,x30,[sp,#-16]!
    bl active
    cmp w9,#0
    ldp x9,x30,[sp],#16
    b.eq stock
    mov w9,#6
    strh w9,[x1]
    mov w9,#5
    strh w9,[x2]
    ret
stock:
    b 0x11e783870
""",
        BASE,
    )
