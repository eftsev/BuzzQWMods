"""Ballerina costume portraits: use the Music Quiz pictures for costumes 2 (pink) and 3 (black).\n(recolour() = older tint approach, unused.)"""
import colorsys, io, struct, sys, zipfile
import numpy as np
from PIL import Image
from segs import unsegs
import skins_build as SB

A, B = 0xdf6d5dd0, 0x98cd2700          # BZ9_GUI_COSTUME_SEL_BALLERINA_A / _B
CS = 'Global/GRAPHICS/BZ3_GUI/ContSel.ete'
PINK_HUE = 318 / 360.0
Y0 = 140                                # dress starts below this pixel row
X0, X1 = 92, 172                        # dress columns (arms/armpits stay untouched)                  # target hue of the in-game pink dress


def rows(raw):
    return SB.ete_rows(raw)


def c565(v):
    return ((v >> 11) & 31) * 255 / 31, ((v >> 5) & 63) * 255 / 63, (v & 31) * 255 / 31


def to565(r, g, b):
    return (int(round(r * 31 / 255)) << 11) | (int(round(g * 63 / 255)) << 5) | int(round(b * 31 / 255))


def is_dress(r, g, b):
    h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
    return (h > 0.93 or h < 0.03) and s > 0.5 and v > 0.12


def tint(r, g, b):
    h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
    r2, g2, b2 = colorsys.hsv_to_rgb(PINK_HUE, s * 0.75, min(1.0, v * 1.15))
    return r2 * 255, g2 * 255, b2 * 255


def recolour(data):
    """DXT1 blocks: recolour endpoints that are dress-red, keep the index bits (fix order flips)."""
    d = bytearray(data)
    for o in range(0, len(d), 8):
        bx, by = (o // 8) % 64 * 4, (o // 8) // 64 * 4   # 256 px wide = 64 blocks per row
        if by < Y0 or not X0 <= bx < X1:              # only the bodice/tutu area
            continue
        c0, c1 = struct.unpack_from('<HH', d, o)
        e0, e1 = c565(c0), c565(c1)
        if not (is_dress(*e0) or is_dress(*e1)):
            continue
        n0 = to565(*tint(*e0)) if is_dress(*e0) else c0
        n1 = to565(*tint(*e1)) if is_dress(*e1) else c1
        idx = struct.unpack_from('<I', d, o + 4)[0]
        four = c0 > c1
        if four and n0 <= n1:
            if n0 == n1:
                n0 = min(0xFFFF, n0 + 1) if n0 < 0xFFFF else n0
                if n0 <= n1:
                    n1 -= 1
            else:   # swap endpoints, remap indices 0<->1, 2<->3
                n0, n1 = n1, n0
                idx ^= 0x55555555
        elif not four and n0 > n1:
            n0, n1 = n1, n0
            m = 0
            for k in range(16):
                t = (idx >> 2 * k) & 3
                m |= ({0: 1, 1: 0}.get(t, t)) << 2 * k
            idx = m
        struct.pack_into('<HHI', d, o, n0, n1, idx)
    return bytes(d)


UMQ_PINK, UMQ_BLACK = 0xada5ea0c, 0xea0590dc   # Music Quiz ContSel.ete costume pictures (same models)


def build(raw):
    """Slot A (2nd costume, pink dress) and slot B (3rd, black dress) get the Music Quiz pictures."""
    from an_common import UMQ
    rs = dict(rows(raw))
    order = [h for h, _ in rows(raw)]
    u = dict(rows(zipfile.ZipFile(UMQ).read(CS)))
    for slot, src in ((A, UMQ_PINK), (B, UMQ_BLACK)):
        g, mine = u[src], rs[slot]
        assert g[24] == mine[24] and g[32:36] == mine[32:36], hex(src)     # same DXT1 256x256
        n = len(mine) - 0x80                                                # QW: top mip only
        rs[slot] = mine[:0x80] + g[0x80:0x80 + n]
    return rs, order


def png(g):
    w, h = struct.unpack('>HH', g[32:36])
    size = w * h // 2
    pf = struct.pack('<II4s5I', 32, 4, b'DXT1', 0, 0, 0, 0, 0)
    hdr = b'DDS ' + struct.pack('<7I44x', 124, 0x1007 | 0x80000, h, w, size, 0, 1) + pf + struct.pack('<5I', 0x1000, 0, 0, 0, 0)
    return Image.open(io.BytesIO(hdr + g[0x80:0x80 + size])).convert('RGB')


def install():
    import os, zipedit, moodfix as M
    pak = M.GAME + 'GLOBAL.PAK'
    bk = M.ROOT + '/Backups/before-ballerina-portraits-2026-12-11/'
    os.makedirs(bk, exist_ok=True)
    raw = zipfile.ZipFile(pak).read(CS)
    if not os.path.exists(bk + 'ContSel.ete'):
        open(bk + 'ContSel.ete', 'wb').write(raw)
    orig = open(bk + 'ContSel.ete', 'rb').read()
    rs, order = build(orig)
    keep = SB.ete_rows
    SB.ete_rows = lambda r: [(h, rs[h]) for h in order]
    try:
        new, hs = SB.ete(b'')
    finally:
        SB.ete_rows = keep
    chk = dict(rows(new))
    assert hs == order and all(chk[h] == rs[h] for h in order)
    zipedit.put(pak, [(CS, new)])
    assert zipfile.ZipFile(pak).read(CS) == new
    print('ContSel.ete installed; backup', bk)


def restore():
    import zipedit, moodfix as M
    zipedit.put(M.GAME + 'GLOBAL.PAK', [(CS, open(M.ROOT + '/Backups/before-ballerina-portraits-2026-12-11/ContSel.ete', 'rb').read())])
    print('restored')


if __name__ == '__main__':
    {'install': install, 'restore': restore}[sys.argv[1]]()
