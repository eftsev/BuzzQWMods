"""Textured preview of a BUILT Quiz World costume (what the installer would write), for checking colours against
the costume's menu portrait before installing.

It shows each piece's colour texture (QW slot 0x224, hair 0x354) with simple lighting. QW shader effects (sheen,
reflections, glow) are not simulated; the glow piece is drawn in its glow colour. Pie and soot layers are hidden
(the game only shows them after a hit).

usage (module): sheet(files, prefix, portrait_png, out_png, title)
"""
import struct

import numpy as np
from PIL import Image, ImageDraw

import emo_convert as E
import graft
import edgeidx
import skins_build as SB
import tvmat
import params as P
from tvcommon import U32, U16

h = lambda s: (~__import__('zlib').crc32(s.upper().encode())) & 0xFFFFFFFF


def _tex_image(g):
    import io
    fmt, w, hh = g[0x18], *struct.unpack('>HH', g[0x20:0x24])
    base = fmt & ~0x60
    four = {0x86: b'DXT1', 0x87: b'DXT3', 0x88: b'DXT5'}.get(base)
    data = g[0x80:]
    if four:
        bs = 8 if four == b'DXT1' else 16
        size = max(1, (w + 3) // 4) * max(1, (hh + 3) // 4) * bs
        pf = struct.pack('<II4s5I', 32, 4, four, 0, 0, 0, 0, 0)
        hdr = b'DDS ' + struct.pack('<7I44x', 124, 0x1007 | 0x80000, hh, w, size, 0, 1) + pf + \
            struct.pack('<5I', 0x1000, 0, 0, 0, 0)
        return np.asarray(Image.open(io.BytesIO(hdr + data[:size])).convert('RGB'), float) / 255
    if base == 0x85:
        return np.asarray(Image.frombuffer('RGBA', (w, hh), data[:w * hh * 4], 'raw', 'ARGB', 0, 1)
                          .convert('RGB'), float) / 255
    return None


def _segments(m):
    L, sb, recs, *_ = graft._seg_info(m)
    out = []
    for i, r in enumerate(recs):
        nv = U16(r, 8)
        P0 = np.frombuffer(m[sb + U32(r, 0x18):sb + U32(r, 0x18) + nv * 12], '>f4').reshape(nv, 3).astype(float)
        uv = None
        d = sb + U32(r, 0x6C) if U32(r, 0x6C) else 0
        if d and U32(r, 0x1C):
            na, stride = m[d], m[d + 1]
            for k in range(na):
                off, fmt, cnt, attr = m[d + 8 + 8 * k:d + 12 + 8 * k]
                if attr == 5 and fmt == 3 and cnt == 2:
                    s1 = sb + U32(r, 0x1C)
                    raw = np.frombuffer(m[s1:s1 + nv * stride], np.uint8).reshape(nv, stride)
                    uv = raw[:, off:off + 4].copy().view('>f2').astype(float)
        a = sb + U32(r, 0x10)
        tris = edgeidx.decode(m[a:a + U16(r, 0x14) + U16(r, 0x16)], U16(r, 10))
        mi = U32(m, L['segmat'] + 4 * i)                      # index into the model's material list
        out.append((U32(m, L['mats'] + 8 * mi + 4), P0, uv, np.asarray(tris).reshape(-1, 3)))
    return out


def _materials(ema, ete):
    tex = dict(SB.ete_rows(ete))
    out = {}
    for _, b in tvmat.qw_mats(SB.unsegs(ema)[0] if ema[:4] == b'segs' else ema):
        mid = U32(b, 4)
        img = None
        for off in (0x224, 0x354):
            if off + 4 <= len(b) and U32(b, off) in tex:
                img = _tex_image(tex[U32(b, off)])
                if img is not None:
                    break
        glow = None
        try:
            qp = P.qw_params(bytes(b))
        except struct.error:
            qp = {}
        if 0x87be53f9 in qp:                        # glow material: draw its glow colour
            glow = np.clip(np.array(qp[0x87be53f9][1][:3], float), 0, 1)
        out[mid] = (img, glow)
    return out


def render(files, prefix, yaw=0, W=520, half=None):
    emo = next(b for n, b in files.items() if n.lower().endswith('.emo'))
    ema = next(b for n, b in files.items() if n.lower().endswith('.ema'))
    ete = next(b for n, b in files.items() if n.lower().endswith('.ete'))
    mats = _materials(ema, ete)
    hidden = {h(prefix + 'PIESPLAT_FACE'), h(prefix + 'PIESPLAT_CHEST'), h(prefix + 'BOMBSOOT')}
    segs = [s for s in _segments(emo) if s[0] not in hidden]
    allP = np.concatenate([s[1] for s in segs])
    lo, hi = allP.min(0), allP.max(0)
    c = (lo + hi) / 2
    half = half or (hi[2] - lo[2]) * 0.55
    a = np.radians(yaw)
    R = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])
    img = np.full((W, W, 3), 0.55)
    zb = np.full((W, W), -1e9)
    S = W / (2 * half)
    light = np.array([0.35, -1.0, 0.6])
    light /= np.linalg.norm(light)
    for mid, P0, uv, T in segs:
        tex, glow = mats.get(mid, (None, None))
        Q = (P0 - c) @ R.T
        X, Y, Z = W / 2 + Q[:, 0] * S, W / 2 - Q[:, 2] * S, -Q[:, 1]          # camera in front (-y looks at +y)
        for t in T:
            x, y, z = X[t], Y[t], Z[t]
            fn = np.cross(Q[t[1]] - Q[t[0]], Q[t[2]] - Q[t[0]])
            nn = np.linalg.norm(fn)
            if nn < 1e-12:
                continue
            fn /= nn
            sh = 0.35 + 0.65 * abs(fn @ light)
            x0, x1 = int(max(np.floor(x.min()), 0)), int(min(np.ceil(x.max()), W - 1))
            y0, y1 = int(max(np.floor(y.min()), 0)), int(min(np.ceil(y.max()), W - 1))
            if x0 > x1 or y0 > y1:
                continue
            gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + .5, np.arange(y0, y1 + 1) + .5)
            d = (y[1] - y[2]) * (x[0] - x[2]) + (x[2] - x[1]) * (y[0] - y[2])
            if abs(d) < 1e-12:
                continue
            l0 = ((y[1] - y[2]) * (gx - x[2]) + (x[2] - x[1]) * (gy - y[2])) / d
            l1 = ((y[2] - y[0]) * (gx - x[2]) + (x[0] - x[2]) * (gy - y[2])) / d
            l2 = 1 - l0 - l1
            inside = (l0 >= 0) & (l1 >= 0) & (l2 >= 0)
            zz = l0 * z[0] + l1 * z[1] + l2 * z[2]
            sub = zb[y0:y1 + 1, x0:x1 + 1]
            m = inside & (zz > sub)
            if not m.any():
                continue
            sub[m] = zz[m]
            if glow is not None:
                col = np.broadcast_to(glow, (m.sum(), 3))
            elif tex is not None and uv is not None:
                u = l0 * uv[t[0], 0] + l1 * uv[t[1], 0] + l2 * uv[t[2], 0]
                v = l0 * uv[t[0], 1] + l1 * uv[t[1], 1] + l2 * uv[t[2], 1]
                th, tw = tex.shape[:2]
                px = (np.mod(u[m], 1) * tw).astype(int).clip(0, tw - 1)
                py = (np.mod(v[m], 1) * th).astype(int).clip(0, th - 1)
                col = tex[py, px] * sh
            else:
                col = np.broadcast_to(np.array([1, 0, 1]) * sh, (m.sum(), 3))
            img[y0:y1 + 1, x0:x1 + 1][m] = col
    return Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8))


def sheet(files, prefix, portrait, out, title):
    views = [render(files, prefix, yaw) for yaw in (180, 215, 0)]      # QW models face -y: yaw 180 = front
    W = views[0].width
    S = Image.new('RGB', (W * 4, W + 24), 'white')
    dr = ImageDraw.Draw(S)
    dr.text((4, 4), title + '   |  portrait  |  front  |  3/4  |  back   (colour textures only: no shine/glow effects)',
            fill='black')
    if portrait is not None:
        S.paste(portrait.convert('RGB').resize((W, W)), (0, 24))
    for i, v in enumerate(views):
        S.paste(v, (W * (i + 1), 24))
    S.save(out)
