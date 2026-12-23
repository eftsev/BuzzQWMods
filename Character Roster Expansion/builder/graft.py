"""Bomb soot overlay for imported characters (QW characters have a soot/gunge "shell" mesh; UMQ ones don't).

QW's shell = copies of body surfaces pushed out 0.1-0.5 units, drawn with the overlay material
(+0xC name 0x6b4a5e9b; shaders 3d5dc393 + 6d44940c; one mask texture), animated by AN.SOOT_CHEST_1/2.
Here: copy chosen segments of the character's own mesh (whole payload span, pointers shifted), push the
copy's positions out along an estimated normal, draw it with Gran's overlay material.

Edge segment table (QW .emo): header (nseg, 0x10, ?, payload end), records of 0x80 at +0x10.
Record pointer fields are relative to the segment table start: +10 +18 +1C +40 +50 +54 +6C +70.
+18 = positions (float3 x nv, model space, z up). +40 = skin weights (8 bytes/vertex: 4 x (weight, matrix)).
+34 u16x2 skin matrix byte offsets, +38 u16x2 sizes (/0x30 = joint ranges). +4C = blend-shape count,
+54 -> table of that many segment-relative pointers (0 = none).
"""
import math
import struct
import zlib

import emo_convert as E
import es01
import fk

U16 = lambda d, o: struct.unpack('>H', d[o:o + 2])[0]
U32 = lambda d, o: struct.unpack('>I', d[o:o + 4])[0]
PTRS = (0x10, 0x18, 0x1C, 0x40, 0x50, 0x54, 0x6C, 0x70)
OVERLAY_NAME = 0x6b4a5e9b
SHADERS = (0x3d5dc393, 0x6d44940c)
COMMON = {0x707238a6, 0xfe3ee897}           # eyes / teeth: never sooted


def h(name):
    return (~zlib.crc32(name.upper().encode())) & 0xFFFFFFFF


def align(n, a):
    return (n + a - 1) & ~(a - 1)


def put32(b, o, v):
    b[o:o + 4] = struct.pack('>I', v & 0xFFFFFFFF)


# ------------------------------------------------------------------ table files (.ema / .esh)
def blocks(d):
    n = U16(d, 4)
    offs = [U32(d, 0x18 + 4 * i) for i in range(n)] + [len(d)]
    return [d[offs[i]:offs[i + 1]] for i in range(n)]


def write_table(hdr18, bl):
    out = bytearray(hdr18)
    struct.pack_into('>H', out, 4, len(bl))
    out += b'\0' * (4 * len(bl))
    out += b'\0' * (align(len(out), 16) - len(out))
    for i, b in enumerate(bl):
        put32(out, 0x18 + 4 * i, len(out))
        b = bytes(b)
        out += b + b'\0' * (align(len(b), 16) - len(b))
    return bytes(out)


def add_blocks(d, extra):
    have = {U32(b, 4) for b in blocks(d)}
    bl = blocks(d) + [b for b in extra if U32(b, 4) not in have]
    return write_table(d[:0x18], bl)


# ------------------------------------------------------------------ geometry
def _seg_info(m):
    L = E.qw_layout(m)
    sb = L['seg']
    n = L['nseg']
    assert U32(m, sb) == n and U32(m, sb + 4) == 0x10, m[sb:sb + 16].hex()
    total = U32(m, sb + 0xC)
    recs = [bytearray(m[sb + 0x10 + 0x80 * i:sb + 0x90 + 0x80 * i]) for i in range(n)]
    starts = [U32(r, 0x10) for r in recs]
    assert starts == sorted(starts)
    ends = starts[1:] + [total]
    for r, s, e in zip(recs, starts, ends):
        for f in PTRS:
            v = U32(r, f)
            assert v == 0 or s <= v < e, ('pointer outside its span', hex(f), hex(v), hex(s), hex(e))
    return L, sb, recs, starts, ends, total


def _shift_record(buf, r, rec_at_payload, shift):
    """Shift the pointer fields of record r by shift; rec_at_payload(rel) -> absolute index into buf of a
    segment-relative offset (for the blend-shape table, which lives in the payload)."""
    nb = U32(r, 0x4C)
    tab = U32(r, 0x54)
    for f in PTRS:
        v = U32(r, f)
        if v:
            put32(r, f, v + shift)
    if nb and tab:
        at = rec_at_payload(tab + shift)
        for k in range(nb):
            v = U32(buf, at + 4 * k)
            if v:
                put32(buf, at + 4 * k, v + shift)


def reloc_list(seg_bytes, nrec):
    """Relocation list of a segment table (bytes from the table start): seg-relative locations of every
    pointer word, as the QW tools write it (header +4, +0xC; per record its pointer fields in order, the
    blend-shape table entries right after +0x54)."""
    out = [0x4, 0xC]
    for i in range(nrec):
        r = 0x10 + 0x80 * i
        for f in PTRS:
            if U32(seg_bytes, r + f):
                out.append(r + f)
                if f == 0x54:
                    nb = U32(seg_bytes, r + 0x4C)
                    t = U32(seg_bytes, r + 0x54)
                    out += [t + 4 * k for k in range(nb) if U32(seg_bytes, t + 4 * k)]
    return out


def _joints_of(r):
    offs = struct.unpack('>HH', bytes(r[0x34:0x38]))
    sizes = struct.unpack('>HH', bytes(r[0x38:0x3C]))
    js = []
    for o, s in zip(offs, sizes):
        js += list(range(o // 0x30, (o + s) // 0x30))
    return js


def _inflate(buf, base, r, S, BW, amount, head=frozenset(), guard=None, head_amt=0.35, head_c=None, head_in=0.6,
             seam=None):
    """Push positions of the record's vertices out from their main bone by `amount`."""
    nv = U16(r, 8)
    p0 = base + U32(r, 0x18)
    w0 = base + U32(r, 0x40)
    js = _joints_of(r)
    kids = {}
    for j, p in enumerate(S['parent']):
        if p is not None:
            kids.setdefault(p, []).append(j)
    moved = 0
    pend = []
    hn = _head_normals(buf, p0, nv, head_c) if head_c is not None else None
    for k in range(nv):
        pos = struct.unpack('>3f', bytes(buf[p0 + 12 * k:p0 + 12 * k + 12]))
        wb = bytes(buf[w0 + 8 * k:w0 + 8 * k + 8])
        best = max(range(4), key=lambda i: wb[2 * i])
        li = wb[2 * best + 1]
        if li >= len(js):
            continue
        j = js[li]
        a = BW[j].t
        if hn is not None and j in head:            # head: along the surface normal, never collapsed
            amt = head_amt                      # always in front: the paint alone hides eyes / mouth
            new = [pos[i] + amt * hn[k][i] for i in range(3)]
            _put(buf, p0, k, pos, new, seam)
            moved += 1
            continue
        if guard is not None and guard.near(pos):   # next to an eye / tooth: collapsed inside the bone
            _put(buf, p0, k, pos, a, seam)
            moved += 1
            continue
        if False:
            v = [pos[i] - head_c[i] for i in range(3)]
            vl = math.sqrt(sum(x * x for x in v)) or 1.0
            new = [pos[i] + head_amt * v[i] / vl for i in range(3)]
            _put(buf, p0, k, pos, new, seam)
            moved += 1
            continue
        if kids.get(j):
            b = tuple(sum(BW[c].t[i] for c in kids[j]) / len(kids[j]) for i in range(3))
        elif S['parent'][j] is not None:
            b = tuple(2 * a[i] - BW[S['parent'][j]].t[i] for i in range(3))
        else:
            b = (a[0], a[1], a[2] + 1)
        ax = [b[i] - a[i] for i in range(3)]
        L = math.sqrt(sum(x * x for x in ax)) or 1.0
        ax = [x / L for x in ax]
        v = [pos[i] - a[i] for i in range(3)]
        t = sum(v[i] * ax[i] for i in range(3))
        nrm = [v[i] - t * ax[i] for i in range(3)]
        nl = math.sqrt(sum(x * x for x in nrm))
        if nl < 1e-3:
            nrm = v
            nl = math.sqrt(sum(x * x for x in nrm))
            if nl < 1e-3:
                continue
        if j in head:
            amt = head_amt
        else:
            amt = amount(pos) if callable(amount) else amount
        if BODY_NORMALS:
            pend.append((k, pos, amt, [x / nl for x in nrm]))
            continue
        new = [pos[i] + amt * nrm[i] / nl for i in range(3)]
        _put(buf, p0, k, pos, new, seam)
        moved += 1
    if pend:
        ref = [None] * nv
        for k, pos, amt, d in pend:
            ref[k] = d
        for k in range(nv):
            if ref[k] is None:
                ref[k] = (0.0, 0.0, 1.0)
        sn = _surface_normals(buf, p0, nv, ref)
        for k, pos, amt, d in pend:
            new = [pos[i] + amt * sn[k][i] for i in range(3)]
            _put(buf, p0, k, pos, new, seam)
            moved += 1
    return moved


def _put(buf, p0, k, pos, new, seam):
    """Write a moved vertex. Vertices at the same spot (seams between pieces, head/neck) all get the move of the
    first one, so the shell has no cracks."""
    if seam is not None:
        key = (round(pos[0], 3), round(pos[1], 3), round(pos[2], 3))
        d = seam.get(key)
        if d is None:
            seam[key] = (new[0] - pos[0], new[1] - pos[1], new[2] - pos[2])
        else:
            new = (pos[0] + d[0], pos[1] + d[1], pos[2] + d[2])
    buf[p0 + 12 * k:p0 + 12 * k + 12] = struct.pack('>3f', *new)


def _head_normals(buf, p0, nv, c, radius=2.0, min_n=6):
    """Outward surface normals from the local point cloud (PCA over neighbours), oriented away from the skull
    centre c; the radial direction where the neighbourhood is too thin."""
    import numpy as np
    P = np.array([struct.unpack('>3f', bytes(buf[p0 + 12 * k:p0 + 12 * k + 12])) for k in range(nv)], np.float64)
    C = np.asarray(c, np.float64)
    rad = P - C
    rad /= np.maximum(np.linalg.norm(rad, axis=1, keepdims=True), 1e-6)
    out = rad.copy()
    D2 = ((P[:, None, :] - P[None, :, :]) ** 2).sum(-1)
    for k in range(nv):
        idx = np.nonzero(D2[k] < radius * radius)[0]
        if len(idx) < min_n:
            idx = np.argsort(D2[k])[:min_n]
        Q = P[idx] - P[idx].mean(0)
        w, V = np.linalg.eigh(Q.T @ Q)
        n = V[:, 0]
        if n @ rad[k] < 0:
            n = -n
        if n @ rad[k] < 0.2:                 # unreliable (thin strip / edge): lean on the radial direction
            n = n + rad[k]
        out[k] = n / max(np.linalg.norm(n), 1e-6)
    return [tuple(v) for v in out]


def _surface_normals(buf, p0, nv, ref, radius=2.0, min_n=6):
    """PCA surface normals, each flipped to agree with ref[k] (rough outward direction)."""
    import numpy as np
    P = np.array([struct.unpack('>3f', bytes(buf[p0 + 12 * k:p0 + 12 * k + 12])) for k in range(nv)], np.float64)
    R = np.array(ref, np.float64)
    R /= np.maximum(np.linalg.norm(R, axis=1, keepdims=True), 1e-6)
    out = R.copy()
    D2 = ((P[:, None, :] - P[None, :, :]) ** 2).sum(-1)
    for k in range(nv):
        idx = np.nonzero(D2[k] < radius * radius)[0]
        if len(idx) < min_n:
            idx = np.argsort(D2[k])[:min_n]
        Q = P[idx] - P[idx].mean(0)
        w, V = np.linalg.eigh(Q.T @ Q)
        n = V[:, 0]
        if n @ R[k] < 0:
            n = -n
        out[k] = n / max(np.linalg.norm(n), 1e-6)
    return [tuple(v) for v in out]


def _noise(p, cell=7.0):
    """Smooth deterministic value noise in [-1, 1]."""
    def rnd(i, j, k):
        x = (i * 73856093) ^ (j * 19349663) ^ (k * 83492791)
        x = (x ^ (x >> 13)) * 1274126177 & 0xFFFFFFFF
        return ((x >> 8) & 0xFFFF) / 32767.5 - 1.0
    f = [c / cell for c in p]
    b = [math.floor(c) for c in f]
    t = [c - bb for c, bb in zip(f, b)]
    t = [x * x * (3 - 2 * x) for x in t]
    out = 0.0
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                w = (t[0] if dx else 1 - t[0]) * (t[1] if dy else 1 - t[1]) * (t[2] if dz else 1 - t[2])
                out += w * rnd(b[0] + dx, b[1] + dy, b[2] + dz)
    return out


def torso_amount(m, out_amt=0.3, in_amt=-1.5, radius=0.55, jitter=0.25):
    """Soot shell only around the torso: vertices near the pelvis-chest axis stay pushed out (visible),
    the rest sink under the surface (hidden); ragged border from 3D noise."""
    import clear
    S = es01.parse(m)
    BW = fk.world(S['parent'], [fk.X(p[0:4], p[4:7]) for p in S['pose']])
    pel, chest = clear.spine(S)
    a, b = BW[pel].t, BW[chest].t
    L = math.dist(a, b)
    ab = [(b[i] - a[i]) / L for i in range(3)]
    R = radius * L
    lo, hi = -0.2 * L, 1.25 * L

    def f(p):
        t = sum((p[i] - a[i]) * ab[i] for i in range(3))
        tc = max(lo, min(hi, t))
        c = [a[i] + ab[i] * tc for i in range(3)]
        d = math.dist(p, c) + max(0.0, t - hi, lo - t) * 1.5
        return out_amt if d < R * (1 + jitter * _noise((abs(p[0]), p[1], p[2]))) else in_amt
    f.info = dict(R=round(R, 1), axis_len=round(L, 1))
    return f


def _main_joints(m, sb, r):
    """Dominant joint of every vertex of record r (in file m, segment table at sb)."""
    nv = U16(r, 8)
    w0 = sb + U32(r, 0x40)
    js = _joints_of(r)
    out = []
    for k in range(nv):
        wb = m[w0 + 8 * k:w0 + 8 * k + 8]
        best = max(range(4), key=lambda i: wb[2 * i])
        li = wb[2 * best + 1]
        out.append(js[li] if li < len(js) else None)
    return out


class Guard:
    """Points to keep the soot shell away from (eye and teeth vertices), in a hash grid."""
    def __init__(self, pts, radius):
        self.r = radius
        self.g = {}
        for p in pts:
            self.g.setdefault(tuple(int(math.floor(c / radius)) for c in p), []).append(p)
        self.n = len(pts)

    def near(self, p):
        c = [int(math.floor(x / self.r)) for x in p]
        r2 = self.r * self.r
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    for q in self.g.get((c[0] + dx, c[1] + dy, c[2] + dz), ()):
                        if (p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 + (p[2] - q[2]) ** 2 < r2:
                            return True
        return False


def common_points(m, mat_names):
    """Bind-pose positions of every vertex of the eye / teeth pieces."""
    L, sb, recs, starts, ends, total = _seg_info(m)
    segmat = [U32(m, L['segmat'] + 4 * i) for i in range(len(recs))]
    pts = []
    for i, r in enumerate(recs):
        if mat_names[segmat[i]] in COMMON:
            p0 = sb + U32(r, 0x18)
            for k in range(U16(r, 8)):
                pts.append(struct.unpack('>3f', m[p0 + 12 * k:p0 + 12 * k + 12]))
    return pts


FACE_SKIN = 0xb85dbbf5        # face skin material (renamed so the face soot animation finds it)


class FaceGuard:
    """Where the soot shell must stay hidden: around the eye pieces (eyeballs, irises, lids, lashes) and on
    head vertices with other head surface clearly further out in the same direction from the skull centre
    (inside of the mouth, teeth, eye sockets)."""
    def __init__(self, eye_pts, skin_pts, centre, eye_r=1.0, ang=7.0, depth=2.5):
        self.eyes = Guard(eye_pts, eye_r) if eye_pts else None
        self.c, self.depth = centre, depth
        self.cos = math.cos(math.radians(ang))
        self.step = math.radians(ang)
        self.bins = {}
        for p in skin_pts:
            d, r = self._dir(p)
            self.bins.setdefault(self._key(d), []).append((d, r))
        self.n = len(eye_pts)

    def _dir(self, p):
        v = [p[i] - self.c[i] for i in range(3)]
        r = math.sqrt(sum(x * x for x in v)) or 1e-6
        return [x / r for x in v], r

    def _key(self, d):
        th = math.acos(max(-1.0, min(1.0, d[2])))
        ph = math.atan2(d[1], d[0]) % (2 * math.pi)
        return int(th // self.step), int(ph // self.step)

    def recessed(self, p):
        d, r = self._dir(p)
        kt, kp = self._key(d)
        n = int(math.ceil(2 * math.pi / self.step))
        for dt in (-1, 0, 1):
            for dp in (-1, 0, 1):
                for e, rr in self.bins.get((kt + dt, (kp + dp) % n), ()):
                    if rr - r > self.depth and e[0] * d[0] + e[1] * d[1] + e[2] * d[2] > self.cos:
                        return True
        return False

    def near(self, p):
        if self.eyes is not None and self.eyes.near(p):
            return True
        v = [p[i] - self.c[i] for i in range(3)]
        return math.sqrt(sum(x * x for x in v)) < self.reach and self.recessed(p)


def face_parts(m, mat_names, head, S, BW):
    """(eye piece indices, FaceGuard). Eye pieces: almost all head-weighted and wholly in front of the head
    joint. Material names don't tell (UMQ reuses the QW 'common' names for body/head pieces)."""
    L, sb, recs, *_ = _seg_info(m)
    segmat = [U32(m, L['segmat'] + 4 * i) for i in range(len(recs))]
    hroot = min(head, key=lambda j: sum(1 for _ in _ancestors(S, j)))
    hy = BW[hroot].t[1]
    eyes, eye_pts, skin, anyhead = [], [], [], []
    for i, r in enumerate(recs):
        mj = _main_joints(m, sb, r)
        nv = U16(r, 8)
        p0 = sb + U32(r, 0x18)
        P = [struct.unpack('>3f', m[p0 + 12 * k:p0 + 12 * k + 12]) for k in range(nv)]
        share = sum(1 for j in mj if j in head) / max(1, nv)
        if share > 0.8 and min(p[1] for p in P) > hy and max(p[2] for p in P) - min(p[2] for p in P) < 9.0:
            if _is_eyeball(P):                 # the white + pupil only (lids, lashes, brows get soot)
                eyes.append(i)
                eye_pts += P
        elif share > 0.3 and (mat_names is None or mat_names[segmat[i]] == FACE_SKIN):
            skin += [p for p, j in zip(P, mj) if j in head]
        anyhead += [p for p, j in zip(P, mj) if j in head]
    if not skin:            # no face skin (e.g. Robbie's metal box head): measure the whole head
        skin = anyhead
    lo = [min(p[i] for p in skin) for i in range(3)]
    hi = [max(p[i] for p in skin) for i in range(3)]
    centre = [(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, (lo[2] + hi[2]) / 2]
    g = FaceGuard(eye_pts, skin, centre)
    g.hy = hy
    g.reach = 0.5 * max(hi[i] - lo[i] for i in range(3)) + 2
    return eyes, g


def _is_eyeball(P, max_res=0.045, max_r=4.5):
    """Both halves (left/right eye) lie on a small sphere: eyeball / iris pieces, not lids or brows."""
    import numpy as np
    A = np.array(P, np.float64)
    for side in (A[A[:, 0] < 0], A[A[:, 0] >= 0]):
        if len(side) < 8:
            return False
        M = np.c_[2 * side, np.ones(len(side))]
        x, *_ = np.linalg.lstsq(M, (side ** 2).sum(1), rcond=None)
        c = x[:3]
        r = math.sqrt(max(1e-9, x[3] + c @ c))
        d = np.linalg.norm(side - c, axis=1)
        if r > max_r or np.std(d) / r > max_res:
            return False
    return True


def _ancestors(S, j):
    while S['parent'][j] is not None:
        j = S['parent'][j]
        yield j


BODY_NORMALS = False            # True: body shell moves along the surface normal (flat boxes, e.g. Robbie)
HEAD_AMT = 0.35                 # head shell distance along the surface normal (set per character by graft_install)
PIE_LAYERS = {0x707238a6, 0xfe3ee897}   # UMQ cream-pie splat shells (face, chest): never sooted


def add_overlay(m, mat_id, mat_names, amount=0.3, max_total=32, head=frozenset(), guard_r=3.0, uv_hook=None,
                plan=None, skip=frozenset()):
    """m: QW .emo. mat_names: emo material index -> ema +0xC name. Returns (new emo, report)."""
    L, sb, recs, starts, ends, total = _seg_info(m)
    n = len(recs)
    ids = [U32(m, L['mats'] + 8 * i + 4) for i in range(L['nmat'])]
    assert mat_id not in ids
    segmat = [U32(m, L['segmat'] + 4 * i) for i in range(n)]
    if head:                                   # imported (UMQ) model: find eyes / teeth by shape
        S0 = es01.parse(m)
        BW0 = fk.world(S0['parent'], [fk.X(p[0:4], p[4:7]) for p in S0['pose']])
        eyes, guard = face_parts(m, mat_names, head, S0, BW0)
        dup = [i for i in range(n) if i not in eyes and mat_names[segmat[i]] != OVERLAY_NAME
               and mat_names[segmat[i]] not in PIE_LAYERS and i not in skip]
    else:
        dup = [i for i in range(n) if mat_names[segmat[i]] not in COMMON and mat_names[segmat[i]] != OVERLAY_NAME]
        eyes, guard = [], (Guard(common_points(m, mat_names), guard_r) if guard_r else None)
    if plan is not None and 'useful' in plan:  # pieces that would be entirely tucked away: not worth a slot
        dup = [i for i in dup if plan['useful'](i) > 0.02]
    if n + len(dup) > max_total:               # keep the biggest pieces (no vanilla model has > 23 segments)
        keep = sorted(dup, key=lambda i: -U16(recs[i], 8))[:max(0, max_total - n)]
        dup = sorted(keep)
    if plan is not None:
        plan['eyes'], plan['guard'] = eyes, guard
        plan['prepare'](dup)
    K = len(dup)
    # material list stays sorted by id
    new_ids = sorted(ids + [mat_id])
    remap = {i: new_ids.index(x) for i, x in enumerate(ids)}
    new_mat = new_ids.index(mat_id)
    N = n + K
    sb_new = sb
    if L['segmat'] + 4 * N > sb:                  # move the whole (position independent) table forward
        sb_new = sb + align(L['segmat'] + 4 * N - sb, 0x800)
    assert L['mats'] + 8 * len(new_ids) <= L['matrix'], 'no room for the material list'
    P0 = starts[0]
    new_rend = 0x10 + 0x80 * N
    D = align(max(0, new_rend - P0), 0x800)
    # payload: old (shifted by D), then the copies
    pay = bytearray(m[sb + P0:sb + total])           # index = rel - P0 (old)
    base_old = -P0                                    # buf index of rel offset x (old layout) = x - P0
    new_recs = []
    for i in range(n):
        r = bytearray(recs[i])
        _shift_record(pay, r, lambda rel: rel - D - P0, D)
        new_recs.append(r)
    S = es01.parse(m)
    BW = fk.world(S['parent'], [fk.X(p[0:4], p[4:7]) for p in S['pose']])
    moved = 0
    seam = {}
    for i in dup:
        at = align(P0 + len(pay), 0x80)              # new rel position (in old-rel coordinates, before +D)
        pay += b'\0' * (at - (P0 + len(pay)))
        span = m[sb + starts[i]:sb + ends[i]]
        shift = at - starts[i]
        pay += span
        r = bytearray(recs[i])
        _shift_record(pay, r, lambda rel: rel - D - P0, shift + D)
        moved += _inflate(pay, -P0 - D, r, S, BW, amount, head, guard, head_amt=HEAD_AMT,
                          head_c=getattr(guard, 'c', None) if head else None, seam=seam)
        if uv_hook:
            uv_hook(pay, -P0 - D, r, i)
        new_recs.append(r)
    pay += b'\0' * (align(P0 + len(pay), 0x80) - (P0 + len(pay)))
    list_at = P0 + D + len(pay)                       # relocation list follows the payload (0x80 aligned)
    # rebuild the file from the segment table on
    out = bytearray(m[:sb]) + bytearray(sb_new - sb)
    # material list + count
    for k, x in enumerate(new_ids):
        out[L['mats'] + 8 * k:L['mats'] + 8 * k + 8] = struct.pack('>II', 0, x)
    nm_at = L['mesh'] + 8
    out[nm_at + 1:nm_at + 4] = len(new_ids).to_bytes(3, 'big')
    # segment -> material
    for k in range(N):
        v = remap[segmat[k]] if k < n else new_mat
        put32(out, L['segmat'] + 4 * k, v)
    # segment table
    seg = bytearray(struct.pack('>IIII', N, 0x10, 0, list_at))
    for r in new_recs:
        seg += r
    seg += b'\0' * (P0 + D - len(seg))
    seg += pay
    assert len(seg) == list_at
    rel = reloc_list(seg, N)
    put32(seg, 8, len(rel))
    seg += b''.join(struct.pack('>I', x) for x in rel)
    out += seg
    # skeleton + inverse binds: keep their offset mod 0x800
    es_old, inv_old = L['es'], L['inv']
    es_new = align(len(out), 0x10)
    assert es_old % 0x10 == 0
    while es_new % 0x800 != es_old % 0x800:
        es_new += 0x10
    out += b'\0' * (es_new - len(out))
    out += m[es_old:L['end']]
    S_at = L['S']
    put32(out, S_at + 8, N)
    put32(out, S_at + 0xC, sb_new - S_at)
    put32(out, S_at + 0x10, es_new - S_at)
    put32(out, S_at + 0x14, es_new + (inv_old - es_old) - S_at)
    # node block
    node_old = U32(m, 0x34)
    node_new = align(len(out), 0x80)
    out += b'\0' * (node_new - len(out))
    out += m[node_old:]
    put32(out, 0x34, node_new)
    return bytes(out), dict(segments=n, copies=K, copied=dup, eyes=eyes, verts_moved=moved, shift=hex(D), relocs=(U32(m, sb + 8), len(rel)), size=(len(m), len(out)))


def check(m):
    L, sb, recs, starts, ends, total = _seg_info(m)
    X = U32(m, sb + 8)
    assert [U32(m, sb + total + 4 * k) for k in range(X)] == reloc_list(m[sb:], len(recs)), 'relocation list'
    assert sb + total + 4 * X <= L['es'], 'relocation list overlaps the skeleton'
    E.check_qw(m)
    es01.parse(m)
    return dict(nseg=L['nseg'], nmat=L['nmat'])
