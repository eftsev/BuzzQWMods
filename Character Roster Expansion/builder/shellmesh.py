"""3D cream mesh from Quiz TV's pie shell, cut exactly along the TV pie mask.

Quiz TV draws the pie as a body-hugging shell (same triangles as the skin, same skin weights) painted by a mask
texture. Here, per region (face / chest):
  1. the shell triangles in and around the mask area are taken (their real connectivity, decoded by edgeidx)
  2. they are subdivided (midpoints, crack-free) so the cream can follow the mask outline closely
  3. every vertex gets its signed distance to the mask edge (texture-space distance field, converted to world
     units) and is raised along the shell normal: 0 at the edge, rising to the cream thickness inside, a small dip
     outside so the edge tucks into the skin; triangles completely outside the mask are removed
  4. normals are rebuilt from the new triangles, skin weights interpolated from the shell (same joint palette)
Base of the cream = the shell = the skin surface, so the cream touches the body everywhere and moves with it.
"""
import struct
import numpy as np
from scipy import ndimage
import edgeidx
from shellpie import region_mask, signed_px, sample, px_scale

H_MAX = {'face': 1.6, 'chest': 1.7}    # cream thickness inside the splat
SLOPE = 0.9                            # rise per unit distance from the edge
DIP = 1.0                              # outside the edge the cream dips under the skin (linear crossing = smooth outline)
LUMP = 0.45                            # +- share of thickness taken from the TV cream texture
LUMP_BLUR = 3
MAX_NV = 850                           # Edge segment budget, kept under QW's largest skinned segment (992 v)
MAX_NI = 4200                          # (QW's largest: 4824 indices)
EDGE_TARGET = {'face': 0.8, 'chest': 0.55}   # subdivide the shell until cream triangles are about this big
MAX_LEVELS = 3
EDGE_SCALE = 1.0                       # >1 = coarser cream (tvbuild raises it when a costume runs out of segments)
NORMAL_SMOOTH = 6                      # smoothing steps of the raise direction
LAST = {}
EDGE_BLUR = 3.0                        # px blur of the splat's distance field (rounds the outline)
EDGE_BAND = 2.0                        # thickness is smoothed this far in from the edge (world units)
EDGE_SMOOTH = 6
EDGE_SINK = 0.15                       # the cream's outline sits this far under the shell (tucked, no lip)
LIMIT = {}                             # kind -> (bottom z, drip length): cream kept above a ragged line (set by tvbuild)
OCC = {}                               # kind -> points of other geometry the cream must cover (set by tvbuild)
SNAP = 0.35                            # open edges of separate shell pieces closer than this are joined
SKIN_JOIN = 1.2                        # open edges of separate pieces this close share skin weights (move together)
SKIRT = 0.35                           # walls under open cream edges reach this far below the skin
FILL_R = {'face': 2.5, 'chest': 4.5}                            # grooves narrower than about this are bridged by the cream
FILL_K = {'face': 0.5, 'chest': 0.3}                            # cone slope of the fill (lower = flatter bridges)
FILL_SMOOTH = 8                        # smoothing steps of the added thickness
FILL_MAX = {'face': 2.5, 'chest': 4.0}                          # most extra thickness the fill may add
COVER_MAX = 1.6                        # tallest feature (above the skin) the cream rises over
COVER_LAT = 0.7                        # lateral reach of a covered point
COVER_MARGIN = 0.25                    # cream kept this far above a covered feature
COVER_SD = 0.4                         # only this far inside the splat (edges and holes stay as TV drew them)


def _subdivide(A, tris):
    """midpoint subdivision; A = dict of per-vertex arrays (interpolated linearly)."""
    n = len(next(iter(A.values())))
    key = {}
    new = {k: [v] for k, v in A.items()}
    extra = {k: [] for k in A}

    def mid(a, b):
        k = (a, b) if a < b else (b, a)
        if k not in key:
            key[k] = n + len(key)
            for name in A:
                extra[name].append((A[name][a] + A[name][b]) / 2)
        return key[k]

    out = []
    for a, b, c in tris:
        ab, bc, ca = mid(a, b), mid(b, c), mid(c, a)
        out += [(a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca)]
    B = {k: (np.concatenate([A[k], np.array(extra[k])]) if extra[k] else A[k]) for k in A}
    return B, np.array(out, np.int64)


def _neighbours(T, n):
    nb = [set() for _ in range(n)]
    for a, b, c in T:
        nb[a] |= {b, c}; nb[b] |= {a, c}; nb[c] |= {a, b}
    return nb


def _vertex_normals(P, T):
    fn = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    N = np.zeros_like(P)
    for k in range(3):
        np.add.at(N, T[:, k], fn)
    return N / np.maximum(np.linalg.norm(N, axis=1), 1e-9)[:, None]


def _weld(P, tol=1e-4):
    """group ids of coincident vertices (the shell repeats vertices along UV seams)."""
    from scipy.spatial import cKDTree
    g = np.arange(len(P))
    for a, b in sorted(cKDTree(P).query_pairs(tol)):
        ra, rb = a, b
        while g[ra] != ra: ra = g[ra]
        while g[rb] != rb: rb = g[rb]
        g[max(ra, rb)] = min(ra, rb)
    for i in range(len(g)):
        while g[g[i]] != g[i]: g[i] = g[g[i]]
    return np.unique(g, return_inverse=True)[1]


def _gred(x, g, how):
    """per-vertex value -> value shared by every vertex of its weld group."""
    if how == 'mean':
        cnt = np.bincount(g).astype(float)
        if x.ndim == 1:
            return (np.bincount(g, x) / cnt)[g]
        return np.stack([np.bincount(g, x[:, k]) / cnt for k in range(x.shape[1])], 1)[g]
    out = np.full(g.max() + 1, -np.inf if how == 'max' else np.inf)
    (np.maximum if how == 'max' else np.minimum).at(out, g, x)
    return out[g]


def _open_edges(T):
    """directed edges (u, v, w) used by only one triangle (w = that triangle's third vertex)."""
    from collections import Counter
    c = Counter()
    for a, b, d in T:
        for u, v in ((a, b), (b, d), (d, a)):
            c[(min(u, v), max(u, v))] += 1
    out = []
    for a, b, d in T:
        for u, v, w in ((a, b, d), (b, d, a), (d, a, b)):
            if c[(min(u, v), max(u, v))] == 1:
                out.append((u, v, w))
    return np.array(out, np.int64).reshape(-1, 3)


def _snap(P, T, sd, tol):
    """join open edges of different mesh pieces lying side by side inside the splat: their vertices move to a
    shared position (so the raised cream does not split apart there)."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    from scipy.spatial import cKDTree
    n = len(P)
    e = np.vstack([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
    _, comp = connected_components(coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(n, n)), directed=False)
    oe = _open_edges(T)
    bv = np.unique(oe[:, :2]) if len(oe) else np.zeros(0, np.int64)
    bv = bv[sd[bv] > -0.5]
    if len(bv) < 2:
        return P, 0
    g = np.arange(n)
    def root(x):
        while g[x] != x:
            x = g[x]
        return x
    for a, b in cKDTree(P[bv]).query_pairs(tol):
        a, b = bv[a], bv[b]
        if comp[a] != comp[b]:
            ra, rb = root(a), root(b)
            if ra != rb:
                g[max(ra, rb)] = min(ra, rb)
    r = np.array([root(i) for i in range(n)])
    moved = int((r != np.arange(n)).sum())
    cnt = np.bincount(r, minlength=n).astype(float)
    M = np.stack([np.bincount(r, P[:, k], minlength=n) for k in range(3)], 1) / np.maximum(cnt, 1)[:, None]
    P = P.copy()
    grp = cnt[r] > 1
    P[grp] = M[r[grp]]
    return P, moved


def _join_skin(P, T, W, sd, tol):
    """vertices on open edges near another piece's open edge get the average skin weights of that
    neighbourhood (both sides), so the pieces stay together in animation; one ring inward is blended half way."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    from scipy.spatial import cKDTree
    n = len(P)
    e = np.vstack([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
    _, comp = connected_components(coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(n, n)), directed=False)
    oe = _open_edges(T)
    if not len(oe):
        return W, 0
    bv = np.unique(oe[:, :2])
    bv = bv[sd[bv] > -0.5]
    tree = cKDTree(P[bv])
    W2 = W.copy()
    hit = np.zeros(n, bool)
    for i, nb_ in enumerate(tree.query_ball_point(P[bv], tol)):
        v = bv[i]
        grp = [bv[j] for j in nb_]
        if any(comp[x] != comp[v] for x in grp):
            W2[v] = W[grp].mean(0)
            hit[v] = True
    nb = _neighbours(T, n)
    ring = [i for i in range(n) if not hit[i] and any(hit[q] for q in nb[i])]
    for i in ring:
        hn = [q for q in nb[i] if hit[q]]
        W2[i] = 0.5 * W[i] + 0.5 * W2[hn].mean(0)
    return W2, int(hit.sum())


def build(shell, mask, cream_lum, kind, allow=None, levels=None):
    """-> list of segment dicts (TV segment layout) carrying the 3D cream for this region ([] if none here)."""
    pos, uv, nv0 = shell['pos'], shell['uv'], shell['nv']
    tris = edgeidx.decode(shell['idx'], shell['ni'])
    n0 = shell['nrm'] / np.maximum(np.linalg.norm(shell['nrm'], axis=1), 1e-6)[:, None]
    M = region_mask(mask, kind)
    if not M.any():
        return []
    sdf = ndimage.gaussian_filter(signed_px(M), EDGE_BLUR, mode='wrap')
    res = M.shape[0]
    scale = px_scale(pos, uv, res)
    sd0 = sample(sdf, uv) * scale
    ok0 = np.ones(nv0) if allow is None else allow.astype(float)
    # shell triangles that reach the splat (generous: subdivision trims them)
    e = np.maximum.reduce([np.linalg.norm(pos[tris[:, i]] - pos[tris[:, (i + 1) % 3]], axis=1) for i in range(3)])
    near = sd0[tris].max(1) > -e
    if allow is not None:
        near &= ok0[tris].min(1) > 0.5
    if not near.any():
        return []
    # skin weights as dense per-palette-slot arrays (interpolated, then top 4)
    sk = np.frombuffer(shell['skin'][:8 * nv0], np.uint8).reshape(nv0, 4, 2).astype(float)
    npal = int(sk[:, :, 1].max()) + 1
    Wd = np.zeros((nv0, npal))
    for k in range(4):
        np.add.at(Wd, (np.arange(nv0), sk[:, k, 1].astype(int)), sk[:, k, 0])
    A = dict(pos=pos, n=n0, tan=shell['tan'].astype(float), uv=uv.astype(float), sc=scale, w=Wd, ok=ok0)
    T = tris[near]
    if levels is None:
        el = np.median(e[near])
        levels = int(np.clip(np.round(np.log2(max(el / (EDGE_TARGET[kind] * EDGE_SCALE), 1.0))), 0, MAX_LEVELS))
    LAST.setdefault('levels', []).append((kind, levels, round(float(np.median(e[near])), 2), int(near.sum())))
    for lv in range(levels):
        B, T2 = _subdivide(A, T)
        if len(np.unique(T2)) > 6600:        # (trimmed below; the rest is split into segments)
            break
        A, T = B, T2
    n = A['n'] / np.maximum(np.linalg.norm(A['n'], axis=1), 1e-6)[:, None]
    sd = sample(sdf, A['uv']) * A['sc']
    if kind in LIMIT:                             # stop above this ragged line (TV masks can reach the waist)
        bottom, amp = LIMIT[kind]
        x = A['pos'][:, 0]
        line = bottom + 0.35 * amp * np.sin(1.3 * x + 0.7) - amp * np.clip(np.sin(0.55 * x + 1.0), 0, 1) ** 4
        sd = np.minimum(sd, A['pos'][:, 2] - line)
    if allow is not None:
        sd = np.where(A['ok'] > 0.5, sd, np.minimum(sd, -1.0))
    sd = _gred(sd, _weld(A['pos']), 'max')          # seam copies must agree, or the cream cracks open along seams
    keep = sd[T].max(1) > 0
    T = T[keep]
    if not len(T):
        return []
    used = np.unique(T)
    remap = -np.ones(len(sd), np.int64)
    remap[used] = np.arange(len(used))
    T = remap[T]
    A = {k: v[used] for k, v in A.items()}
    n, sd = n[used], sd[used]
    # outline on the contour: every vertex outside the splat slides along its edges to where they cross sd = 0
    # (average of the crossings), so the edge follows the smooth outline instead of zig-zagging across triangles
    nb0 = _neighbours(T, len(sd))
    out_v = np.where(sd <= 0)[0]
    newA = {k: v.copy() for k, v in A.items()}
    on_edge = np.zeros(len(sd), bool)
    for v in out_v:
        ins = [j for j in nb0[v] if sd[j] > 0]
        if not ins:
            continue
        ins = np.array(ins)
        t = np.clip(sd[v] / (sd[v] - sd[ins]), 0, 0.9)
        for k, a in A.items():
            if a.ndim == 1:
                newA[k][v] = np.mean(a[v] + t * (a[ins] - a[v]))
            else:
                newA[k][v] = np.mean(a[v] + t[:, None] * (a[ins] - a[v]), 0)
        on_edge[v] = True
    gE = _weld(A['pos'])
    newA['pos'] = np.where(on_edge[:, None], _gred(newA['pos'], gE, 'mean'), newA['pos'])
    A = newA
    sd = np.where(on_edge, 0.0, sd)
    n = A['n'] / np.maximum(np.linalg.norm(A['n'], axis=1), 1e-6)[:, None]
    A['pos'], snapped = _snap(A['pos'], T, sd, SNAP)
    LAST.setdefault('snapped', []).append((kind, snapped))
    A['w'], joined = _join_skin(A['pos'], T, A['w'], sd, SKIN_JOIN)
    LAST.setdefault('skin_joined', []).append((kind, joined))
    lum = ndimage.gaussian_filter(cream_lum, LUMP_BLUR, mode='wrap')
    lum = (lum - lum.mean()) / max(lum.std(), 1e-6)
    g = _weld(A['pos'])
    hc = _gred(H_MAX[kind] * (1 + LUMP * np.clip(sample(lum, A['uv']), -2, 2) / 2), g, 'mean')
    h = np.where(sd > 0, hc * np.tanh(sd * SLOPE / hc), np.maximum(sd * SLOPE, -DIP))
    h = np.where(on_edge, -EDGE_SINK, h)
    # raise along smoothed normals (sharp creases would fold the cream over itself), then thin the cream wherever
    # a triangle still turns inside out
    nb = _neighbours(T, len(n))
    band = sd < EDGE_BAND
    for _ in range(EDGE_SMOOTH):                   # soft, even edge (no terraces)
        hm = np.array([h[list(q)].mean() if q else h[i] for i, q in enumerate(nb)])
        h = np.where(band & ~on_edge, 0.5 * h + 0.5 * hm, h)
    req = np.zeros(len(n))
    ns = _vertex_normals(A['pos'], T)
    ns[(ns * n).sum(1) < 0] *= -1
    ns = _gred(ns, g, 'mean')
    for _ in range(NORMAL_SMOOTH):
        ns = np.array([ns[list(q)].mean(0) if q else ns[i] for i, q in enumerate(nb)]) * 0.5 + ns * 0.5
        ns = _gred(ns, g, 'mean')
        ns /= np.maximum(np.linalg.norm(ns, axis=1), 1e-9)[:, None]
    if OCC.get(kind) is not None and len(OCC[kind]):
        from scipy.spatial import cKDTree
        Q = OCC[kind]
        tree = cKDTree(Q)
        for i, idx_ in enumerate(tree.query_ball_point(A['pos'], np.hypot(COVER_MAX, COVER_LAT))):
            if not idx_ or sd[i] <= 0:
                continue
            d = Q[idx_] - A['pos'][i]
            off = d @ ns[i]
            lat = np.linalg.norm(d - off[:, None] * ns[i], axis=1)
            m_ = (lat < COVER_LAT) & (off > 0) & (off < COVER_MAX)
            if m_.any():
                req[i] = off[m_].max() + COVER_MARGIN
        for _ in range(3):                         # spread a little so a feature is covered by a smooth mound
            req = np.maximum(req, np.array([req[list(q)].max() * 0.85 if q else 0 for q in nb]))
        req = _gred(req, g, 'max')
        ramp = np.clip(sd / COVER_SD, 0, 1)        # full cover inside, none at the splat edge
        h = np.maximum(h, req * ramp)
        LAST.setdefault('cover', []).append((kind, int((req * ramp > 0).sum()), round(float(req.max()), 2)))
    # fill grooves (V-neck step, gaps between glasses and afro): the cream top may not dip below a cone hung
    # from the neighbouring cream top
    from scipy.spatial import cKDTree
    inn = np.where(sd > 0)[0]
    ramp = np.clip(sd / COVER_SD, 0, 1)
    h0 = h.copy()
    top = A['pos'] + ns * h[:, None]
    tree = cKDTree(top[inn])
    need = h.copy()
    for i, nb_ in zip(inn, tree.query_ball_point(A['pos'][inn], FILL_R[kind] + 4.0)):
        if not nb_:
            continue
        d = top[inn[nb_]] - A['pos'][i]
        off = d @ ns[i]
        lat = np.linalg.norm(d - off[:, None] * ns[i], axis=1)
        ok_ = lat < FILL_R[kind]
        if ok_.any():
            need[i] = max(need[i], (off[ok_] - FILL_K[kind] * lat[ok_]).max())
    dh = np.clip(need - h, 0, FILL_MAX[kind]) * ramp
    dh = _gred(dh, g, 'max')
    for _ in range(FILL_SMOOTH):                   # a smooth swell, not per-vertex spikes
        dh = np.maximum(dh * 0.5, 0.5 * dh + 0.5 * np.array([dh[list(q)].mean() if q else dh[i] for i, q in enumerate(nb)]))
        dh = _gred(dh, g, 'mean')
    dh *= ramp
    h = h + dh
    LAST.setdefault('fill', []).append((kind, int((h > h0 + 0.05).sum()), round(float((h - h0).max()), 2)))
    base_fn = np.cross(A['pos'][T[:, 1]] - A['pos'][T[:, 0]], A['pos'][T[:, 2]] - A['pos'][T[:, 0]])
    for _ in range(30):
        P = A['pos'] + ns * h[:, None]
        fn = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
        bad = (fn * base_fn).sum(1) <= 0
        if not bad.any():
            break
        v = np.unique(T[bad])
        h[v] *= 0.8
        h = _gred(h, g, 'min')
    LAST.setdefault('folds_left', []).append(int(bad.sum()))
    N = _vertex_normals(P, T)
    flip = (N * n).sum(1) < 0                    # keep the shell's outward side
    N[flip] *= -1
    N = _gred(N, g, 'mean')
    N /= np.maximum(np.linalg.norm(N, axis=1), 1e-9)[:, None]
    tg = A['tan'] - (A['tan'] * N).sum(1)[:, None] * N
    tg /= np.maximum(np.linalg.norm(tg, axis=1), 1e-6)[:, None]
    # walls under the open edges that lie inside the splat: whatever gap is left between separate shell pieces
    # shows cream, not the body through a crack
    oe = _open_edges(T)
    if len(oe):
        oe = oe[(sd[oe[:, 0]] > 0.05) & (sd[oe[:, 1]] > 0.05)]
    if len(oe):
        vs = np.unique(oe[:, :2])
        low = -np.ones(len(P), np.int64)
        low[vs] = len(P) + np.arange(len(vs))
        Pl = A['pos'][vs] - ns[vs] * SKIRT
        wall = []
        for u, v, w in oe:
            t1, t2 = (v, u, low[u]), (v, low[u], low[v])
            # face the wall away from the cream it hangs under
            fn = np.cross(np.r_[P, Pl][t1[1]] - np.r_[P, Pl][t1[0]], np.r_[P, Pl][t1[2]] - np.r_[P, Pl][t1[0]])
            if fn @ (P[w] - P[u]) > 0:
                t1, t2 = (u, v, low[u]), (low[u], v, low[v])
            wall += [t1, t2]
        Pall = np.r_[P, Pl]
        Nw = np.zeros((len(vs), 3))
        wall = np.array(wall, np.int64)
        fn = np.cross(Pall[wall[:, 1]] - Pall[wall[:, 0]], Pall[wall[:, 2]] - Pall[wall[:, 0]])
        for k in range(3):
            sel = wall[:, k] >= len(P)
            np.add.at(Nw, wall[sel, k] - len(P), fn[sel])
        Nw /= np.maximum(np.linalg.norm(Nw, axis=1), 1e-9)[:, None]
        A = {k: np.concatenate([v_, v_[vs]]) for k, v_ in A.items()}
        A['pos'][len(P):] = Pl
        tg = np.r_[tg, tg[vs]]
        N = np.r_[N, Nw]
        sd = np.r_[sd, sd[vs]]
        h = np.r_[h, np.zeros(len(vs))]
        n = np.r_[n, n[vs]]
        P = Pall
        T = np.r_[T, wall]
        LAST.setdefault('skirts', []).append((kind, len(oe)))
    LAST.setdefault('runs', []).append(dict(kind=kind, nv=len(P), ntri=len(T), sd=sd, h=h, pos=P, tris=T,
                                            base=A['pos'], n=n, vis=sd > 0))
    # one Edge segment holds about MAX_NV vertices: split big pieces (triangles by centroid, along the long axis)
    parts = [np.arange(len(T))]

    def over(p_):
        return max(len(np.unique(T[p_])) / MAX_NV, 3 * len(p_) / MAX_NI)

    while any(over(p_) > 1 for p_ in parts):
        k_ = max(range(len(parts)), key=lambda i_: over(parts[i_]))
        p_ = parts.pop(k_)
        n_ = max(2, int(np.ceil(over(p_))))
        C = P[T[p_]].mean(1)
        ax = int(np.argmax(np.ptp(C, axis=0)))
        o_ = np.argsort(C[:, ax])
        parts += [p_[q_] for q_ in np.array_split(o_, n_)]
    return [_segment(shell, P[...], N, tg, A, T[p_]) for p_ in parts]


def _segment(shell, P, N, tg, A, T):
    T, used = edgeidx.optimize(T)              # strip order + first-use numbering: compact like QW's own data
    idx, idx_sizes = edgeidx.encode(T)
    P, N, tg = P[used], N[used], tg[used]
    A = {k: v[used] for k, v in A.items()}
    nv = len(P)
    # skin: top 4 palette slots, weights summing to 255
    W = A['w']
    top = np.argsort(-W, axis=1)[:, :4]
    tw = np.take_along_axis(W, top, 1)
    q = np.floor(tw / np.maximum(tw.sum(1, keepdims=True), 1e-9) * 255).astype(int)
    q[:, 0] += 255 - q.sum(1)
    skin = np.zeros((nv, 4, 2), np.uint8)
    skin[:, :, 0] = q
    skin[:, :, 1] = np.where(q > 0, top, 0)
    blob = skin.tobytes()
    blob += b'\0' * ((-len(blob)) % 16)
    seg = dict(shell)
    seg.update(nv=nv, ni=3 * len(T), pos=P, nrm=N.astype(shell['nrm'].dtype), tan=tg.astype(shell['tan'].dtype),
               uv=A['uv'].astype(shell['uv'].dtype), idx=idx, idx_sizes=idx_sizes, skin=blob,
               skin_sizes=struct.pack('>HH', len(blob), 0), io44=49152)
    return seg
