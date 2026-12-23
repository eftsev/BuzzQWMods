"""Transplant a Quiz World character's sculpted cream-pie pieces (face + chest) onto an imported model.

QW pies are small modelled cream meshes (~330 verts, 1-4 units off the skin); TV pies are a flat painted shell.
The donor pieces keep their own RSX vertex stream (packed normals/tangents + UVs), compressed index list and
material; positions are refit and skinning is rebuilt for the target:
  * anchors: the donor piece's main joint (head / spine) -> the target's pie bone;
  * the donor region (body verts on that joint chain) is scaled per axis to the target's region bounding box;
  * each vertex keeps its height above the donor surface, measured along its direction from the anchor and
    re-applied over the target surface in the same direction (k-nearest-direction surface radius);
  * weights = those of the nearest target body vertex.
"""
import struct

import numpy as np
from scipy.spatial import cKDTree

import es01
import fk
import graft
import tvmat
import tvmat2
from tvcommon import U32, U16

FACE_TYPE, CHEST_TYPE = 0x707238a6, 0xfe3ee897
SKIP_TYPES = {FACE_TYPE, CHEST_TYPE, 0x6b4a5e9b, 0x304387eb, 0xa94ad651, 0x29da110a, 0x3bdaa1f1, 0xe97b991b}
A16 = lambda x: (x + 15) & ~15
SMOOTH_K, SMOOTH_ITERS = 24, 12
REFIT_ROUNDS, REFIT_SMOOTH = 0, 3
FIT_MODE = 'snap'
COV_LO, COV_HI = {'face': 0.02, 'chest': 0.04}, {'face': 0.18, 'chest': 0.25}
CLAMP_SLACK, CLAMP_K, CLAMP_ROUNDS = 0.25, 6, 8
ALLOW_LO = {'face': 0.4, 'chest': 0.6}   # skin-weight share on the piece's own bones below which cream is tucked
GX_MIN = {'face': 0.8, 'chest': 0.8}
H_MAX = {'face': 2.6, 'chest': 2.0}
THICK = {'face': 1.35, 'chest': 1.0}   # cream thickness factor (face creamier)
FRONT_LO = {'face': 0.15, 'chest': 0.3}
GROW = {'face': 1.1, 'chest': 1.0}
MIN_LIFT = 0.2          # visible cream (away from its edge) stays at least this far above the skin
ISLAND_MIN = 0.08      # visible pieces smaller than this share of the patch are tucked
EDGE_HOPS = 3          # cream edges fade down to the skin over this many neighbour steps
SINK = 2.5            # how far below the skin cream outside the TV splat is tucked
LAST = {}
WARP_ITERS, WARP_STEP, WARP_SMOOTH = 100, 0.5, 12   # bend the cream into the TV splat area (0 = off)
WARP_IN, WARP_COVER, WARP_PULL_K = 1.0, 1.5, 3


def _desc_len(b, o):
    return 8 + 8 * b[o]


def donor(emo, ema):
    """-> dict(pieces=[...], body=(pos, dominant joint), world, parents)."""
    L, sb, recs, starts, ends, total = graft._seg_info(emo)
    mesh = 0x40
    nmat = U32(emo, mesh + 8) & 0xFFFFFF
    ids = [U32(emo, mesh + 0x90 + 8 * k + 4) for k in range(nmat)]
    typ = {U32(b, 4): U32(b, 0xC) for _, b in tvmat.qw_mats(tvmat2.unz(ema))}
    segmat = [U32(emo, L['segmat'] + 4 * i) for i in range(len(recs))]
    S = es01.parse(emo)
    W = fk.world(S['parent'], [fk.X(p[0:4], p[4:7]) for p in S['pose']])
    pieces, bp, bj, allp = [], [], [], []
    for i, r in enumerate(recs):
        nv, ni = U16(r, 8), U16(r, 10)
        pos = np.frombuffer(emo[sb + U32(r, 0x18):sb + U32(r, 0x18) + 12 * nv], '>f4').reshape(nv, 3).astype(float)
        js = graft._joints_of(r)
        sk = np.frombuffer(emo[sb + U32(r, 0x40):sb + U32(r, 0x40) + 8 * nv], np.uint8).reshape(nv, 4, 2)
        dom = np.array([js[sk[v, sk[v, :, 0].argmax(), 1]] for v in range(nv)])
        t = typ.get(ids[segmat[i]])
        if t in (FACE_TYPE, CHEST_TYPE):
            idx_at, idx_sz = U32(r, 0x10), U16(r, 0x14) + U16(r, 0x16)
            s1_sz = U32(r, 0x24)
            d_in = sb + U32(r, 0x6C)
            pieces.append(dict(kind='face' if t == FACE_TYPE else 'chest', nv=nv, ni=ni, pos=pos,
                               main=int(np.bincount(dom).argmax()), rec8=bytes(r[0:8]),
                               idx=emo[sb + idx_at:sb + idx_at + idx_sz], idx_sizes=bytes(r[0x14:0x18]),
                               raw_s1=emo[sb + U32(r, 0x1C):sb + U32(r, 0x1C) + s1_sz], s1_sz=s1_sz,
                               in_desc=emo[d_in:d_in + _desc_len(emo, d_in)], io44=U32(r, 0x44), f48=U32(r, 0x48)))
        elif t not in SKIP_TYPES:
            bp.append(pos)
            bj.append(dom)
        if t not in (FACE_TYPE, CHEST_TYPE, 0x6b4a5e9b):
            allp.append(pos)
    return dict(pieces=pieces, body=(np.vstack(bp), np.concatenate(bj)), surface=np.vstack(allp),
                world=[np.array(w.t) for w in W], parents=S['parent'])


def _chain(parents, j, up=2):
    out = {j}
    for _ in range(up):
        if parents[j] is None:
            break
        j = parents[j]
        out.add(j)
    return out


def _subtree(parents, j):
    out = {j}
    for k in range(len(parents)):
        p = k
        while p is not None:
            if p == j:
                out.add(k)
                break
            p = parents[p]
    return out


def _region(parents, anchor, kind):
    return _subtree(parents, anchor) if kind == 'face' else _chain(parents, anchor)


def _radius(dirs, rad, q, k=8):
    T = cKDTree(dirs)
    d, i = T.query(q, k=k)
    w = 1.0 / np.maximum(d, 1e-3)
    return (rad[i] * w).sum(1) / w.sum(1)


def match_joint(D, piece, target_world, target_parents, target_head):
    """Target joint on the root->head chain at the same relative height as the donor piece's main joint."""
    def chain(world, parents, j):
        out = []
        while j is not None:
            out.append(j)
            j = parents[j]
        return out[::-1]
    dh = [j for j in range(len(D['parents'])) if D['parents'][j] is not None]
    # donor head = top of the donor chain through the piece's main joint: use the face piece's main if known
    dhead = D.get('head', piece['main'])
    dc = chain(D['world'], D['parents'], dhead)
    zD = lambda j: D['world'][j][2]
    fr = (zD(piece['main']) - zD(dc[0])) / max(1e-3, zD(dhead) - zD(dc[0]))
    tc = chain(target_world, target_parents, target_head)
    zT = lambda j: target_world[j][2]
    want = zT(tc[0]) + fr * (zT(target_head) - zT(tc[0]))
    return min(tc, key=lambda j: abs(zT(j) - want))


def fit(D, piece, target_pos, target_dom, target_world, target_parents, target_anchor, splat=None):
    """-> (new positions (nv, 3), per-axis scale) of a donor piece on the target: box-to-box on the front of the
    region, then heights above the surface kept along directions from the region centre."""
    kind = piece['kind']
    _k = (lambda v: v.get(kind, v.get('chest')) if isinstance(v, dict) else v)     # per-region setting
    regD = np.isin(D['body'][1], list(_region(D['parents'], piece['main'], kind)))
    regT = np.isin(target_dom, list(_region(target_parents, target_anchor, kind)))
    PD, PT = D['body'][0][regD], target_pos[regT]
    lo = lambda P: np.percentile(P, 3, axis=0)
    hi = lambda P: np.percentile(P, 97, axis=0)
    oD, oT = (lo(PD) + hi(PD)) / 2, (lo(PT) + hi(PT)) / 2          # region centres (radial origins)
    side = np.sign(np.median(piece['pos'][:, 1] - oD[1]))
    FD, FT = PD[np.sign(PD[:, 1] - oD[1]) == side], PT[np.sign(PT[:, 1] - oT[1]) == side]
    cD, cT = (lo(FD) + hi(FD)) / 2, (lo(FT) + hi(FT)) / 2
    sc = (hi(FT) - lo(FT)) / np.maximum(hi(FD) - lo(FD), 1e-3)
    if kind == 'chest':
        sc[2] = sc[0]                    # torso chain boxes differ in height; keep the splat's proportions
    if splat is not None:
        # TV splat map: the donor cream's contact patch (its foot on the donor skin) is mapped box-to-box onto the
        # patch the TV mask paints for this piece; depth follows the region box
        _, ci = cKDTree(D['surface']).query(piece['pos'])
        foot = D['surface'][ci]
        fp = splat['points']
        lo1 = lambda P: np.percentile(P, 1, axis=0)
        hi1 = lambda P: np.percentile(P, 99, axis=0)
        sx = (hi1(fp) - lo1(fp)) / np.maximum(hi1(foot) - lo1(foot), 1e-3)
        gx = float(np.clip(sx[0], GX_MIN.get(kind, 0.8), 1.4))
        gz = float(np.clip(sx[2], gx / 1.7, gx * 1.7))   # cover the TV splat; stretch capped at 1.7:1
        sc = np.array([gx, sc[1], gz]) * _k(GROW)
        lo, hi = lo1, hi1
        cD = (lo(foot) + hi(foot)) / 2
        cT = (lo(fp) + hi(fp)) / 2
        cT[1] = (lo(FT)[1] + hi(FT)[1]) / 2 + (cD[1] - (lo(FD)[1] + hi(FD)[1]) / 2) * sc[1]
    m = lambda P: cT + (P - cD) * sc
    oT = m(D['world'][piece['main']])     # one radial origin for both surfaces: the donor joint, mapped
    if FIT_MODE == 'affine':
        # shape-preserving: box-to-box stretch, then one depth shift (along the side the cream faces) so the
        # median height above the target surface equals the donor's
        base = m(piece['pos'])
        hD, _ = cKDTree(D['surface']).query(piece['pos'])
        T = cKDTree(target_pos)
        lo_, hi_ = -15.0, 15.0
        for _ in range(40):
            mid = (lo_ + hi_) / 2
            dT, _ = T.query(base + np.array([0, side * mid, 0]))
            if np.median(dT) > np.median(hD):
                hi_ = mid
            else:
                lo_ = mid
        return base + np.array([0, side * (lo_ + hi_) / 2, 0]), sc
    # height of every cream vertex above the donor skin (whole donor body, scaled like the cream)
    hD, _ = cKDTree(m(D['surface'])).query(m(piece['pos']))
    hD = np.minimum(hD * _k(THICK), _k(H_MAX))                 # no part of the cream stands far off the skin
    # snap to the target surface (mean of the k nearest points, smooth) and lift by the same height
    q = m(piece['pos'])
    if splat is not None and splat.get('target') is not None and WARP_ITERS:
        q = q + warp_to_area(q, piece['pos'], splat['target'])
    T = cKDTree(target_pos)
    d, i = T.query(q, k=6)
    w = 1.0 / np.maximum(d, 0.3)
    s = (target_pos[i] * w[:, :, None]).sum(1) / w.sum(1)[:, None]
    n = s - oT
    n /= np.linalg.norm(n, axis=1)[:, None]
    snapped = s + n * hD[:, None]
    # keep the sculpted cream intact: the fitting displacement is smoothed over each vertex's neighbours in the
    # original piece, so the cream bends as a whole instead of crumpling vertex by vertex
    base = q
    disp = snapped - base
    _, nb = cKDTree(piece['pos']).query(piece['pos'], k=min(SMOOTH_K, len(base)))
    for _ in range(SMOOTH_ITERS):
        disp = disp[nb].mean(1)
    # pull back to the sculpted heights, smoothing the correction too (alternating, converges)
    for _ in range(REFIT_ROUNDS):
        cur = base + disp
        d, i = T.query(cur, k=6)
        w = 1.0 / np.maximum(d, 0.3)
        s2 = (target_pos[i] * w[:, :, None]).sum(1) / w.sum(1)[:, None]
        n2 = s2 - oT
        n2 /= np.linalg.norm(n2, axis=1)[:, None]
        err = ((cur - s2) * n2).sum(1) - hD
        corr = -n2 * err[:, None]
        for _ in range(REFIT_SMOOTH):
            corr = corr[nb].mean(1)
        disp = disp + corr
    if splat is not None:
        # outside the TV splat the cream is tucked under the skin; inside it keeps its sculpted height
        cov = splat['coverage'](base + disp)
        for _ in range(2):
            cov = cov[nb].mean(1)
        f = np.clip((cov - _k(COV_LO)) / (_k(COV_HI) - _k(COV_LO)), 0, 1)
        if 'allowed' in splat:
            # only on skin that moves with this piece's bones (spine / head): arm and shoulder skin moves away
            # in animation and would leave the cream in the air
            _, ia = T.query(base + disp, k=6)
            al = splat['allowed'][ia].mean(1)
            for _ in range(2):
                al = al[nb].mean(1)
            alo = ALLOW_LO.get(kind, 0.6) if isinstance(ALLOW_LO, dict) else ALLOW_LO
            f = f * np.clip((al - alo) / (1.0 - alo), 0, 1) ** 2
        if 'front' in splat:
            # only on the front of the face / torso: nothing on the back, shoulders or under the jaw
            _, ia = T.query(base + disp, k=6)
            fr = splat['front'][ia].mean(1)
            f = f * np.clip((fr - _k(FRONT_LO)) / 0.4, 0, 1)
        f = _drop_islands(f, piece['pos'])
        # edges come down onto the skin: height fades to 0 over the last EDGE_HOPS neighbour steps of the patch
        hop = _hops_from_hidden(f > 0.5, piece['pos'])
        H = hD * f * np.clip(hop / EDGE_HOPS, 0, 1) - (1 - f) * SINK
        for _ in range(4):
            cur = base + disp
            d, i = T.query(cur, k=6)
            w = 1.0 / np.maximum(d, 0.3)
            s2 = (target_pos[i] * w[:, :, None]).sum(1) / w.sum(1)[:, None]
            n2 = s2 - oT
            n2 /= np.linalg.norm(n2, axis=1)[:, None]
            corr = -n2 * (((cur - s2) * n2).sum(1) - H)[:, None]
            for _ in range(2):
                corr = corr[nb].mean(1)
            disp = disp + corr
        LAST['cov'] = f
        # final one-sided clamp: nothing higher above the skin than its sculpted height (+ CLAMP_SLACK); light
        # local smoothing only, so the cream hugs the body without crumpling
        _, nb6 = cKDTree(piece['pos']).query(piece['pos'], k=min(CLAMP_K, len(base)))
        for _ in range(CLAMP_ROUNDS):
            cur = base + disp
            d, i = T.query(cur, k=6)
            w = 1.0 / np.maximum(d, 0.3)
            s2 = (target_pos[i] * w[:, :, None]).sum(1) / w.sum(1)[:, None]
            n2 = s2 - oT
            n2 /= np.linalg.norm(n2, axis=1)[:, None]
            dmin, jn = T.query(cur)
            if 'nrm' in splat:
                # signed: only cream OUTSIDE the skin is pulled down; tucked cream is pushed to SINK under the skin
                # (left at the surface it flickers through the skin as loose specks)
                sd = ((cur - target_pos[jn]) * splat['nrm'][jn]).sum(1)
                hid = f <= 0.5
                ex = np.where(sd > 0, np.maximum(dmin - (np.maximum(H, 0) + CLAMP_SLACK), 0), 0.0)
                corr = -(cur - target_pos[jn]) / np.maximum(dmin, 1e-6)[:, None] * ex[:, None]
                corr[hid] = -splat['nrm'][jn[hid]] * np.maximum(sd[hid] + SINK, 0)[:, None]
                low = (~hid) & (hop >= 2) & (sd < MIN_LIFT)        # visible sheet must not dip into the skin
                corr[low] = splat['nrm'][jn[low]] * (MIN_LIFT - sd[low])[:, None]
            else:
                ex = np.maximum(dmin - (np.maximum(H, 0) + CLAMP_SLACK), 0)
                corr = -(cur - target_pos[jn]) / np.maximum(dmin, 1e-6)[:, None] * ex[:, None]
            corr = 0.5 * corr + 0.5 * corr[nb6].mean(1)
            disp = disp + corr
    # seam duplicates (same donor position, different UV) must move together or the cream cracks
    key = np.round(piece['pos'], 3)
    _, grp = np.unique(key, axis=0, return_inverse=True)
    grp = grp.ravel()
    acc = np.zeros((grp.max() + 1, 3))
    np.add.at(acc, grp, disp)
    disp = acc[grp] / np.bincount(grp)[grp][:, None]
    if splat is not None:
        LAST[kind] = dict(pos=base + disp, f=LAST['cov'], target=splat.get('target'))
    return base + disp, sc


def _graph(pos0):
    """neighbour lists of the piece's vertices (k nearest within 2x the typical spacing); seam duplicates joined."""
    T = cKDTree(pos0)
    d, i = T.query(pos0, k=min(9, len(pos0)))
    sp = np.median(d[:, 1][d[:, 1] > 1e-4]) if (d[:, 1] > 1e-4).any() else 1.0
    return [set(int(j) for j, dd in zip(ii[1:], dd_[1:]) if dd <= 2.0 * sp) for ii, dd_ in zip(i, d)]


def _drop_islands(f, pos0):
    """visible cream must be one sheet: small visible pieces cut off from the main patch are tucked."""
    vis = f > 0.5
    if not vis.any():
        return f
    nb = _graph(pos0)
    comp = -np.ones(len(f), int)
    sizes = []
    for v in np.where(vis)[0]:
        if comp[v] >= 0:
            continue
        c = len(sizes)
        stack, comp[v], n = [v], c, 0
        while stack:
            u = stack.pop()
            n += 1
            for w in nb[u]:
                if vis[w] and comp[w] < 0:
                    comp[w] = c
                    stack.append(w)
        sizes.append(n)
    sizes = np.array(sizes)
    keep = sizes >= max(ISLAND_MIN * vis.sum(), 1)
    keep[sizes.argmax()] = True
    out = f.copy()
    out[vis & ~keep[np.maximum(comp, 0)]] = 0.0
    LAST['islands_dropped'] = int((~keep).sum())
    return out


def _hops_from_hidden(vis, pos0):
    nb = _graph(pos0)
    hop = np.where(vis, 99.0, 0.0)
    for _ in range(int(EDGE_HOPS) + 1):
        for v in np.where(vis)[0]:
            if nb[v]:
                hop[v] = min(hop[v], min(hop[w] for w in nb[v]) + 1)
    if not (~vis).any():
        hop[:] = 99.0
    return hop


def warp_to_area(q, pos0, target, iters=None):
    """front-view (x, z) bend of the cream so it fills the TV splat area: uncovered splat points pull their nearest
    cream vertex, cream outside the splat is pushed back in; the bend is smoothed over the piece so the sculpt
    stretches as a whole. -> (nv, 3) offsets (y = 0)."""
    iters = WARP_ITERS if iters is None else iters
    t2 = target[:, [0, 2]]
    Tt = cKDTree(t2)
    _, nb = cKDTree(pos0).query(pos0, k=min(SMOOTH_K, len(pos0)))
    w = np.zeros((len(q), 2))
    for _ in range(iters):
        Q = q[:, [0, 2]] + w
        dT, iT = Tt.query(Q)
        push = (t2[iT] - Q) * (dT > WARP_IN)[:, None]
        dC, iC = cKDTree(Q).query(t2, k=WARP_PULL_K)
        un = dC[:, 0] > WARP_COVER
        pull = np.zeros_like(Q)
        cnt = np.zeros(len(Q))
        for kk in range(WARP_PULL_K):
            np.add.at(pull, iC[un, kk], t2[un] - Q[iC[un, kk]])
            np.add.at(cnt, iC[un, kk], 1)
        pull /= np.maximum(cnt, 1)[:, None]
        F = push + pull
        for _ in range(WARP_SMOOTH):
            F = F[nb].mean(1)
        w += WARP_STEP * F
    out = np.zeros_like(q)
    out[:, 0], out[:, 2] = w[:, 0], w[:, 1]
    return out


def skin_rigid(new_pos, kind, head, world, parents, nj):
    """QW's own cream rigging: face cream on the head only; chest cream on the spine chain (root..neck), blended
    between the two chain joints that bracket each vertex's height. No arm/clavicle weights -> no stretching."""
    nv = len(new_pos)
    out = np.zeros((nv, 4, 2), np.uint8)
    if kind == 'face':
        out[:, 0] = (255, head)
    else:
        chain, j = [], parents[head]
        while j is not None:
            chain.append(j)
            j = parents[j]
        chain = sorted(chain, key=lambda k: world[k][2])
        zs = np.array([world[k][2] for k in chain])
        for v, p in enumerate(new_pos):
            z = p[2]
            if z <= zs[0]:
                out[v, 0] = (255, chain[0])
            elif z >= zs[-1]:
                out[v, 0] = (255, chain[-1])
            else:
                a = int(np.searchsorted(zs, z)) - 1
                t = (z - zs[a]) / max(zs[a + 1] - zs[a], 1e-6)
                wb = int(round(255 * t))
                out[v, 0] = (255 - wb, chain[a])
                out[v, 1] = (wb, chain[a + 1])
    blob = out.tobytes() + b'\0' * (A16(nv * 8) - nv * 8)
    return blob, struct.pack('>HH', 0, 0), struct.pack('>HH', nj * 0x30, 0), struct.pack('>HH', len(blob), 0)


def skin_surface(new_pos, piece_pos, target_pos, target_w, target_j, okj, nj, fallback, k=8, smooth=6):
    """Cream follows the skin under it: inverse-distance blend of the k nearest body vertices' weights, limited to
    the joints in okj (head+jaw+neck / spine+collarbones: no arm joints -> no stretching), smoothed over the
    piece's own neighbours so it bends as a whole. fallback = joint for vertices with no allowed weight."""
    nv = len(new_pos)
    okm = np.zeros(max(nj, int(target_j.max()) + 1), bool)
    okm[list(okj)] = True
    d, i = cKDTree(target_pos).query(new_pos, k=k)
    wv = 1.0 / np.maximum(d, 0.3)
    W = np.zeros((nv, len(okm)))
    for kk in range(k):
        tw = target_w[i[:, kk]].astype(float)
        tj = target_j[i[:, kk]].astype(int)
        tw = tw * okm[tj]
        s = np.maximum(target_w[i[:, kk]].astype(float).sum(1), 1)
        for c in range(tw.shape[1]):
            np.add.at(W, (np.arange(nv), tj[:, c]), wv[:, kk] * tw[:, c] / s)
    _, nb = cKDTree(piece_pos).query(piece_pos, k=min(SMOOTH_K, nv))
    for _ in range(smooth):
        W = W[nb].mean(1)
    tot = W.sum(1)
    W[tot < 1e-6, fallback] = 1.0
    out = np.zeros((nv, 4, 2), np.uint8)
    top = np.argsort(-W, axis=1)[:, :4]
    tw4 = np.take_along_axis(W, top, 1)
    tw4[tw4 < 0.02 * tw4[:, :1]] = 0
    q = np.floor(tw4 / tw4.sum(1, keepdims=True) * 255).astype(int)
    q[:, 0] += 255 - q.sum(1)
    out[:, :, 0] = q
    out[:, :, 1] = np.where(q > 0, top, 0)
    blob = out.tobytes() + b'\0' * (A16(nv * 8) - nv * 8)
    return blob, struct.pack('>HH', 0, 0), struct.pack('>HH', nj * 0x30, 0), struct.pack('>HH', len(blob), 0)


def skin_from_nearest(new_pos, target_pos, target_w, target_j, nj):
    """Weights of the nearest target body vertex, written with a full 0..nj-1 palette (normalised later)."""
    T = cKDTree(target_pos)
    _, i = T.query(new_pos)
    nv = len(new_pos)
    out = np.zeros((nv, 4, 2), np.uint8)
    out[:, :, 0] = target_w[i]
    out[:, :, 1] = target_j[i]
    blob = out.tobytes() + b'\0' * (A16(nv * 8) - nv * 8)
    return blob, struct.pack('>HH', 0, 0), struct.pack('>HH', nj * 0x30, 0), struct.pack('>HH', len(blob), 0)
