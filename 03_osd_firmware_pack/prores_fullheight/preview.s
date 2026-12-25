// DC-S9 0210. Called in place of the UI loop's settings flush.
// Match only the cached, unpatched donor size and aspect. Once corrected,
// normal passes take the original path without calling the time estimator.
.text
refresh:
    ldr x10, =0x116524462
    ldrb w9, [x10, #2]
    cmp w9, #11
    ccmp w9, #8, #4, ne
    b.ne flush
    stp x19, x30, [sp, #-16]!
    mov x19, x10
    // Existing OG selector validates format, override, QID and descriptor.
    bl refresh+{selector}
    cbz w9, done
    // UHD uses a 4:3 donor. All other donors have the 16:9 cache pair.
    cmp w9, #5
    mov w10, #8
    mov w11, #11
    csel w10, w10, w11, eq
    ldrb w11, [x19, #2]
    cmp w11, w10
    b.ne done
    cmp w9, #5
    mov w10, #0x100
    mov w11, #0x300
    csel w10, w10, w11, eq
    ldrh w11, [x19, #4]
    cmp w11, w10
    b.ne done
    ldr x10, =0x121606810
    ldr x10, [x10]
    cbnz x10, done
    ldr x10, =0x12169305c
    ldr w10, [x10]
    cbnz w10, done
    ldr x10, =0x12161e290
    ldr x10, [x10]
    tst x10, #7
    b.ne done
    ldr x11, =0x110000000
    cmp x10, x11
    b.lo done
    ldr x11, =0x11fffffd8
    cmp x10, x11
    b.hi done
    ldp x11, x12, [x10, #24]
    add x10, x10, #16
    cmp x11, x10
    b.ne done
    cmp x12, x10
    b.ne done
    bl refresh+{special}
    cbnz w0, done
    // Same derived fields as 0x11c952a3c. No writes to saved settings.
    mov w0, wzr
    bl refresh+{quality}
    bl refresh+{aspect}
    cmp w0, #0x200
    b.ne done
    strh w0, [x19, #4]
    mov w0, wzr
    bl refresh+{quality}
    bl refresh+{size}
    strb w0, [x19, #2]
    mov w0, wzr
    bl refresh+{quality}
    bl refresh+{fps}
    strb w0, [x19]
    mov w0, wzr
    bl refresh+{quality}
    bl refresh+{profile}
    strb w0, [x19, #6]
    mov w0, wzr
    bl refresh+{quality}
    bl refresh+{last}
    strb w0, [x19, #7]
    bl refresh+{remaining}
    bl refresh+{dirty}
done:
    ldp x19, x30, [sp], #16
flush:
    b refresh+{original}
.ltorg
