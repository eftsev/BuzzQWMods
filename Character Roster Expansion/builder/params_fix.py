"""Material parameter records still in Music Quiz form (0, xxxx5478) -> Quiz World form (0x0f000000, xxxx9400).
Every QW character material (1789 records) uses the QW form; imported ones had none."""
import struct, zipfile
U32 = lambda d, o: struct.unpack('>I', d[o:o + 4])[0]

def fix(d):
    b = bytearray(d); n = 0
    for o in range(0, len(b) - 16, 16):
        if U32(b, o) == 0 and U32(b, o + 8) == 0 and U32(b, o + 12) & 0xFFFF == 0x5478:
            b[o + 8:o + 12] = bytes.fromhex('0f000000'); b[o + 14:o + 16] = bytes.fromhex('9400'); n += 1
    return bytes(b), n

def entries(z):
    out = []
    for nm in z.namelist():
        if nm.endswith('.ema') and 'CONTESTANTS' in nm:
            b, k = fix(z.read(nm))
            if k: out.append((nm, b))
    return out
