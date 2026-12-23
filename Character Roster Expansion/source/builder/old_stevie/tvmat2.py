"""Quiz TV materials/textures -> Quiz World .ema/.ete, by cloning QW 80sGirl1 material templates.

Every TV fragment shader maps to a QW material family; the TV textures go into the template's slots
(QW slot layout: colour 0x224, specular 0x244, normal 0x264; hair 0x354/0x374/0x394). Missing slots get
small generated textures (flat normal, black specular). Normal maps are the same encoding in both games.
"""
import struct
import zlib

import skins_build as SB
import tvmat
from tvcommon import U32, U16

h = lambda s: (~zlib.crc32(s.upper().encode())) & 0xFFFFFFFF
A16 = lambda x: (x + 15) & ~15

TEMPLATE = {   # family -> QW 80sGirl1 material id, texture slot offsets in role order
    'cloth': (0xeac82845, (0x224, 0x264, 0x244)),     # roles: colour, normal, specular
    'cloth2': (0x5e366274, (0x224, 0x264, 0x244)),
    'env': (0xacd8a538, (0x224, 0x264, 0x244)),
    'face': (0x15e303cd, (0x224, 0x264, 0x244)),
    'nodiff': (0x688fcae3, (0x244, 0x224)),           # roles: normal, specular
    'hair': (0xadbd0367, (0x354, 0x374, 0x394)),      # roles: colour, normal, gloss
    'lash': (0x3b5eb3e0, (0x224,)),
    'afro': (0xadbd0367, (0x354, 0x374, 0x394)),      # = hair template; low gloss (no per-card streaks)
    'solidhair': (0xadbd0367, (0x354, 0x374, 0x394)),  # hair template like the cards (same shading); opaque texture
    'mouth': (0xe9ff8b0a, ()),
    'eye': (0x8464a932, ()),
    'soot': (0xb96f7460, (0x134,)),
    'pie_face': (0x0d913526, (0x264,)),               # normal
    'pie_chest': (0x13fb88ba, (0x264,)),
}
# TV fragment shader -> (family, TV texture index per role; None = generate)
FAMILY = {
    0x24755f04: ('cloth', (0, 1, 2)), 0x5bd18e01: ('cloth2', (0, 1, 2)), 0xd0f2d418: ('face', (0, 1, 2)),
    0xb7448b53: ('env', (0, 1, 2)), 0x7e7414ca: ('env', (0, 1, 2)), 0x16226904: ('env', (0, 1, 2)),
    0x94f89a1a: ('env', (0, 1, 2)), 0xda2cde85: ('env', (0, 1, 2)), 0xc88a3435: ('env', (0, 1, 2)),
    0x51330343: ('env', (0, 1, 2)), 0xad6ab436: ('cloth', (0, 2, 1)), 0x8a942de8: ('cloth', (1, 0, None)),
    0x25e12f6a: ('nodiff', (0, 1)),
    0x62881865: ('hair', (0, 2, 1)), 0x339c8438: ('hair', (0, 1, 2)), 0x404f974e: ('solidhair', (0, None, None)),  # hair volume under cards (Stevie's afro): opaque
    0xfc34db54: ('hair', (0, None, 2)),
    0xd7cef882: ('lash', (0,)), 0x8557cccb: ('afro', (0, None, None)),   # 8557cccb = Stevie's afro cards: QW alpha-tested hair, dull
    0x30f17391: ('lash', (0,)), 0x2a3e3234: ('lash', (0,)),
    0x830ec06c: ('mouth', ()), 0xd192a51a: ('eye', ()),
    0xe1d80b17: ('soot', (0,)),
    0x34209356: ('pie', (1,)),
}
CARD_SHADERS = set()                   # (re-encoding the afro card texture only lost detail: original kept)
HAIR_VOLUME_SHADERS = {0x8557cccb, 0x404f974e}   # afro core + cards: normals rebuilt radially
FLAT_NORMAL = h('BUZZ_TV_FLAT_NORMAL')
BLACK_SPEC = h('BUZZ_TV_BLACK_SPEC')


def _gtf_solid(fmt, rgba):
    """4x4 texture, 3 mips (QW's own tiny-texture layout), one solid colour."""
    r, g, b, a = rgba
    c = ((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3)
    col = struct.pack('<HHI', c, c, 0)
    blk = col if fmt == 0x86 else bytes([a, a]) + b'\0' * 6 + col
    data = blk * 3
    hdr = bytearray(0x80)
    struct.pack_into('>IIIIII', hdr, 0, 0x01040100, 0x80, 1, 0, 0x80, len(data))
    hdr[0x18:0x1C] = bytes([fmt, 3, 2, 0])
    struct.pack_into('>IHHH', hdr, 0x1C, 0xAAE4, 4, 4, 1)
    return bytes(hdr) + data + b'\0' * (0x80 - len(data))


GENERATED = {FLAT_NORMAL: _gtf_solid(0x88, (0, 128, 255, 128)), BLACK_SPEC: _gtf_solid(0x86, (0, 0, 0, 255))}
# TV specular maps use another channel packing (shininess channel ~0 -> NaN lighting / screen flicker in QW):
# replace them with a solid texture at the QW template's own mean value.  family -> (spec role index, rgba)
SAFE_SPEC = {'solidhair': (2, (16, 16, 16, 255)), 'afro': (2, (16, 16, 16, 255)), 'cloth': (2, (157, 188, 254, 255)), 'cloth2': (2, (157, 188, 254, 255)), 'env': (2, (167, 167, 0, 255)),
             'face': (2, (107, 138, 255, 192)), 'nodiff': (1, (167, 167, 0, 255)), 'hair': (2, (172, 172, 172, 255))}
for _f, (_k, _c) in SAFE_SPEC.items():
    GENERATED.setdefault(h('BUZZ_TV_SPEC_%d_%d_%d_%d' % _c), _gtf_solid(0x88, _c))


def unz(b):
    return SB.unsegs(b)[0] if b[:4] == b'segs' else b


def tv_materials(tv_ema, tv_tex):
    """-> [(id, vertex shader, fragment shader, [texture hashes in block order])]"""
    out = []
    for _, blk in tvmat.tv_mats(unz(tv_ema)):
        refs = [x for _, x in tvmat.refs(blk, {k: k for k in tv_tex})]
        out.append((U32(blk, 4), U32(blk, 0x14), U32(blk, 0x1C), refs))
    return out


def fix_gtf(g):
    g = bytearray(g)
    if U32(g, 0) in (0x01030000, 0x01040000):
        g[0:4] = struct.pack('>I', 0x01040100)
    assert U32(g, 0) == 0x01040100, hex(U32(g, 0))
    return bytes(g)


def solid_gtf(tv_gtf):
    """Cut-out hair texture -> opaque DXT1: transparent texels filled with the texture's own dark hair colour."""
    import numpy as np
    import sootmask
    import texstat
    a = texstat.rgba(fix_gtf(tv_gtf))
    al = a[..., 3:4] / 255.0
    solid = a[..., 3] > 200
    fill = a[..., :3][solid].mean(0) if solid.any() else a[..., :3].mean((0, 1))
    rgb = np.clip(a[..., :3] * al + fill * (1 - al), 0, 255).astype(int)
    img = [[tuple(int(v) for v in rgb[y, x]) for x in range(rgb.shape[1])] for y in range(rgb.shape[0])]
    g = bytearray(fix_gtf(tv_gtf)[:0x80])
    data = bytearray()
    for _ in range(g[0x19]):
        data += sootmask._encode(img)
        if len(img) > 1 and len(img[0]) > 1:
            img = sootmask._down(img)
    data += b'\0' * ((-len(data)) % 0x80)
    g[0x18] = 0x86
    struct.pack_into('>I', g, 4, len(data))
    struct.pack_into('>I', g, 0x14, len(data))
    return bytes(g) + bytes(data)


def _alpha_block(al):
    a0, a1 = max(al), min(al)
    if a0 == a1:
        return bytes([a0, a1]) + bytes(6)
    lv = [a0, a1] + [((7 - k) * a0 + k * a1) // 7 for k in range(1, 7)]
    bits = 0
    for i, a in enumerate(al):
        bits |= min(range(8), key=lambda j: abs(a - lv[j])) << (3 * i)
    return bytes([a0, a1]) + bits.to_bytes(6, 'little')


def dark_cards_gtf(tv_gtf):
    """Blended hair-card texture -> DXT5 with the faded (low alpha) texels darkened to the hair colour, so card
    edges fade into dark fuzz instead of white lines. Alpha kept."""
    import numpy as np
    import sootmask
    import texstat
    a = texstat.rgba(fix_gtf(tv_gtf))
    al = a[..., 3:4] / 255.0
    solid = a[..., 3] > 200
    fill = a[..., :3][solid].mean(0) if solid.any() else a[..., :3].mean((0, 1))
    rgb = np.clip(fill + (a[..., :3] - fill) * al ** 2, 0, 255).astype(int)
    alpha = a[..., 3].astype(int)
    g = bytearray(fix_gtf(tv_gtf)[:0x80])
    data = bytearray()
    for _ in range(g[0x19]):
        hh, w = alpha.shape
        for by in range(0, max(hh, 4), 4):
            for bx in range(0, max(w, 4), 4):
                ys = [min(by + i // 4, hh - 1) for i in range(16)]
                xs = [min(bx + i % 4, w - 1) for i in range(16)]
                data += _alpha_block([int(alpha[y, x]) for y, x in zip(ys, xs)])
                data += sootmask._block([tuple(int(v) for v in rgb[y, x]) for y, x in zip(ys, xs)])
        if hh > 1 and w > 1:
            rgb = ((rgb[0::2, 0::2] + rgb[1::2, 0::2] + rgb[0::2, 1::2] + rgb[1::2, 1::2]) // 4)
            alpha = ((alpha[0::2, 0::2] + alpha[1::2, 0::2] + alpha[0::2, 1::2] + alpha[1::2, 1::2]) // 4)
    data += b'\0' * ((-len(data)) % 0x80)
    g[0x18] = 0x88
    struct.pack_into('>I', g, 4, len(data))
    struct.pack_into('>I', g, 0x14, len(data))
    return bytes(g) + bytes(data)


def soot_gtf(tv_gtf, qw_soot_gtf):
    """TV soot mask (linear XRGB, 3 explosion stages in R/G/B) -> QW soot mask (DXT1, stage 1 = R, stage 2 = G)."""
    import numpy as np
    import sootmask
    w, hh = struct.unpack('>HH', tv_gtf[32:36])
    a = np.frombuffer(tv_gtf[0x80:0x80 + w * hh * 4], np.uint8).reshape(hh, w, 4)
    r, g2, b3 = a[..., 1].astype(int), a[..., 2].astype(int), a[..., 3].astype(int)
    g = bytearray(qw_soot_gtf)
    W, H = struct.unpack('>HH', g[32:36])
    assert (W, H) == (w, hh), ((W, H), (w, hh))
    img = [[(int(r[y, x]), int(max(g2[y, x], b3[y, x])), 0) for x in range(w)] for y in range(hh)]
    data = bytearray()
    for _ in range(g[25]):
        data += sootmask._encode(img)
        if len(img) > 1:
            img = sootmask._down(img)
    assert len(data) <= len(g) - 0x80
    g[0x80:0x80 + len(data)] = data
    return bytes(g)


def convert(tv_ema, tv_ete, qw_tmpl_ema, pie_ids, qw_tmpl_ete=None, safe_spec=True, keep_pie_texture=True):
    """pie_ids = (face id, chest id) for the QW pie materials.
    Returns (QW .ema bytes, [(hash, gtf)] for the .ete, {tv material id: family})."""
    tex = dict(tvmat.tv_ete_rows(tv_ete))
    qm = {U32(b, 4): b for _, b in tvmat.qw_mats(unz(qw_tmpl_ema))}
    blocks, used, fam_of, solids, cards = [], [], {}, {}, {}
    for mid, vs, fs, refs in tv_materials(tv_ema, tex):
        fam, roles = FAMILY[fs]
        outs = [('pie_face', pie_ids[0]), ('pie_chest', pie_ids[1])] if fam == 'pie' else [(fam, mid)]
        for f, newid in outs:
            tid, slots = TEMPLATE[f]
            b = bytearray(qm[tid])
            b[4:8] = struct.pack('>I', newid)
            for k, off in enumerate(slots):
                r = roles[k] if k < len(roles) else None
                if fs in CARD_SHADERS and k == 0 and refs:
                    t = h('BUZZ_TV_CARDS_%08X' % refs[0])
                    cards[t] = refs[0]
                elif f == 'solidhair' and k == 0 and refs:
                    t = h('BUZZ_TV_SOLID_%08X' % refs[0])
                    solids[t] = refs[0]
                elif f.startswith('pie') and keep_pie_texture:
                    t = U32(b, off)                     # QW template's own cream normal map (transplanted QW pieces)
                elif safe_spec and f in SAFE_SPEC and k == SAFE_SPEC[f][0]:
                    t = h('BUZZ_TV_SPEC_%d_%d_%d_%d' % SAFE_SPEC[f][1])
                elif r is not None and r < len(refs):
                    t = refs[r]
                elif f == 'nodiff' and k == 1 or f not in ('nodiff',) and k == 2:
                    t = BLACK_SPEC
                else:
                    t = FLAT_NORMAL
                assert U32(b, off) != 0, (f, hex(off))
                struct.pack_into('>I', b, off, t)
                used.append(t)
            blocks.append(bytes(b))
        fam_of[mid] = fam
    n = len(blocks)
    out = bytearray(unz(qw_tmpl_ema)[0:0x18])
    struct.pack_into('>H', out, 4, n)
    out += b'\0' * (4 * n)
    out += b'\0' * (A16(len(out)) - len(out))
    for i, b in enumerate(blocks):
        struct.pack_into('>I', out, 0x18 + 4 * i, len(out))
        out += b + b'\0' * (A16(len(b)) - len(b))
    soot_tex = {refs[0] for mid, vs, fs, refs in tv_materials(tv_ema, tex) if FAMILY[fs][0] == 'soot' and refs}
    qsoot = None
    if qw_tmpl_ete is not None:
        qt = dict(SB.ete_rows(qw_tmpl_ete))
        qsoot = qt[U32(qm[TEMPLATE['soot'][0]], TEMPLATE['soot'][1][0])]
    rows, seen = [], set()
    for t in used:
        if t in seen:
            continue
        seen.add(t)
        if t in cards:
            g = dark_cards_gtf(tex[cards[t]])
        elif t in solids:
            g = solid_gtf(tex[solids[t]])
        elif t in GENERATED:
            g = GENERATED[t]
        elif t not in tex:
            g = dict(SB.ete_rows(qw_tmpl_ete))[t]
        elif t in soot_tex and qsoot is not None and tex[t][24] == 0xbe:
            g = soot_gtf(tex[t], qsoot)
        else:
            g = fix_gtf(tex[t])
        rows.append((t, g))
    return bytes(out), rows, fam_of


def ete_bytes(rows):
    n = len(rows)
    hdr = 0x10 + 0x20 * n + 8
    out = bytearray(SB.align(hdr, 0x80))
    struct.pack_into('>IHH', out, 0, 0x00010000, n, hdr)
    for i, (hh, g) in enumerate(rows):
        r = 0x10 + 0x20 * i
        at = SB.align(len(out), 0x80)
        out += b'\0' * (at - len(out))
        struct.pack_into('>II', out, r + 0xC, hh, at - r - 8)
        out += g
    out += b'\0' * (SB.align(len(out), 0x80) - len(out))
    return SB.segs(bytes(out))
