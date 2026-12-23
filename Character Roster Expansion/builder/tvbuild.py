"""Build Quiz World costume files (.emo .ean .ema .esh .ete .esc) from a Quiz TV costume.

Recipe proven in-game on 80sGirl (2026-12-10): <=88 joints (tvreduce), no user channels, clips rotated 180,
bind-pose constants pruned and headers <= 0x3c0. Materials cloned from QW 80sGirl1 templates (tvmat2).
"""
import struct
import zipfile
import zlib

import numpy as np

import edgeclip as EC
import es01
import skins_build as SB
import tvclip as T
import tvean
import tvemo
import tvmat2
import tvreduce as R
from an_common import B, CLEAN
from tvcommon import tvpak, tvname, U32, U16

h = lambda s: (~zlib.crc32(s.upper().encode())) & 0xFFFFFFFF          # asset names (upper-cased)
jh = lambda s: s if isinstance(s, int) else (~zlib.crc32(s.encode())) & 0xFFFFFFFF                 # joint names (case kept)

PIE_FALLBACK = {'PIE1FACE': 'PIE3FACE', 'PIE3FACE': 'PIE1FACE', 'PIE1CHEST': 'PIE1FACE'}
PIE_EAN = 'Global/GRAPHICS/BZ3_PIE/Pie.ean'
BOMB_EAN = 'Global/GRAPHICS/BZ3_BOMB/Bomb.ean'
TUCK = 1.5                    # pie shell vertices outside a region are sunk this far under the skin
MAX_SEGMENTS = 32
PIE_MODE = 'shell3d'        # 'shell3d' = TV pie shell raised into 3D cream along the TV mask; else QW cream pieces
USE_SPLAT_MAP = True                # place/trim QW cream by the TV pie mask
PIE_SKIN = 'surface'        # 'surface' = cream follows the skin under it (allowed joints only); 'rigid' = head / spine
CHEST_SPLAT = 0.28          # chest cream reaches this share of the collar height down (Ash-like); None = whole TV mask
PIE_COLLARBONES = True      # chest cream may also follow the collarbones
AFRO_WAVE = 35              # degrees of smooth strand-direction variation on the afro (0 = off)
PIE_SKIN_ALL = False        # chest cream follows every joint under it (arms too)
PIE_SKIN_SMOOTH = 1         # blending of the cream's skin weights over its neighbours (more = drifts off the skin)
NOT_SURFACE = {'hair', 'opaquehair', 'cuthair', 'lensglass', 'glow', 'afro', 'solidhair', 'lash', 'soot', 'pie', 'eye', 'mouth'}     # not skin/clothes: no pie fitting against them

# QW-only clips (and any a TV character lacks) -> the character's own clip used in its place
STANDIN = {'_BOMB_HOLD_ALTER': '_BOMB_HOLD', '_CHOOSE_CATEGORY_ALTER': '_CHOOSE_CATEGORY',
           '_GUNGED_ANIM': '_KNOCKED_OUT', '_OVER_THE_EDGE_TEETER': '_IDLE_LOSING',
           '_OVER_THE_EDGE_FALL': '_KNOCKED_OUT', '_OVER_THE_EDGE_TRANS_IN': '_IDLE_LOSING',
           '_OVER_THE_EDGE_TRANS_OUT': '_IDLE_NEUTRAL', '_TAUNT_B': '_TAUNT_A'}
BOMB_STAGES = {'CATCH': 'CATCH', 'HOLD': 'HOLD', 'HOLDALTER': 'HOLD', 'INTRO': 'INTRO', 'OUTRO': 'OUTRO',
               'THROW': 'THROW'}
OTE_DONOR = {'STEVIE': ('RAZOR', 'Razor')}   # Over the Edge clips loaned from a QW character (ote.py)
SOOT_FACE = True            # add Gran's AN.SOOT_FACE.SHADERANIM
SOOT_ANIMS = (0x2d378ee7, 0x5aa95c17)      # AN.SOOT_CHEST_1 / _2 (shared, copied from Knight)


def qw_body_suffixes(clean):
    """The 40 body-clip suffixes a QW character carries (from the Robot's / Knight's .ean)."""
    import ean_names
    E = SB.ean_entries(clean.read(B.ROOT % ('KNIGHT', 'Knight', 1, 'ean')))
    have = {e['hash'] for e in E}
    out = [s[:-5] for s in ean_names.suffixes() if h('BZ9_KNIGHT' + s) in have]
    return sorted(out)


def tv_joint_names(t, L):
    es = L['es']
    return [U32(t, es + U32(t, es + 4) + 4 * j) for j in range(L['nj'])]


def find_lenses(t, L, mats):
    """Sunglass lenses: triangles of env/nodiff pieces in front of the eyes (box around the eyelashes, or the eyes).
    -> {tv material id: [UV triangles]}"""
    import edgeidx as EI
    segs = tvemo.tv_segments(t, L)
    mid_of = lambda s: U32(t, L['mats'] + 8 * U32(t, L['segmat'] + 4 * s['index']) + 4)
    fam = lambda m: tvmat2.FAMILY[mats[m][2]][0] if m in mats else None
    for want in ('lash', 'eye'):
        P = [s['pos'] for s in segs if fam(mid_of(s)) == want]
        if P:
            P = np.vstack(P)
            break
    else:
        return {}
    xm, z0, z1, y0 = np.abs(P[:, 0]).max() + 4, P[:, 2].min() - 5, P[:, 2].max() + 3, P[:, 1].min() - 2
    out = {}
    for s in segs:
        m = mid_of(s)
        if fam(m) not in ('env', 'nodiff'):
            continue
        p = s['pos']
        inz = (np.abs(p[:, 0]) <= xm) & (p[:, 2] >= z0) & (p[:, 2] <= z1) & (p[:, 1] >= y0)
        if inz.sum() < 3:
            continue
        tt = EI.decode(s['idx'], s['ni'])
        tt = tt[inz[tt].all(1)]
        for tri in tt:
            q = p[tri]
            n = np.cross(q[1] - q[0], q[2] - q[0])
            ny = n[1] / (np.linalg.norm(n) + 1e-9)
            out.setdefault(m, []).append((s['uv'][tri], q.mean(0), abs(float(ny))))
    for m, lst in out.items():
        # per side (left / right lens): glass = front-facing triangles inside the inner part of the lens outline
        C = np.array([c_ for _, c_, _ in lst])
        ny = np.array([n_ for _, _, n_ in lst])
        inner = np.zeros(len(lst), bool)
        tpos = np.zeros(len(lst))
        for side in (C[:, 0] < 0, C[:, 0] >= 0):
            f = side & (ny >= LENS_FACING)
            if f.sum() < 3:
                continue
            x0, x1 = np.percentile(C[f, 0], [3, 97])
            z0, z1 = np.percentile(C[f, 2], [3, 97])
            mx, mz = (x1 - x0) * LENS_RIM, (z1 - z0) * LENS_RIM
            inner |= f & (C[:, 0] > x0 + mx) & (C[:, 0] < x1 - mx) & (C[:, 2] > z0 + mz) & (C[:, 2] < z1 - mz)
            tpos[side] = np.clip((C[side, 2] - z0) / max(z1 - z0, 1e-6), 0, 1)
        out[m] = [(uv, float(t_), bool(i_)) for (uv, _, _), t_, i_ in zip(lst, tpos, inner)]
    return out


def find_glass(t, L, mats):
    """Lens glass pieces (TV sunglass shader 30f17391) -> {tv material id: [(uv triangle, height 0..1, True)]}."""
    import edgeidx as EI
    out = {}
    for s in tvemo.tv_segments(t, L):
        m = U32(t, L['mats'] + 8 * U32(t, L['segmat'] + 4 * s['index']) + 4)
        if m not in mats or mats[m][2] != 0x30f17391:
            continue
        tt = EI.decode(s['idx'], s['ni'])
        for tri in tt:
            out.setdefault(m, []).append((s['uv'][tri], float(s['pos'][tri][:, 2].mean())))
    for m, lst in out.items():
        zs = np.array([z_ for _, z_ in lst])
        lo, hi = np.percentile(zs, 5), np.percentile(zs, 95)
        out[m] = [(uv, float(np.clip((z_ - lo) / max(hi - lo, 1e-6), 0, 1)), True) for uv, z_ in lst]
    return out


LENS_FACING = 0.35          # lens glass faces the camera at least this much
LENS_RIM = 0.12             # outer part of each lens outline = frame


# Sunglass lens colours as they look in Quiz TV (sampled from its costume pictures), per (character, costume)
LENS_COLOUR = {('NERD', 1): (130, 165, 215), ('NERD', 2): (140, 180, 225), ('NERD', 3): (85, 110, 150),
               ('NERD', 4): (150, 200, 170), ('ACTIONGIRL', 1): (150, 70, 200), ('ACTIONGIRL', 2): (150, 70, 200),
               ('ACTIONGIRL', 3): (150, 70, 200), ('ACTIONGIRL', 4): (140, 140, 150), ('ASH', 1): (190, 120, 70),
               ('ASH', 2): (70, 150, 180), ('ASH', 3): (70, 150, 180), ('ASH', 4): (60, 140, 190)}
LENS_COLOUR.update({('PELVIS', v_): (190, 120, 35) for v_ in (1, 2, 3, 4)})
FRAME_COLOUR = {'PELVIS': (205, 160, 55)}          # metal frames (no colour texture in TV); others silver
SILVER = (175, 175, 180)


def costume_prefix(ch, mat_ids):
    for p in ['BZ3_%s_' % ch] + ['BZ3_%s_ALT%02d_' % (ch, k) for k in (1, 2, 3)] + ['BZ3_%s_ALT_%02d_' % (ch, k) for k in (1, 2, 3)] \
            + ['BZ3_%s_US_' % ch] + ['BZ3_%s_ALT%02d_US_' % (ch, k) for k in (1, 2, 3)]:     # QTV USA-only costumes
        if h(p + 'PIESPLAT') in mat_ids:
            return p
    raise ValueError('no pie material for ' + ch)


def _decode_tex(g):
    import io
    from PIL import Image
    fmt = g[24]
    w, hh = struct.unpack('>HH', g[32:36])
    four = {0x86: b'DXT1', 0x87: b'DXT3', 0x88: b'DXT5'}[fmt & ~0x60]
    bs = 8 if four == b'DXT1' else 16
    size = max(1, (w + 3) // 4) * max(1, (hh + 3) // 4) * bs
    pf = struct.pack('<II4s5I', 32, 4, four, 0, 0, 0, 0, 0)
    hdr = b'DDS ' + struct.pack('<7I44x', 124, 0x1007 | 0x80000, hh, w, size, 0, 1) + pf + struct.pack('<5I', 0x1000, 0, 0, 0, 0)
    return np.asarray(Image.open(io.BytesIO(hdr + g[0x80:0x80 + size])).convert('RGB'), float) / 255


def pie_regions(seg, mask):
    """-> (face bool per vertex, chest bool per vertex) from the TV pie mask (magenta = face, white = chest)."""
    hh, w = mask.shape[:2]
    uv = seg['uv']
    x = np.clip((uv[:, 0] % 1) * w, 0, w - 1).astype(int)
    y = np.clip((uv[:, 1] % 1) * hh, 0, hh - 1).astype(int)
    c = mask[y, x]
    return (c[:, 0] > .5) & (c[:, 1] < .5), c[:, 1] > .5


def tucked(seg, keep_mask):
    s = dict(seg)
    n = seg['nrm'] / np.maximum(np.linalg.norm(seg['nrm'], axis=1, keepdims=True), 1e-6)
    s['pos'] = np.where(keep_mask[:, None], seg['pos'], seg['pos'] - TUCK * n)
    return s


def build_costume(z, clean, ch, v, out_char, out_cap, out_v, keep_bone_names=(), qw_names=None, safe_spec=True,
                  qw_materials=False, qw_pie=True):
    """qw_materials: diagnostic - bind every piece to the QW 80sGirl1 material of its family and ship 80sGirl1's own
    .ema/.ete (isolates converted materials/textures from the geometry)."""
    """Quiz TV costume (ch, v) -> {pak entry: bytes} for QW folder BZ3_<out_char>/<out_cap><out_v>.*
    keep_bone_names: joints the character script needs (pie bones); qw_names: optional {tv joint: QW name hash}."""
    tmpl = {e: clean.read(B.ROOT % ('80SGIRL', '80sGirl', 1, e)) for e in ('emo', 'ema', 'esh', 'ete', 'esc')}
    t = z.read(tvname(z, ch, v, 'emo'))
    L = tvemo.tv_layout(t)
    tv_mat_ids = [U32(t, L['mats'] + 8 * i + 4) for i in range(L['nmat'])]
    prefix = costume_prefix(ch, tv_mat_ids)
    pie_tv, pie_face, pie_chest = h(prefix + 'PIESPLAT'), h(prefix + 'PIESPLAT_FACE'), h(prefix + 'PIESPLAT_CHEST')
    # pie mask (last texture of the TV pie material)
    tex = dict(tvmat2.tvmat.tv_ete_rows(z.read(tvname(z, ch, v, 'ete'))))
    mats = {m[0]: m for m in tvmat2.tv_materials(z.read(tvname(z, ch, v, 'ema')), tex)}
    tvmat2.LENS = {}                                   # frames keep their own (metal) look
    tvmat2.LENS_GLASS = find_glass(t, L, mats)         # the lens glass pieces (TV shader 30f17391)
    tvmat2.LENS_COLOUR = {m_: LENS_COLOUR[(ch, v)] for m_ in tvmat2.LENS_GLASS if (ch, v) in LENS_COLOUR}
    mask = _decode_tex(tex[mats[pie_tv][3][-1]])
    cream_lum = _decode_tex(tex[mats[pie_tv][3][0]]).mean(2)
    if PIE_MODE == 'shell3d':
        qw_pie = False

    rep_pie = []
    if qw_pie:
        import qwpie
        D = qwpie.donor(tmpl['emo'], tmpl['ema'])
    _, _, fam_of = tvmat2.convert(z.read(tvname(z, ch, v, 'ema')), z.read(tvname(z, ch, v, 'ete')), tmpl['ema'],
                                  (pie_face, pie_chest), tmpl['ete'], safe_spec=safe_spec, keep_pie_texture=qw_pie)
    qid = lambda i: (0x0d913526 if i == pie_face else 0x13fb88ba if i == pie_chest
                     else tvmat2.TEMPLATE[fam_of[i]][0]) if qw_materials else i

    def edit(segs, ids):
        segs, ids = _edit(segs, ids)
        return segs, [qid(i) for i in ids]

    def _edit(segs, ids):
        # big hair volumes (Stevie's afro: core + cards): shade as one smooth ball, normals out from its centre
        vol = [k for k, i in enumerate(ids) if mats.get(i, (0, 0, 0))[2] in tvmat2.HAIR_VOLUME_SHADERS]
        if vol:
            core = [segs[k]['pos'] for k, i in zip(range(len(ids)), ids) if fam_of.get(i) == 'solidhair']
            ctr = np.vstack(core or [segs[k]['pos'] for k in vol]).mean(0)
            segs = list(segs)
            for k in vol:
                sg = dict(segs[k])
                n = sg['pos'] - ctr
                n = n / np.maximum(np.linalg.norm(n, axis=1), 1e-6)[:, None]
                # one continuous tangent field (around the ball, horizontal) so the hair highlight does not
                # change from card to card
                tg = np.cross([0, 0, 1.0], n)
                bad = np.linalg.norm(tg, axis=1) < 1e-3
                tg[bad] = [1.0, 0, 0]
                tg = tg / np.linalg.norm(tg, axis=1)[:, None]
                if AFRO_WAVE:
                    # smooth wavy turn of the strand direction (a function of position only, so overlapping cards
                    # agree and no grid appears): breaks the single plastic highlight band into hair-like streaks
                    P = sg['pos'] - ctr
                    a = (np.sin(P[:, 0] * 0.55 + P[:, 2] * 0.31) + np.sin(P[:, 1] * 0.47 - P[:, 2] * 0.62 + 1.3)
                         + np.sin((P[:, 0] + P[:, 1]) * 0.83 + 2.1)) / 3 * np.radians(AFRO_WAVE)
                    tg = tg * np.cos(a)[:, None] + np.cross(n, tg) * np.sin(a)[:, None]
                    tg = tg / np.linalg.norm(tg, axis=1)[:, None]
                sg['nrm'], sg['tan'] = n.astype(sg['nrm'].dtype), tg.astype(sg['tan'].dtype)
                segs[k] = sg
        out_s = [s for s, i in zip(segs, ids) if i != pie_tv]
        out_i = [i for i in ids if i != pie_tv]
        if qw_pie:
            # QW sculpted cream pieces (80sGirl's) refit onto this body
            import qwpie
            body = [s for s, i in zip(segs, ids) if fam_of.get(i) not in NOT_SURFACE]
            tp = np.vstack([s['pos'] for s in body])
            wj = [R.skin_global(s) for s in body]
            tw = np.vstack([w for w, _ in wj]).astype(np.uint8)
            tj = np.vstack([g for _, g in wj]).astype(np.uint8)
            tdom = tj[np.arange(len(tj)), tw.argmax(1)]
            tworld = [np.array(X.t) for X in world]
            thead = names.index(jh(keep_bone_names[1]))
            D['head'] = next(p['main'] for p in D['pieces'] if p['kind'] == 'face')
            shell = next((s for s, i in zip(segs, ids) if i == pie_tv), None)
            splats = {}

            def pie_joints(kind, anc, chain):
                # joints the cream may follow: face = head subtree (jaw) + neck; chest = spine chain + collarbones
                # (chain children at/above their parent, not the neck/head branch); never arms
                if kind == 'face':
                    okj = list(qwpie._region(parents, anc, kind))
                    if parents[thead] is not None:
                        okj.append(parents[thead])
                    return okj
                okj = list(chain)
                if PIE_COLLARBONES:
                    for c in range(len(parents)):
                        p_ = parents[c]
                        if p_ in chain and c not in chain and c != thead and tworld[c][2] >= tworld[p_][2] - 1 \
                                and abs(tworld[c][0] - tworld[p_][0]) > 1.0:
                            okj.append(c)
                return okj
            if shell is not None and USE_SPLAT_MAP:
                from scipy.spatial import cKDTree
                # read the TV mask at every body vertex (denser than the shell): UV borrowed from the nearest shell
                # vertices (inverse distance; nearest only across UV seams)
                ST = cKDTree(shell['pos'])
                dd, ii = ST.query(tp, k=4)
                uvk = shell['uv'][ii] % 1.0
                ww = 1.0 / np.maximum(dd, 0.3)
                uv = (uvk * ww[:, :, None]).sum(1) / ww.sum(1)[:, None]
                seam = np.ptp(uvk, axis=1).max(1) > 0.08
                uv[seam] = uvk[seam, 0]
                hh_, w_ = mask.shape[:2]
                col = mask[np.clip((uv[:, 1] * hh_).astype(int), 0, hh_ - 1), np.clip((uv[:, 0] * w_).astype(int), 0, w_ - 1)]
                on_face, on_chest = (col[:, 0] > .5) & (col[:, 1] < .5), col[:, 1] > .5
                tn = np.vstack([s['nrm'] for s in body])
                tn = tn / np.maximum(np.linalg.norm(tn, axis=1), 1e-6)[:, None]
                BT = cKDTree(tp)
                sh_face, sh_chest = pie_regions(shell, mask)
                qwpie.LAST['body'] = dict(tp=tp, tn=tn, tdom=tdom, okj={})
                thz = tworld[thead][2]
                for kind, on in (('face', on_face), ('chest', on_chest)):
                    anc = thead if kind == 'face' else qwpie.match_joint(D, next(p for p in D['pieces'] if p['kind'] == kind), tworld, parents, thead)
                    chain, j = set(), parents[thead]
                    while j is not None:
                        chain.add(j)
                        j = parents[j]
                    if kind == 'face':
                        reg = np.isin(tdom, list(qwpie._region(parents, anc, kind)))
                    else:                       # whole torso front: skin on the root..neck chain (no arms)
                        chain, j = set(), parents[thead]
                        while j is not None:
                            chain.add(j)
                            j = parents[j]
                        reg = np.isin(tdom, list(chain))
                    sel = on & reg & (tn[:, 1] > 0.25)
                    if sel.sum() < 20:
                        continue
                    onf = (on & reg).astype(float)
                    front = np.clip((tn[:, 1] - 0.05) / 0.3, 0, 1)        # +y = front of the body
                    def coverage(P, onf=onf):
                        d2, i2 = BT.query(P, k=6)
                        w2 = 1.0 / np.maximum(d2, 0.3)
                        return (onf[i2] * w2).sum(1) / w2.sum(1)
                    # splat size/position: the TV shell's own front vertices in this map colour
                    sn = shell['nrm'] / np.maximum(np.linalg.norm(shell['nrm'], axis=1), 1e-6)[:, None]
                    s_on = (sh_face if kind == 'face' else sh_chest) & (sn[:, 1] > 0.25)
                    s_on &= (shell['pos'][:, 2] > thz - 12) if kind == 'face' else (shell['pos'][:, 2] < thz - 8)
                    pts = shell['pos'][s_on] if s_on.sum() >= 20 else tp[sel]
                    okj = pie_joints(kind, anc, chain)
                    wfrac = (tw * np.isin(tj, okj)).sum(1) / np.maximum(tw.sum(1), 1)
                    qwpie.LAST['body']['okj'][kind] = okj
                    splats[kind] = dict(points=pts, coverage=coverage, allowed=wfrac, target=tp[sel], front=front, nrm=tn)
                    rep_pie.append(('map_' + kind, int(sel.sum())))
            for p in D['pieces']:
                anchor = thead if p['kind'] == 'face' else qwpie.match_joint(D, p, tworld, parents, thead)
                pos, sc = qwpie.fit(D, p, tp, tdom, tworld, parents, anchor, splat=splats.get(p['kind']))
                if p['kind'] in splats:
                    rep_pie.append(('cover_' + p['kind'], round(float((qwpie.LAST['cov'] > .5).mean()), 2)))
                if PIE_SKIN == 'surface':
                    chain_, j_ = set(), parents[thead]
                    while j_ is not None:
                        chain_.add(j_)
                        j_ = parents[j_]
                    okj_ = pie_joints(p['kind'], anchor, chain_) if not (PIE_SKIN_ALL and p['kind'] == 'chest') else list(range(L['nj']))
                    skin, mo, ms, ss = qwpie.skin_surface(pos, p['pos'], tp, tw, tj, okj_, L['nj'],
                                                          thead if p['kind'] == 'face' else anchor, smooth=PIE_SKIN_SMOOTH)
                    rep_pie.append(('okj_' + p['kind'], len(okj_)))
                else:
                    skin, mo, ms, ss = qwpie.skin_rigid(pos, p['kind'], thead, tworld, parents, L['nj'])
                seg = dict(p, pos=pos, skin=skin, mat_offs=mo, mat_sizes=ms, skin_sizes=ss)
                out_s.append(seg)
                out_i.append(pie_face if p['kind'] == 'face' else pie_chest)
                rep_pie.append((p['kind'], p['nv'], [round(float(x), 2) for x in sc]))
        elif PIE_MODE == 'shell3d':
            # TV's own pie shell raised into 3D cream along the TV mask (shellpie)
            import shellpie, shellmesh
            shellpie.LAST.clear()
            shellmesh.LAST.clear()
            shellpie.LAST['skin'] = np.vstack([s_['pos'] for s_, i_ in zip(segs, ids) if fam_of.get(i_) not in NOT_SURFACE])
            shellpie.LAST['fams'] = [fam_of.get(i_) for i_ in ids if i_ != pie_tv]
            import edgeidx as EI
            occ = {'face': [], 'chest': []}
            for s_, i_ in zip(segs, ids):
                f_ = fam_of.get(i_)
                if i_ == pie_tv or f_ in ('soot', None):
                    continue
                tt = EI.decode(s_['idx'], s_['ni'])
                pp = s_['pos']
                pts = [pp, (pp[tt[:, 0]] + pp[tt[:, 1]] + pp[tt[:, 2]]) / 3,
                       (pp[tt[:, 0]] + pp[tt[:, 1]]) / 2, (pp[tt[:, 1]] + pp[tt[:, 2]]) / 2, (pp[tt[:, 2]] + pp[tt[:, 0]]) / 2]
                occ['chest' if f_ == 'env' else 'face'] += pts
            shellmesh.OCC = {k_: (np.vstack(v_) if v_ else None) for k_, v_ in occ.items()}
            thead = names.index(jh(keep_bone_names[1]))
            chain, j = set(), parents[thead]
            while j is not None:
                chain.add(j)
                j = parents[j]
            head_sub = {thead}
            grew = True
            while grew:
                grew = False
                for c_ in range(len(parents)):
                    if parents[c_] in head_sub and c_ not in head_sub:
                        head_sub.add(c_)
                        grew = True
            shells = []
            for s, i in zip(segs, ids):
                if i != pie_tv:
                    continue
                w_, j_ = R.skin_global(s)
                w_ = np.asarray(w_, float)
                j_ = np.asarray(j_)
                for kind, pid in (('face', pie_face), ('chest', pie_chest)):
                    okj = (head_sub | {parents[thead]}) if kind == 'face' else chain
                    share = (w_ * np.isin(j_, list(okj))).sum(1) / np.maximum(w_.sum(1), 1e-6)
                    shells.append((s, kind, pid, share >= 0.5))
            shellmesh.LIMIT.clear()
            if CHEST_SPLAT:                       # chest cream = a splat hanging from the collar, sized by the chest
                Mc = shellmesh.region_mask(mask, 'chest')
                pts_ = []
                for s_, kind_, _, allow_ in shells:
                    if kind_ != 'chest':
                        continue
                    yy = np.clip((s_['uv'][:, 1] % 1 * Mc.shape[0]).astype(int), 0, Mc.shape[0] - 1)
                    xx = np.clip((s_['uv'][:, 0] % 1 * Mc.shape[1]).astype(int), 0, Mc.shape[1] - 1)
                    nn_ = s_['nrm'] / np.maximum(np.linalg.norm(s_['nrm'], axis=1), 1e-6)[:, None]
                    pts_.append(s_['pos'][Mc[yy, xx] & allow_ & (nn_[:, 1] > 0.25)])
                P_ = np.vstack(pts_) if pts_ else np.zeros((0, 3))
                if len(P_) > 20:
                    top, waist = np.percentile(P_[:, 2], 98), np.percentile(P_[:, 2], 2)
                    bottom = max(top * (1 - CHEST_SPLAT), waist + 0.2 * (top - waist))   # never down to the trousers
                    shellmesh.LIMIT['chest'] = (bottom, 0.05 * top)
                    rep_pie.append(('chest_splat', round(float(top), 1), round(float(bottom), 1)))
            budget = MAX_SEGMENTS - 2 - len(out_s)           # keep a margin under the cap (30 tested in game)
            shellmesh.EDGE_SCALE = 1.0
            while True:
                for k_ in list(shellmesh.LAST):
                    shellmesh.LAST[k_] = []
                cream = [(seg, pid, kind) for s, kind, pid, allow in shells
                         for seg in shellmesh.build(s, mask, cream_lum, kind, allow=allow)]
                if len(cream) <= budget or shellmesh.EDGE_SCALE > 4:
                    break
                shellmesh.EDGE_SCALE *= 1.25           # too many segments for this costume: slightly coarser cream
            shellmesh.LAST['edge_scale'] = shellmesh.EDGE_SCALE
            shellmesh.EDGE_SCALE = 1.0
            for seg, pid, kind in cream:
                out_s.append(seg)
                out_i.append(pid)
                rep_pie.append(('cream_' + kind, seg['nv'], seg['ni'] // 3))
        else:
            for s, i in zip(segs, ids):
                if i == pie_tv:
                    face, chest = pie_regions(s, mask)
                    out_s += [tucked(s, face), tucked(s, chest)]
                    out_i += [pie_face, pie_chest]
        assert len(out_s) <= MAX_SEGMENTS, len(out_s)
        return out_s, out_i

    # joints: keep script bones, reduce to QW's budget
    names = tv_joint_names(t, L)
    if qw_names:
        names = [qw_names.get(j, n) for j, n in enumerate(names)]
    _, _, world, parents = tvemo.skeleton(t, L)
    segs0 = [s for s in tvemo.tv_segments(t, L) if s['kind'] == 'f4']
    keep_h = {jh(n) for n in keep_bone_names} | (set(qw_names.values()) if qw_names else set())
    missing = {n for n in keep_bone_names if jh(n) not in names}
    assert not missing, ('script bones not in rig', missing)
    removed = R.choose_removals(parents, R.usage(segs0, L['nj']), keep_h, names) if L['nj'] > R.MAX_JOINTS else []
    new = R.target_map(parents, removed)[1] if removed else None
    m, info = tvemo.convert(t, tmpl['emo'], names=names, removed=removed or None, seg_edit=edit,
                            user=(0, b'', b'', b''))
    ema, rows, fam = tvmat2.convert(z.read(tvname(z, ch, v, 'ema')), z.read(tvname(z, ch, v, 'ete')), tmpl['ema'],
                                    (pie_face, pie_chest), tmpl['ete'], safe_spec=safe_spec, keep_pie_texture=qw_pie)
    if qw_materials:
        ema, rows = tmpl['ema'], None
    ema_ids = {U32(b, 4) for _, b in tvmat2.tvmat.qw_mats(tvmat2.unz(ema))}
    assert set(info['materials_out']) <= ema_ids, [hex(x) for x in set(info['materials_out']) - ema_ids]
    esc = tvemo.esc_file(z.read(tvname(z, ch, v, 'esc')), info['cam'], info['cam_t'], tmpl['esc'])
    poses = es01.parse(m)['pose']
    ean, rep = build_ean(z, clean, ch, v, out_char, new, poses)
    if ch in OTE_DONOR:                     # Over the Edge: donor's clips retargeted onto this skeleton
        import ote
        from an_common import INST
        ean, rep['ote'] = ote.patch_ean(ean, m, out_char, zipfile.ZipFile(INST), OTE_DONOR[ch])
    root = lambda e: B.ROOT % (out_char, out_cap, out_v, e)
    esh, rep['shaders_added'] = fill_shaders(tmpl['esh'], ema, clean)
    files = {root('emo'): m, root('ean'): ean, root('ema'): ema, root('esh'): esh,
             root('ete'): tmpl['ete'] if rows is None else tvmat2.ete_bytes(rows), root('esc'): esc}
    rep.update(qwpie=rep_pie, prefix=prefix, joints_in=L['nj'], joints_out=info['joints_out'], segments=info['segments'],
               dropped_custom=info['dropped_custom'], materials=len(ema_ids), textures=len(rows or ()))
    return files, rep


# ------------------------------------------------------------------ animations
_QW_SHADERS = None


def fill_shaders(esh, ema, clean):
    """2026-12-12: every shader a material references must be in the costume's .esh, or the game freezes as the
    character loads (Vadar costumes' QW Overlord glow material needed 4 shaders 80sGirl's .esh lacks).
    Copies missing shader entries from Quiz World's own character .esh files; fails if one can't be found."""
    global _QW_SHADERS
    import graft
    if _QW_SHADERS is None:
        _QW_SHADERS = {}
        for n in clean.namelist():
            if n.endswith('.esh') and 'BZ3_CONTESTANTS' in n:
                for blk in graft.blocks(clean.read(n)):
                    _QW_SHADERS.setdefault(U32(blk, 4), blk)
    have = {U32(blk, 4) for blk in graft.blocks(esh)}
    d = tvmat2.unz(ema)
    need = set()
    for _, blk in tvmat2.tvmat.qw_mats(d):
        need |= {U32(blk, o) for o in range(0, len(blk) - 3, 4)} & set(_QW_SHADERS)
    missing = sorted(need - have)
    if missing:
        esh = graft.add_blocks(esh, [_QW_SHADERS[x] for x in missing])
    left = need - {U32(blk, 4) for blk in graft.blocks(esh)}
    assert not left, ['%08x' % x for x in left]
    return esh, ['%08x' % x for x in missing]


def _sec_es01(tv_sec, rotate):
    P = R.parse_es(tv_sec)
    poses = []
    for p in P['poses']:
        f = list(struct.unpack('>12f', p))
        if rotate:
            X = tvean.fk.X(tvean.ROT) * tvean.fk.X(f[0:4], f[4:7])
            f[0:4], f[4:7] = X.q, X.t
        poses.append(struct.pack('>12f', *f))
    return R.build_es01(P['names'], P['parents'], poses, (0, b'', b'', b''))


# QW's fixed bomb handover points (identical in every QW character's prop clips): the throw ends here in the
# thrower's space, the catch starts here in the catcher's space (QW moves the bomb to the catcher's seat BEFORE
# the catch clip; TV moves it after, so TV catch clips are in the thrower's space).
QW_THROW_END = (-42.0, 31.0, 131.0)
QW_CATCH_START = (62.0, 33.0, 131.0)


def _root_t_keys(d):
    for j, ks in zip(d['lists']['aT'], d['anim']['aT']):
        if j == 0:
            return ks
    return None


def _first_last_t(d):
    ks = _root_t_keys(d)
    if ks:
        ks = sorted(ks, key=lambda k: k.frame)
        return np.array(struct.unpack('>3f', ks[0].raw)), np.array(struct.unpack('>3f', ks[-1].raw))
    for j, raw in zip(d['lists']['cT'], d['const']['cT']):
        if j == 0:
            v = np.array(struct.unpack('>3f', raw))
            return v, v
    return None, None


def retarget_path(d, start=None, end=None):
    """Shift the prop's root translation so it starts at `start` and/or ends at `end` (None = keep), blending
    the correction smoothly over the clip so the original motion keeps its shape."""
    ks = _root_t_keys(d)
    assert ks, 'prop clip without animated translation'
    a, b = _first_last_t(d)
    ca = np.zeros(3) if start is None else np.array(start) - a
    cb = np.zeros(3) if end is None else np.array(end) - b
    n = max(1, d['frames'] - 1)
    for k in ks:
        u = min(1.0, max(0.0, k.frame / n))
        w = u * u * (3 - 2 * u)
        v = np.array(struct.unpack('>3f', k.raw)) + (1 - w) * ca + w * cb
        k.raw = struct.pack('>3f', *v)
    return d


def _prop(c, sec, rotate, start=None, end=None):
    d = T.decode_ea01(c)
    if rotate:
        tvean.rotate_roots(d, [0])
    if start is not None or end is not None:
        retarget_path(d, start, end)
    return EC.write(EC.resplit(d)), _sec_es01(sec, rotate)


def build_ean(z, clean, ch, v, out_char, new, poses):
    tv = tvean.tv_clips(z.read(tvname(z, ch, v, 'ean')))
    rep = dict(body=0, standins=[], bomb={}, pie={})
    entries = []
    for s in qw_body_suffixes(clean):
        src = tv.get(h('BZ3_%s%s' % (ch, s)))
        if src is None:
            alt = STANDIN.get(s, '_IDLE_NEUTRAL')
            src = tv[h('BZ3_%s%s' % (ch, alt))]
            rep['standins'].append((s, alt))
        else:
            rep['body'] += 1
        clip = tvean.convert_clip_user(src[0], [0], [], new, poses)
        entries.append(dict(hash=h('BZ9_%s%s.ANIM' % (out_char, s)), clip=clip, sec_hash=0, sec_count=0, sec=b''))
    # bomb props (character space -> rotated); character's own when TV has one, else TV's DEFAULT
    bomb = tvean.tv_clips(z.read(BOMB_EAN))
    tvch = {'VADAR': ('VADAR', 'VADER')}.get(ch, (ch,))
    def pick(ts):
        cands = ['%s_%s_MO.%s.NONAME.ANIM' % (ts, c, n) for c in tvch for n in ('BOMBPARENT', 'BOMBDUMMY')] + \
                ['%s_DEFAULT_MO.%s.NONAME.ANIM' % (ts, n) for n in ('BOMBPARENT', 'BOMBDUMMY')]
        return next(n for n in cands if h(n) in bomb)
    hd = T.decode_ea01(bomb[h(pick('HOLD'))][0])
    tvean.rotate_roots(hd, [0])
    hold_spot = tuple(_first_last_t(hd)[0])
    for qs, ts in BOMB_STAGES.items():
        name = pick(ts)
        c, sec, h2 = bomb[h(name)]
        start, end = {'THROW': (None, QW_THROW_END), 'CATCH': (QW_CATCH_START, hold_spot)}.get(qs, (None, None))
        clip, es = _prop(c, sec, True, start, end)
        entries.append(dict(hash=h('MO.BOMBPARENT.%sBOMB%s.ANIM' % (out_char, qs)), clip=clip, sec_hash=h2,
                            sec_count=0, sec=es))
        rep['bomb'][qs] = name
    # pie props (bone-relative -> not rotated)
    pie = tvean.tv_clips(z.read(PIE_EAN))
    for p in ('PIE1CHEST', 'PIE1FACE', 'PIE3FACE'):
        name = 'MO.PIEPARENT.MO_%s_%s.ANIM' % (p, ch)
        if h(name) not in pie:                  # Ash has no PIE1FACE clip in Quiz TV: use his other face hit
            name = 'MO.PIEPARENT.MO_%s_%s.ANIM' % (PIE_FALLBACK[p], ch)
        c, sec, h2 = pie[h(name)]
        clip, es = _prop(c, sec, False)
        entries.append(dict(hash=h('MO.PIEPARENT.%s%s.ANIM' % (p, out_char)), clip=clip, sec_hash=h2, sec_count=0,
                            sec=es))
        rep['pie'][p] = name
    # soot shader animations (shared)
    for e in SB.ean_entries(clean.read(B.ROOT % ('KNIGHT', 'Knight', 1, 'ean'))):
        if e['hash'] in SOOT_ANIMS:
            entries.append(dict(e))
    # face soot clip (Gran's): without AN.SOOT_FACE.SHADERANIM in the .ean no soot shows at all (Robbie, 2026-12-11)
    if SOOT_FACE:
        for e in SB.ean_entries(clean.read(B.ROOT % ('GRAN', 'Gran', 1, 'ean'))):
            if e['hash'] == 0x56bfbce9:
                entries.append(dict(e))
    return SB.ean_write(entries), rep
