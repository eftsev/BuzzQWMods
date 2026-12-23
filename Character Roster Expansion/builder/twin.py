"""2026-12-12: 'twin' material templates for Quiz TV costumes of characters Quiz World already has.

Instead of 80sGirl1's generic materials, each TV material is cloned from the material of the matching QW costume
(e.g. red/white Overlord -> QW Overlord2, green/purple -> QW Overlord_US1) that covers the same body part.
Body part match = nearest-vertex vote between the built (QW-space) TV mesh and the twin QW mesh, both scaled to the
same bounding box. Only colour/normal/spec-style materials (cloth, cloth2, env) and the glow are twinned.

Slots of a twin material: 0x224 = colour (TV colour texture, same preprocessing as before), a slot holding a
normal map = TV normal map; every other texture slot = a 4x4 solid of that QW texture's mean colour (QW masks/spec
maps are painted for QW's UV layout, so they can't be reused on the TV mesh).
"""
import struct
import zipfile

import numpy as np

import skins_build as SB
import tvmat
import texpreview as T
from an_common import CLEAN
from tvcommon import U32

GLOW_PARAM = 0x87be53f9
SKIP_TYPES = {0x6b4a5e9b, 0xfe3ee897, 0x707238a6}        # soot overlay, pie face/chest
TWINNED_FAMILIES = {'cloth', 'cloth2', 'env', 'glow'}


def unz(b):
    return SB.unsegs(b)[0] if b[:4] == b'segs' else b


def _norm(P):
    lo, hi = P.min(0), P.max(0)
    return (P - lo) / np.maximum(hi - lo, 1e-6)


def qw_costume(ch, stem):
    c = zipfile.ZipFile(CLEAN)
    base = 'Global/GRAPHICS/BZ3_CONTESTANTS/BZ3_%s/%s.' % (ch, stem)
    return {e: c.read(base + e) for e in ('emo', 'ema', 'ete', 'esh')}


def is_normal_map(g):
    img = T._tex_image(g)
    if img is None:
        return False
    m = img.reshape(-1, 3).mean(0)
    return m[2] > 0.7 and m[0] < 0.35            # QW normal maps: red channel 0, blue high


def solid_mean(g):
    import tvmat2
    img = T._tex_image(g)
    rgb = tuple(int(x * 255) for x in img.reshape(-1, 3).mean(0)) if img is not None else (128, 128, 128)
    return tvmat2._gtf_solid(0x86, rgb + (255,))


def plan(built_files, twin):
    """-> {tv material id: twin material block}, report. built_files = first-pass build of the costume."""
    emo = next(b for n, b in built_files.items() if n.endswith('.emo'))
    tv_segs = T._segments(emo)
    q_segs = T._segments(twin['emo'])
    qm = {U32(b, 4): b for _, b in tvmat.qw_mats(unz(twin['ema']))}
    cand = [(mid, P) for mid, P, _, _ in q_segs if mid in qm and U32(qm[mid], 0xC) not in SKIP_TYPES]
    QP = np.vstack([P for _, P in cand])
    QL = np.concatenate([[mid] * len(P) for mid, P in cand])
    Qn = _norm(QP)
    TP = np.vstack([P for _, P, _, _ in tv_segs])
    lo, hi = TP.min(0), TP.max(0)
    votes = {}
    for mid, P, _, _ in tv_segs:
        Pn = (P - lo) / np.maximum(hi - lo, 1e-6)
        for i in range(0, len(Pn), 512):
            d = ((Pn[i:i + 512, None, :] - Qn[None, :, :]) ** 2).sum(-1)
            for q in QL[d.argmin(1)]:
                votes.setdefault(mid, {}).setdefault(int(q), 0)
                votes[mid][int(q)] += 1
    out, rep = {}, {}
    tex = dict(SB.ete_rows(twin['ete']))
    for mid, v in votes.items():
        best = max(v, key=v.get)
        blk = qm[best]
        slots = [U32(blk, o) for o in range(0, len(blk) - 3, 4) if U32(blk, o) in tex]
        if U32(blk, 0x224) not in tex or not any(is_normal_map(tex[t]) for t in slots):
            rep['%08x' % mid] = ('%08x' % best, 'skipped: no colour+normal layout')
            continue
        out[mid] = blk
        rep['%08x' % mid] = ('%08x' % best, round(v[best] / sum(v.values()), 2))
    glow = [b for b in qm.values() if GLOW_PARAM in __import__('params').qw_params(bytes(b))]
    return out, glow[0] if glow else None, rep


def twin_textures(twin):
    return dict(SB.ete_rows(twin['ete']))


def fill(block, newid, colour_t, normal_t, tex, keep_textures=False):
    """Clone a twin block: id, colour slot 0x224, normal slot(s), other slots -> solid means.
    Returns (block bytes, {new hash: gtf} for generated solids, list of texture hashes used)."""
    import zlib
    h = lambda s: (~zlib.crc32(s.upper().encode())) & 0xFFFFFFFF
    b = bytearray(block)
    b[4:8] = struct.pack('>I', newid)
    gen, used = {}, []
    for o in range(0, len(b) - 3, 4):
        t = U32(b, o)
        if t not in tex:
            continue
        if keep_textures:
            used.append(t)
            continue
        if o == 0x224 and colour_t is not None:
            nt = colour_t
        elif is_normal_map(tex[t]) and normal_t is not None:
            nt = normal_t
        else:
            nt = h('BUZZ_TWIN_SOLID_%08X' % t)
            gen[nt] = solid_mean(tex[t])
        struct.pack_into('>I', b, o, nt)
        used.append(nt)
    return bytes(b), gen, used


SHIFT_PARAM = 0xada618ac       # QW colour-shift shaders (Overlord_US1) carry this param, like TV's shader 51330343


def is_shift(block):
    import params as P
    return SHIFT_PARAM in P.qw_params(bytes(block))
