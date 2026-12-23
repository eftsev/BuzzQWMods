"""Music Quiz prop clip (EA04, 4-joint PIEPARENT rig + joint mask) -> Quiz World prop clip (EA03, 1 joint)."""
import struct

U16 = lambda b, o: struct.unpack('>H', b[o:o + 2])[0]
U32 = lambda b, o: struct.unpack('>I', b[o:o + 4])[0]


def umq_prop_to_qw(c):
    assert c[:4] == b'EA04', c[:4]
    nj, ms, mo = U16(c, 0xE), U32(c, 0x28), U32(c, 0x30)
    mask = c[mo:mo + ms]
    act = [i for i in range(nj) if mask[i]]
    assert len(act) == 1, mask.hex()
    j = act[0]
    data_start = min(0x34 + i * 4 + U32(c, 0x34 + 4 * i) for i in range(6))   # first table the header points at
    out = bytearray(c[:mo] + c[mo + ms:])
    out[0:4] = b'EA03'
    out[0xE:0x10] = struct.pack('>H', 1)
    out[0x28:0x2C] = bytes(4)
    out[0x30:0x34] = bytes(4)
    for k in range(0x60, data_start, 2):                     # channel joint-index lists, padded with numJoints
        v = U16(out, k)
        if v == j:
            out[k:k + 2] = struct.pack('>H', 0)
        elif v == nj:
            out[k:k + 2] = struct.pack('>H', 1)
        else:
            assert v == 0, (hex(k), v)
    dma = 0x34 + U32(c, 0x34)
    for i in range(U16(c, 0x12)):                            # frame-set DMA list: (size, offset from clip start)
        f = dma + 8 * i + 4
        v = U32(out, f)
        if v >= mo:
            out[f:f + 4] = struct.pack('>I', v - ms)
    return bytes(out)
