import struct
def c565(c):
    return ((c >> 11 & 31) * 255 // 31, (c >> 5 & 63) * 255 // 63, (c & 31) * 255 // 31)
def decode(data, w, h):
    """DXT1 -> list of rows of (r,g,b)."""
    img = [[(0, 0, 0)] * w for _ in range(h)]
    bw = w // 4
    for i in range(bw * (h // 4)):
        c0, c1, bits = struct.unpack('<HHI', data[8 * i:8 * i + 8])
        a, b = c565(c0), c565(c1)
        if c0 > c1:
            pal = [a, b, tuple((2 * x + y) // 3 for x, y in zip(a, b)), tuple((x + 2 * y) // 3 for x, y in zip(a, b))]
        else:
            pal = [a, b, tuple((x + y) // 2 for x, y in zip(a, b)), (0, 0, 0)]
        bx, by = i % bw * 4, i // bw * 4
        for p in range(16):
            img[by + p // 4][bx + p % 4] = pal[bits >> (2 * p) & 3]
    return img


def decode5(data, w, h):
    """DXT5 -> rows of (r,g,b,a)."""
    img = [[(0, 0, 0, 0)] * w for _ in range(h)]
    bw = w // 4
    for i in range(bw * (h // 4)):
        blk = data[16 * i:16 * i + 16]
        a0, a1 = blk[0], blk[1]
        ab = int.from_bytes(blk[2:8], 'little')
        al = [a0, a1] + ([((6 - k) * a0 + (k + 1) * a1) // 7 for k in range(6)] if a0 > a1 else
                         [((4 - k) * a0 + (k + 1) * a1) // 5 for k in range(4)] + [0, 255])
        c0, c1, bits = struct.unpack('<HHI', blk[8:16])
        a, b = c565(c0), c565(c1)
        pal = [a, b, tuple((2 * x + y) // 3 for x, y in zip(a, b)), tuple((x + 2 * y) // 3 for x, y in zip(a, b))]
        bx, by = i % bw * 4, i // bw * 4
        for p in range(16):
            img[by + p // 4][bx + p % 4] = pal[bits >> (2 * p) & 3] + (al[ab >> (3 * p) & 7],)
    return img
