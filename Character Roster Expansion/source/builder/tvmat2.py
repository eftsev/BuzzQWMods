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
    'cloth2': (0xeac82845, (0x224, 0x264, 0x244)),     # TV cloth2 = matte fabric: QW plain cloth (80sGirl's cloth2 is satin)
    'env': (0xacd8a538, (0x224, 0x264, 0x244)),
    'face': (0x15e303cd, (0x224, 0x264, 0x244)),
    'nodiff': (0x688fcae3, (0x244, 0x224)),           # roles: normal, specular
    'hair': (0xadbd0367, (0x354, 0x374, 0x394)),      # roles: colour, normal, gloss
    'lash': (0x3b5eb3e0, (0x224,)),
    'afro': (0xadbd0367, (0x354, 0x374, 0x394)),      # = hair template; low gloss (no per-card streaks)
    'solidhair': (0xadbd0367, (0x354, 0x374, 0x394)),  # hair template like the cards (same shading); opaque texture
    'opaquehair': (0xadbd0367, (0x354, 0x374, 0x394)),
    'lensglass': (0x3b5eb3e0, (0x224,)),               # lens glass: tinted gradient texture (TV used a reflection map)
    'cuthair': (0x3b5eb3e0, (0x224,)),                 # soft blended lash template (chest hair layers)
    'lensenv': (0xacd8a538, (0x224, 0x264, 0x244)),     # env template: painted sunglass lenses + metal frames   # hair template, alpha = shine mask in TV (Pelvis): opaque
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
    0xfc34db54: ('opaquehair', (0, None, 2)),     # Pelvis: texture alpha is a shine mask, not cut-outs
    0xd7cef882: ('lash', (0,)), 0x8557cccb: ('afro', (0, None, None)),   # 8557cccb = Stevie's afro cards: QW alpha-tested hair, dull
    0x30f17391: ('lensglass', (0,)), 0x2a3e3234: ('lash', (0,)),     # 30f17391 = sunglass lens glass (not lashes)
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
             'face': (2, (107, 138, 255, 192)), 'nodiff': (1, (167, 167, 0, 255)), 'hair': (2, (172, 172, 172, 255)), 'opaquehair': (2, (172, 172, 172, 255))}
SAFE_SPEC['cuthair'] = (2, (60, 60, 60, 255))        # chest hair layer: dull
SAFE_SPEC['lensenv'] = (2, (167, 167, 0, 255))
# 2026-12-11, calibrated on 80sGirl (same in both games): QW uses TV hair gloss maps unchanged, and QW env/nodiff
# spec maps are exactly (R, R, 0) of the TV map, pixel by pixel. So those come from the TV textures, not solids.
SPEC_AS_IS = {'hair', 'opaquehair'}
SPEC_RR = {'env', 'nodiff', 'lensenv'}
LENS = {}           # tv material id -> [(uv triangle (3,2), height 0..1 in the lens, |facing|)] (set by tvbuild)
LENS_COLOUR = {}    # tv material id -> lens rgb as seen in Quiz TV (painted with a top-light gradient)
LENS_GLASS = {}     # lens glass material id -> [(uv triangle, height 0..1, True)] (set by tvbuild)
FRAME_COLOUR = (175, 175, 180)   # nodiff frames / metal (set per character by tvbuild)
LENS_K = 0.25       # lens reflection kept (QW's studio lights draw streaks over dark lenses)
CUTHAIR_MIN = 0.5   # cloth whose colour texture is mostly see-through = a hair layer (Pelvis' chest hair)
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


def solid_gtf(tv_gtf, keep_rgb=False):
    """Cut-out hair texture -> opaque DXT1: transparent texels filled with the texture's own dark hair colour.
    keep_rgb: the alpha is not a cut-out (shine mask): just drop it."""
    import numpy as np
    import sootmask
    import texstat
    a = texstat.rgba(fix_gtf(tv_gtf))
    al = np.ones_like(a[..., 3:4], dtype=float) if keep_rgb else a[..., 3:4] / 255.0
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


def _encode_rgb(template_gtf, rgb):
    """(h, w, 3) ints -> DXT1 GTF with the template's size/mip count."""
    import sootmask
    img = [[tuple(int(v) for v in rgb[y, x]) for x in range(rgb.shape[1])] for y in range(rgb.shape[0])]
    g = bytearray(fix_gtf(template_gtf)[:0x80])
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


def spec_rr_gtf(tv_gtf, lens_tris=None):
    """TV env/nodiff spec map -> QW packing (R, R, 0); lens triangles (UV) dimmed to LENS_K."""
    import numpy as np
    import texstat
    a = texstat.rgba(fix_gtf(tv_gtf)).astype(float)
    R = a[..., 0]
    if lens_tris is not None and len(lens_tris):
        from PIL import Image, ImageDraw
        hh, w = R.shape
        m = Image.new('L', (w, hh), 0)
        d = ImageDraw.Draw(m)
        for tri, _, glass in lens_tris:
            if not glass:
                continue
            d.polygon([(float(u % 1.0) * w, float(v % 1.0) * hh) for u, v in tri], fill=255)
        mk = np.asarray(m) > 0
        R = np.where(mk, R * LENS_K, R)
    rgb = np.stack([R, R, np.zeros_like(R)], -1).round().astype(int)
    return _encode_rgb(tv_gtf, rgb)


def _gtf_header(w, hh, mips):
    hdr = bytearray(0x80)
    struct.pack_into('>IIIIII', hdr, 0, 0x01040100, 0x80, 1, 0, 0x80, 0)
    hdr[0x18:0x1C] = bytes([0x86, mips, 2, 0])
    struct.pack_into('>IHHH', hdr, 0x1C, 0xAAE4, w, hh, 1)
    return bytes(hdr)


def _lens_colour(rgb, t):
    k = 0.65 + 0.6 * t                      # darker at the bottom, lighter at the top (sky reflection)
    return tuple(int(min(255, c * k)) for c in rgb)


def paint_lens(rgb_img, lens, colour, only_bright=False, min_facing=0.0):
    """Paint lens triangles into an (h, w, 3) image. only_bright: keep dark texels (frames) of an existing texture."""
    import numpy as np
    from PIL import Image, ImageDraw
    hh, w = rgb_img.shape[:2]
    base = Image.fromarray(rgb_img.astype(np.uint8))
    lum = np.asarray(base.convert('L')).astype(int)
    over = base.copy()
    d = ImageDraw.Draw(over)
    for tri, t, glass in lens:
        if not glass:
            continue
        pts = [(float(u % 1.0) * w, float(v % 1.0) * hh) for u, v in tri]
        d.polygon(pts, fill=_lens_colour(colour, t))
    return np.asarray(over).astype(int)


def lens_diffuse_gtf(tv_gtf, lens, colour):
    """env-family lens piece: its own colour texture with the lenses painted (frames keep their dark texels)."""
    import texstat
    a = texstat.rgba(fix_gtf(tv_gtf))
    return _encode_rgb(tv_gtf, paint_lens(a[..., :3], lens, colour))


def lens_glass_gtf(tris, colour, size=128):
    """Lens glass: solid tint, triangles painted with a vertical gradient (light top, darker bottom)."""
    import numpy as np
    img = np.zeros((size, size, 3), int) + np.array(_lens_colour(colour, 0.5), int)
    rgb = paint_lens(img, tris, colour)
    from PIL import Image, ImageFilter            # smooth the per-triangle steps
    rgb = np.asarray(Image.fromarray(rgb.astype(np.uint8)).filter(ImageFilter.GaussianBlur(4))).astype(int)
    return _encode_rgb(_gtf_header(size, size, int(np.log2(size)) - 1) + b'\0' * 16, rgb)


def lens_metal_gtf(lens, colour, metal, size=256):
    """nodiff lens piece (no colour texture in TV): metal tint everywhere, lens triangles painted."""
    import numpy as np
    img = np.zeros((size, size, 3), int) + np.array(metal, int)
    rgb = paint_lens(img, lens, colour)
    mips = int(np.log2(size)) - 1
    return _encode_rgb(_gtf_header(size, size, mips) + b'\0' * 16, rgb)


NORMAL_R0 = True
GLOW_STENCIL = 0xdd359863       # TV Vadar eyes/teeth stencil (costumes 1 + 4)
TEMPLATE['glow'] = (0x370d216d, ())     # QW Overlord1 glow material (+4 id); keeps its own two textures


def _glow_template():
    import zipfile
    import skins_build as SB
    from an_common import CLEAN
    q = zipfile.ZipFile(CLEAN)
    ema = q.read(SB.ROOT % ('OVERLORD', 'Overlord', 1, 'ema'))
    ete = dict(SB.ete_rows(q.read(SB.ROOT % ('OVERLORD', 'Overlord', 1, 'ete'))))
    blk = next(b for _, b in tvmat.qw_mats(unz(ema)) if U32(b, 4) == TEMPLATE['glow'][0])
    texs = {U32(blk, o): ete[U32(blk, o)] for o in range(0, len(blk) - 3, 4) if U32(blk, o) in ete}
    return blk, texs
WHITE_LIFT = 0.15       # near-white, colourless clothing texels brightened up to this much (216 -> ~248)


def white_lift_gtf(g):
    """DXT1/DXT5 colour texture: brighten light low-saturation colours by editing the block endpoints."""
    import numpy as np

    def lifted(c):
        mn, mx = c.min(1), c.max(1)
        w = np.clip((mn - 140) / 60, 0, 1) * np.clip(1 - (mx - mn - 20) / 30, 0, 1)
        return c * (1 + WHITE_LIFT * w)[:, None]
    return endpoint_map(g, lifted)


# 2026-12-12: per-material diffuse darkening, measured against Quiz TV footage. Vadar4's bodysuit texture is mid-grey
# (median 70) but reads near-black in Quiz TV (YouTube ~20-35; our 12-12 build ~40-65): grey texels x factor.
DARKEN = {0x15d7f50b: 0.5}


def darken_gtf(g, k):
    import numpy as np

    def dark(c):
        sat = c.max(1) - c.min(1)
        w = np.clip(1 - (sat - 15) / 25, 0, 1)          # greys only (the green stripe keeps its colour)
        return c * (1 - (1 - k) * w)[:, None]
    return endpoint_map(g, dark)


IRID_MIX = 0.8          # colour-shift paint (TV shader 51330343): purple -> this share of the shift colour


def irid_gtf(g, tint):
    """Vadar 4's colour-shifting paint, frozen: purple texels moved toward the shift colour (same brightness)."""
    import numpy as np
    tint = np.array(tint[:3], float)

    def shift(c):
        r, gg, b = c[:, 0], c[:, 1], c[:, 2]
        w = np.clip((np.minimum(r, b) - gg - 30) / 40, 0, 1) * np.clip(1 - (np.abs(r - b) - 40) / 40, 0, 1)
        v = np.maximum(r, b)[:, None] / 255.0
        new = np.clip(tint[None] * v * 255 * 1.15, 0, 255)
        return c * (1 - IRID_MIX * w)[:, None] + new * (IRID_MIX * w)[:, None]
    return endpoint_map(g, shift)


def endpoint_map(g, fn):
    """Apply fn((n, 3) colours) -> (n, 3) to every DXT1/DXT5 block's two colour endpoints."""
    import numpy as np
    b = bytearray(g)
    dxt5 = (b[0x18] & ~0x60) == 0x88
    step, co = (16, 8) if dxt5 else (8, 0)
    n = (len(b) - 0x80) // step
    raw = np.frombuffer(bytes(b[0x80:0x80 + n * step]), np.uint8).reshape(n, step).copy()
    blk = raw[:, co:co + 8]
    def dec(lo, hi):
        v = blk[:, lo].astype(np.int32) | (blk[:, hi].astype(np.int32) << 8)
        return np.stack([((v >> 11) & 31) * 255 / 31, ((v >> 5) & 63) * 255 / 63, (v & 31) * 255 / 31], 1), v
    def enc(c):
        c = np.clip(np.round(c), 0, 255)
        return (np.round(c[:, 0] * 31 / 255).astype(np.int32) << 11) | (np.round(c[:, 1] * 63 / 255).astype(np.int32) << 5) \
            | np.round(c[:, 2] * 31 / 255).astype(np.int32)
    c0, v0 = dec(0, 1)
    c1, v1 = dec(2, 3)
    n0, n1 = enc(fn(c0)), enc(fn(c1))
    if not dxt5:                                    # keep each block's mode: 4-colour needs c0 > c1
        four = v0 > v1
        eq = four & (n0 == n1)
        n1 = np.where(eq & (n1 > 0), n1 - 1, n1)
        n0 = np.where(eq & (n1 == 0) & (n0 == 0), 1, n0)
        sw = four & (n0 < n1)                       # order flipped: swap endpoints, indices 0<->1, 2<->3
        n0, n1 = np.where(sw, n1, n0), np.where(sw, n0, n1)
        idx = blk[:, 4:8]
        idx[sw] ^= 0x55
        blk[:, 4:8] = idx
        bad3 = ~four & (n0 > n1)                    # 3-colour blocks (rare): leave as they were
        n0, n1 = np.where(bad3, v0, n0), np.where(bad3, v1, n1)
    blk[:, 0], blk[:, 1] = n0 & 255, n0 >> 8
    blk[:, 2], blk[:, 3] = n1 & 255, n1 >> 8
    raw[:, co:co + 8] = blk
    b[0x80:0x80 + n * step] = raw.tobytes()
    return bytes(b)


def normal_r0_gtf(g):
    """DXT5 normal map: clear the red bits of both colour endpoints (x lives in alpha, y in green)."""
    b = bytearray(g)
    for p in range(0x80, len(b) - 15, 16):
        b[p + 9] &= 0x07
        b[p + 11] &= 0x07
    return bytes(b)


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
    if (W, H) != (w, hh):                # bigger TV mask (CaveGirl 512): scale to the QW template size
        from PIL import Image
        rs = lambda c: np.asarray(Image.fromarray(c.astype(np.uint8)).resize((W, H), Image.BILINEAR)).astype(int)
        r, g2, b3 = rs(r), rs(g2), rs(b3)
        w, hh = W, H
    img = [[(int(r[y, x]), int(max(g2[y, x], b3[y, x])), 0) for x in range(w)] for y in range(hh)]
    data = bytearray()
    for _ in range(g[25]):
        data += sootmask._encode(img)
        if len(img) > 1:
            img = sootmask._down(img)
    assert len(data) <= len(g) - 0x80
    g[0x80:0x80 + len(data)] = data
    return bytes(g)


# TV material parameter -> QW template parameter (calibrated on 80sGirl, the same character in both games: the hair
# and eye values are identical there; nodiff = lens tint, best guess). Entry: qw name ('base' = first colour) ->
# list per component of (tv name, component) or None (keep QW value). The 4th component (alpha) is always kept.
COPY_PARAMS = True
TWIN = None     # set by the installer: {'blocks': {tv material id: QW twin block}, 'glow': block, 'tex': {hash: gtf}}
_C3 = lambda n: [(n, 0), (n, 1), (n, 2), None]
PARAM_MAP = {
    'hair': {'base': _C3(0x1f857a4e), 0x18fec0bc: _C3(0x9bdc5e0d), 0x18cd2ea4: _C3(0x5f9a8411),
             0xb2471438: [(0x9d12fcac, 0), (0x94e2a174, 0), None, (0x5cb73465, 0)]},
    'eye': {0xe3e02562: _C3(0x6fb11751)},
    'nodiff': {'base': _C3(0x196da740), 0x926761fb: _C3(0x8b07bbb8)},
}
PARAM_MAP['opaquehair'] = PARAM_MAP['hair']


def copy_params(b, tv_blk, fam):
    import params as P
    m = PARAM_MAP.get(fam)
    if not m:
        return
    tvp, qwp = P.tv_params(bytes(tv_blk)), P.qw_params(bytes(b))
    for qn, comps in m.items():
        if qn not in qwp:
            continue
        off, vals = qwp[qn]
        vals = list(vals)
        for i, c in enumerate(comps):
            if c and c[0] in tvp:
                vals[i] = tvp[c[0]][c[1]]
        struct.pack_into('>4f', b, off, *vals)


def convert(tv_ema, tv_ete, qw_tmpl_ema, pie_ids, qw_tmpl_ete=None, safe_spec=True, keep_pie_texture=True):
    """pie_ids = (face id, chest id) for the QW pie materials.
    Returns (QW .ema bytes, [(hash, gtf)] for the .ete, {tv material id: family})."""
    tex = dict(tvmat.tv_ete_rows(tv_ete))
    qm = {U32(b, 4): b for _, b in tvmat.qw_mats(unz(qw_tmpl_ema))}
    blocks, used, fam_of, solids, cards, opaques = [], [], {}, {}, {}, {}
    tv_blocks = [blk for _, blk in tvmat.tv_mats(unz(tv_ema))]
    specrr, tints, lensdiff, glass, nrm0, lift, irid, glowtex = {}, {}, {}, {}, {}, {}, {}, {}
    darkt, twin_gen = {}, {}
    for (mid, vs, fs, refs), tvb in zip(tv_materials(tv_ema, tex), tv_blocks):
        fam, roles = FAMILY[fs]
        if GLOW_STENCIL in refs[:2]:                     # Vadar eyes/teeth (mask + lash layer): QW Overlord's glow
            fam, roles = 'glow', ()
            g_blk, g_tex = _glow_template()
            qm[TEMPLATE['glow'][0]] = g_blk
            glowtex.update(g_tex)
        if fam == 'nodiff' and mid in LENS_COLOUR:      # painted lenses need a colour slot: env template
            fam, roles = 'lensenv', (None, 0, 1)
        if fam in ('cloth', 'cloth2') and refs:
            import numpy as np
            import texstat
            _a = texstat.rgba(fix_gtf(tex[refs[0]]))
            if (_a[..., 3] < 128).mean() > CUTHAIR_MIN:
                fam = 'cuthair'
                tints[mid] = _a[..., :3][_a[..., 3] > 128].mean(0) / 255.0
        outs = [('pie_face', pie_ids[0]), ('pie_chest', pie_ids[1])] if fam == 'pie' else [(fam, mid)]
        for f, newid in outs:
            tid, slots = TEMPLATE[f]
            b = bytearray(qm[tid])
            b[4:8] = struct.pack('>I', newid)
            for k, off in enumerate(slots):
                r = roles[k] if k < len(roles) else None
                twin_shift = TWIN is not None and mid in TWIN['blocks'] and __import__('twin').is_shift(TWIN['blocks'][mid])
                if fs == 0x51330343 and k == 0 and refs and not twin_shift:   # colour-shift paint, frozen
                    # (not when the QW twin has a real colour-shift shader: it gets the raw purple texture)
                    import params as P
                    t = h('BUZZ_TV_IRID_%08X_%08X' % (refs[0], mid))
                    irid[t] = (refs[0], P.tv_params(bytes(tvb)).get(0xada618ac, (0.3, 0.9, 0.3)))
                elif fs in CARD_SHADERS and k == 0 and refs:
                    t = h('BUZZ_TV_CARDS_%08X' % refs[0])
                    cards[t] = refs[0]
                elif f == 'solidhair' and k == 0 and refs:
                    t = h('BUZZ_TV_SOLID_%08X' % refs[0])
                    solids[t] = refs[0]
                elif f == 'lensglass' and k == 0:
                    t = h('BUZZ_TV_LENSGLASS_%08X' % mid)
                    col = LENS_COLOUR.get(mid)
                    if col is None:                 # no sampled colour: the lens's own TV tint
                        import params as P
                        c3 = P.tv_params(bytes(tvb)).get(0x8b07bbb8, (0.2, 0.2, 0.2))
                        col = tuple(int(255 * min(1.0, x)) for x in c3[:3])
                    glass[t] = (LENS_GLASS.get(mid, []), col)
                elif mid in LENS_COLOUR and k == 0 and f in ('env', 'lensenv'):
                    t = h('BUZZ_TV_LENSDIFF_%08X' % mid)
                    if f == 'env':
                        lensdiff[t] = ('env', refs[roles[0]], LENS[mid], LENS_COLOUR[mid])
                    else:
                        lensdiff[t] = ('metal', None, LENS[mid], LENS_COLOUR[mid], FRAME_COLOUR)
                elif f == 'opaquehair' and k == 0 and refs:
                    t = h('BUZZ_TV_OPAQUE_%08X' % refs[0])
                    opaques[t] = refs[0]
                elif f.startswith('pie') and keep_pie_texture:
                    t = U32(b, off)                     # QW template's own cream normal map (transplanted QW pieces)
                elif f in SPEC_AS_IS and k == SAFE_SPEC[f][0] and r is not None and r < len(refs):
                    t = refs[r]
                elif f in ('hair', 'opaquehair') and k == 1 and r is not None and r < len(refs) \
                        and (tex[refs[r]][24] & ~0x60) == 0x86:
                    t = FLAT_NORMAL                    # DXT1 hair normal map: no x channel in QW's packing
                elif f in SPEC_RR and k == SAFE_SPEC[f][0] and r is not None and r < len(refs):
                    lens = LENS.get(mid)
                    t = h('BUZZ_TV_SPECRR_%08X_%08X' % (refs[r], mid if lens is not None else 0))
                    specrr[t] = (refs[r], lens)
                elif safe_spec and f in SAFE_SPEC and k == SAFE_SPEC[f][0]:
                    t = h('BUZZ_TV_SPEC_%d_%d_%d_%d' % SAFE_SPEC[f][1])
                elif mid in DARKEN and k == 0 and r is not None and r < len(refs):
                    t = h('BUZZ_TV_DARK_%08X_%08X' % (refs[r], mid))
                    darkt[t] = (refs[r], DARKEN[mid])
                elif WHITE_LIFT and f in ('cloth', 'cloth2') and k == 0 and r is not None and r < len(refs) \
                        and (tex[refs[r]][24] & ~0x60) in (0x86, 0x88):
                    t = h('BUZZ_TV_LIFT_%08X' % refs[r])    # light greys -> white (QW shader is dimmer than TV's)
                    lift[t] = refs[r]
                elif r is not None and r < len(refs) and NORMAL_R0 and (tex[refs[r]][24] & ~0x60) == 0x88 and (
                        (f in ('cloth', 'cloth2', 'face', 'env', 'lensenv') and k == 1) or (f == 'nodiff' and k == 0)):
                    t = h('BUZZ_TV_NRM0_%08X' % refs[r])    # QW keeps red = 0 in every converted normal map
                    nrm0[t] = refs[r]
                elif r is not None and r < len(refs):
                    t = refs[r]
                elif f == 'nodiff' and k == 1 or f not in ('nodiff',) and k == 2:
                    t = BLACK_SPEC
                else:
                    t = FLAT_NORMAL
                assert U32(b, off) != 0, (f, hex(off))
                struct.pack_into('>I', b, off, t)
                used.append(t)
            if COPY_PARAMS:
                copy_params(b, tvb, f)
            if f == 'glow':                     # glow colour = the TV mask colour; template's textures
                import params as P
                qp = P.qw_params(bytes(b))
                # 2026-12-12: the TV glow colour is 36f8c537 (Vadar1/2 red, 3 gold, 4 white, US1 pink, US2 blue);
                # 6fb11751 is the dark mask base (grey) - only a fallback
                tvp = P.tv_params(bytes(tvb))
                col = tvp.get(0x36f8c537, tvp.get(0x6fb11751, (1.0, 0.12, 0.12)))
                struct.pack_into('>3f', b, qp[0x87be53f9][0], *col[:3])
                used.extend(sorted(glowtex))
            if f == 'cloth':                    # strongly coloured TV sheen (e.g. Vadar's blue-purple): copy it (QW's Mime rule)
                import params as P
                sh = P.tv_params(bytes(tvb)).get(0x5f9a8411)
                qp = P.qw_params(bytes(b))
                if sh is not None and 'base' in qp and max(sh[:3]) - min(sh[:3]) > 0.5 and sh[2] > sh[0]:
                    struct.pack_into('>3f', b, qp['base'][0], *sh[:3])
            if f == 'cloth2':                   # neutral tint (template's is 80sGirl's pink)
                import params as P
                qp = P.qw_params(bytes(b))
                if 'base' in qp:
                    struct.pack_into('>4f', b, qp['base'][0], 1.0, 1.0, 1.0, 1.0)
            if f == 'cuthair':                  # sheen in the layer's own colour (QW 80sGirl ratios)
                import params as P
                qp = P.qw_params(bytes(b))
                for qn, kk in (('base', 1.0), (0x18fec0bc, 1.25), (0x18cd2ea4, 1.35)):
                    if qn in qp:
                        off, vals = qp[qn]
                        c3 = [min(1.0, float(x) * kk) for x in tints[mid]]
                        struct.pack_into('>4f', b, off, *(c3 + [vals[3]]))
            if TWIN is not None and f in ('cloth', 'cloth2', 'env') and mid in TWIN['blocks']:
                import twin as TW                   # QW twin costume's own material for this body part
                b2, gen, u2 = TW.fill(TWIN['blocks'][mid], mid, U32(b, 0x224), U32(b, 0x264), TWIN['tex'])
                twin_gen.update(gen)
                used.extend(u2)
                b = bytearray(b2)
            elif TWIN is not None and f == 'glow' and TWIN.get('glow') is not None:
                import twin as TW, params as P      # the twin costume's glow (keeps its textures), TV glow colour
                b2, _, u2 = TW.fill(TWIN['glow'], mid, None, None, TWIN['tex'], keep_textures=True)
                b = bytearray(b2)
                for t2 in u2:
                    glowtex[t2] = TWIN['tex'][t2]
                used.extend(u2)
                tvp = P.tv_params(bytes(tvb))
                col = tvp.get(0x36f8c537, tvp.get(0x6fb11751, (1.0, 0.12, 0.12)))
                qp = P.qw_params(bytes(b))
                struct.pack_into('>3f', b, qp[0x87be53f9][0], *col[:3])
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
        if t in twin_gen:
            g = twin_gen[t]
        elif t in cards:
            g = dark_cards_gtf(tex[cards[t]])
        elif t in solids:
            g = solid_gtf(tex[solids[t]])
        elif t in glass:
            g = lens_glass_gtf(*glass[t])
        elif t in irid:
            g = irid_gtf(fix_gtf(tex[irid[t][0]]), irid[t][1])
        elif t in glowtex:
            g = glowtex[t]
        elif t in darkt:
            g = darken_gtf(fix_gtf(tex[darkt[t][0]]), darkt[t][1])
        elif t in lift:
            g = white_lift_gtf(fix_gtf(tex[lift[t]]))
        elif t in nrm0:
            g = normal_r0_gtf(fix_gtf(tex[nrm0[t]]))
        elif t in lensdiff:
            e = lensdiff[t]
            g = lens_diffuse_gtf(tex[e[1]], e[2], e[3]) if e[0] == 'env' else lens_metal_gtf(e[2], e[3], e[4])
        elif t in specrr:
            g = spec_rr_gtf(tex[specrr[t][0]], specrr[t][1])
        elif t in opaques:
            g = solid_gtf(tex[opaques[t]], keep_rgb=True)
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
