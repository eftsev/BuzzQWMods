"""Soot mask in Gran's style for imported characters: R = first explosion (core), G = second (wider), B = 1.
Soft, streaky gradients (values fade, so the soot grows gradually); proper box-filtered mips; DXT1 encoded.
The geometry already limits the soot shell to torso + head, so the mask is location independent."""
import math, struct
import graft as G

HASH = G.h('BUZZ_SOOT_MASK_SOFT')


def _field(w, h):
    """Streaky fractal noise in [0, 1]: stretched along y (soot streaks run up/down) plus fine grain."""
    out = []
    for y in range(h):
        row = []
        for x in range(w):
            v = 0.0
            amp, tot = 1.0, 0.0
            for o, cell in enumerate((48.0, 22.0, 10.0, 4.5)):
                v += amp * G._noise((x / 0.45, y * 1.0, 31.0 * o), cell=cell)
                tot += amp
                amp *= 0.55
            row.append(0.5 + 0.5 * v / tot)
        out.append(row)
    lo = min(min(r) for r in out); hi = max(max(r) for r in out)
    return [[(v - lo) / (hi - lo) for v in r] for r in out]


def _ramp(v, a, b):
    t = (v - a) / (b - a)
    return 0.0 if t <= 0 else 1.0 if t >= 1 else t * t * (3 - 2 * t)


def image(w=256, h=256):
    f = _field(w, h)
    return [[(int(255 * _ramp(v, 0.50, 0.85)), int(255 * _ramp(v, 0.28, 0.70)), 255) for v in r] for r in f]


def _down(img):
    h, w = len(img) // 2, len(img[0]) // 2
    return [[tuple(sum(img[2 * y + dy][2 * x + dx][k] for dy in (0, 1) for dx in (0, 1)) // 4 for k in range(3))
             for x in range(w)] for y in range(h)]


def _565(c):
    return (c[0] * 31 + 127) // 255 << 11 | (c[1] * 63 + 127) // 255 << 5 | (c[2] * 31 + 127) // 255


def _un(c):
    return ((c >> 11 & 31) * 255 // 31, (c >> 5 & 63) * 255 // 63, (c & 31) * 255 // 31)


def _block(px):
    """px: 16 RGB tuples -> 8 bytes DXT1 (endpoints = darkest/brightest by R+G, 4-colour mode)."""
    key = lambda p: p[0] * 2 + p[1]
    a, b = max(px, key=key), min(px, key=key)
    c0, c1 = _565(a), _565(b)
    if c0 == c1:
        return struct.pack('<HHI', c0, c1, 0)
    if c0 < c1:
        c0, c1 = c1, c0
    e0, e1 = _un(c0), _un(c1)
    pal = [e0, e1, tuple((2 * x + y) // 3 for x, y in zip(e0, e1)), tuple((x + 2 * y) // 3 for x, y in zip(e0, e1))]
    bits = 0
    for i, p in enumerate(px):
        k = min(range(4), key=lambda j: sum((p[t] - pal[j][t]) ** 2 for t in range(3)))
        bits |= k << (2 * i)
    return struct.pack('<HHI', c0, c1, bits)


def _encode(img):
    h, w = len(img), len(img[0])
    out = bytearray()
    for by in range(0, max(h, 4), 4):
        for bx in range(0, max(w, 4), 4):
            px = [img[min(by + i // 4, h - 1)][min(bx + i % 4, w - 1)] for i in range(16)]
            out += _block(px)
    return bytes(out)


def build(gran_gtf):
    g = bytearray(gran_gtf)
    w, h = struct.unpack('>HH', g[32:36])
    mips = g[25]
    img = image(w, h)
    data = bytearray()
    for _ in range(mips):
        data += _encode(img)
        if len(img) > 1:
            img = _down(img)
    assert len(data) <= len(g) - 0x80, (len(data), len(g))
    g[0x80:0x80 + len(data)] = data
    return bytes(g)
