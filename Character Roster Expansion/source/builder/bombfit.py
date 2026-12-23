"""Give an imported character a donor QW character's bomb animations, fitted to its own skeleton,
and rebuild the bomb prop clips so the bomb sits in the new character's hands.

body_clip(donor_clip, SD, ST) -> clip bytes for the target skeleton
prop_clips(...) -> {suffix: prop clip bytes}
"""
import math
import struct

import edgeclip as EC
import fk
import rig

BOMB = ('INTRO', 'HOLD', 'HOLD_ALTER', 'CATCH', 'THROW', 'EXPLODE', 'OUTRO')
PROP = {'INTRO': 'BOMBINTRO', 'HOLD': 'BOMBHOLD', 'HOLD_ALTER': 'BOMBHOLDALTER', 'CATCH': 'BOMBCATCH',
        'THROW': 'BOMBTHROW', 'OUTRO': 'BOMBOUTRO'}


def joint_map(SD, ST):
    ti = {h: i for i, h in enumerate(ST['names'])}
    return {i: ti[h] for i, h in enumerate(SD['names']) if h in ti}


def body_clip(c, SD, ST, height_ratio=1.0):
    d = EC.decode(c)
    jm = joint_map(SD, ST)
    bD, bT = rig.bind_of(SD), rig.bind_of(ST)
    same_users = SD['user'] == ST['user']
    um = None if same_users else {i: ST['user'].index(u) for i, u in enumerate(SD['user']) if u in ST['user']}

    def conv(kind, jd, raw):
        jt = jm[jd]
        if kind == 'R':
            q = EC.quat48(raw)
            delta = fk.qmul(fk.qconj(bD[jd][0]), q)           # rotation relative to the donor's bind
            return EC.enc48(fk.qmul(bT[jt][0], delta))
        if kind == 'T':
            t = struct.unpack('>3f', raw)
            k = height_ratio if SD['parent'][jd] is None or jd == 0 else 1.0
            return struct.pack('>3f', *[bT[jt][1][i] + (t[i] - bD[jd][1][i]) * k for i in range(3)])
        if kind == 'S':
            s = struct.unpack('>3f', raw)
            return struct.pack('>3f', *[bT[jt][2][i] * (s[i] / bD[jd][2][i] if bD[jd][2][i] else 1) for i in range(3)])
        return raw

    out = dict(d)
    out['nj'] = ST['nj']
    lists, const, anim = {}, {}, {}
    for kind in ('cR', 'cT', 'cS', 'aR', 'aT', 'aS'):
        src = d['const'][kind] if kind[0] == 'c' else d['anim'][kind]
        rows = []
        for jd, item in zip(d['lists'][kind], src):
            if jd not in jm:
                continue
            if kind[0] == 'c':
                rows.append((jm[jd], conv(kind[1], jd, item)))
            else:
                rows.append((jm[jd], [EC.Key(k.frame, conv(kind[1], jd, k.raw)) for k in item]))
        rows.sort(key=lambda r: r[0])
        lists[kind] = [r[0] for r in rows]
        (const if kind[0] == 'c' else anim)[kind] = [r[1] for r in rows]
    for kind in ('cU', 'aU'):
        src = d['const'][kind] if kind == 'cU' else d['anim'][kind]
        rows = []
        for ud, item in zip(d['lists'][kind], src):
            ut = ud if same_users else um.get(ud)
            if ut is not None:
                rows.append((ut, item))
        rows.sort(key=lambda r: r[0])
        lists[kind] = [r[0] for r in rows]
        (const if kind == 'cU' else anim)[kind] = [r[1] for r in rows]
    out.update(lists=lists, const=const, anim=anim, upad=ST['nu'] if ST['nu'] else d['upad'])
    if d['weights']:
        n = ST['nj'] + ST['nu']
        w = bytearray(n + (-n) % 16)
        inv = {v: k for k, v in jm.items()}
        for jt in range(ST['nj']):
            w[jt] = d['weights'][inv[jt]] if jt in inv else 0xFF
        for ut in range(ST['nu']):
            ud = ut if same_users else next((k for k, v in (um or {}).items() if v == ut), None)
            w[ST['nj'] + ut] = d['weights'][SD['nj'] + ud] if ud is not None else 0xFF
        out['weights'] = bytes(w)
    return EC.write(out)


# ---------------------------------------------------------------- bomb prop
def _bomb_world(PS, prop, f):
    return rig.world_at(PS, prop, min(f, prop['frames'] - 1))[0]


def grips(SD, hold_body, PS, hold_prop):
    """Median bomb offset in each donor hand's space during HOLD (where the bomb is near that hand)."""
    hl, hr, _ = rig.hands(SD)
    out = {}
    for h in (hl, hr):
        rels = []
        for f in range(hold_body['frames']):
            W = rig.world_at(SD, hold_body, f)
            B = _bomb_world(PS, hold_prop, f)
            r = (W[h].inv() * B).t
            if math.dist(W[h].t, B.t) < 25:
                rels.append(r)
        rels.sort(key=lambda r: r[1])
        out[h] = rels[len(rels) // 2] if rels else None
    return out


def fit_prop(SD, ST, donor_body, target_body, PS, prop, grip, rest_D, corr_rest, tol=3.0):
    """Translation of the bomb per frame for the target: held -> follows the target's hand,
    at the donor's rest spot -> target rest, elsewhere blends to the shared handover points."""
    jm = joint_map(SD, ST)
    n = max(prop['frames'], 1)
    anchors = {}
    for f in range(n):
        WD = rig.world_at(SD, donor_body, f)
        WT = rig.world_at(ST, target_body, f)
        B = _bomb_world(PS, prop, f)
        best = None
        for h, g in grip.items():
            if g is None or h not in jm:
                continue
            rel = WD[h].inv() * B
            e = math.dist(rel.t, g)
            if e < tol and (best is None or e < best[0]):
                best = (e, h, rel)
        if best:
            newp = (WT[jm[best[1]]] * best[2]).t
            anchors[f] = tuple(a - b for a, b in zip(newp, B.t))
        elif math.dist(B.t, rest_D) < 1.0:
            anchors[f] = corr_rest
    for f in (0, n - 1):
        anchors.setdefault(f, (0.0, 0.0, 0.0))
    keys = sorted(anchors)
    corr = []
    for f in range(n):
        lo = max(k for k in keys if k <= f)
        hi = min(k for k in keys if k >= f)
        t = 0 if hi == lo else (f - lo) / (hi - lo)
        t = t * t * (3 - 2 * t)                                  # ease in/out
        corr.append(tuple(a + (b - a) * t for a, b in zip(anchors[lo], anchors[hi])))
    d = dict(prop)
    (jt,) = d['lists']['aT'] or (None,)
    assert d['lists']['aT'] == [0], d['lists']
    newk = []
    for start, cnt in d['sets']:
        for f in range(start, start + cnt + 1 if cnt else start + 1):
            if f >= n or (newk and newk[-1].frame == f):
                continue
            p = _bomb_world(PS, prop, f).t
            newk.append(EC.Key(f, struct.pack('>3f', *[p[i] + corr[f][i] for i in range(3)])))
    # the prop skeleton's bind/parent is identity at the character origin (checked by caller)
    d['anim'] = dict(d['anim'])
    d['anim']['aT'] = [newk]
    held = sum(1 for f in anchors if anchors[f] is not corr_rest and anchors[f] != (0.0, 0.0, 0.0))
    return EC.write(d), held


# ---------------------------------------------------------------- hands on the bomb (arm IK)
def _sub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def _add(a, b): return (a[0] + b[0], a[1] + b[1], a[2] + b[2])
def _mul(a, k): return (a[0] * k, a[1] * k, a[2] * k)
def _dot(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
def _len(a): return math.sqrt(_dot(a, a))
def _cross(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
def _unit(a):
    l = _len(a)
    return _mul(a, 1 / l) if l > 1e-9 else (0.0, 0.0, 0.0)


def _axis_angle(axis, ang):
    s = math.sin(ang / 2)
    return (axis[0] * s, axis[1] * s, axis[2] * s, math.cos(ang / 2))


def _from_to(a, b):
    a, b = _unit(a), _unit(b)
    c = max(-1.0, min(1.0, _dot(a, b)))
    ax = _cross(a, b)
    if _len(ax) < 1e-9:
        return (0.0, 0.0, 0.0, 1.0)
    return _axis_angle(_unit(ax), math.acos(c))


def arm_chain(S, h):
    p = S['parent']
    fore = p[h]; elbow = p[fore]; uptw = p[elbow]; upper = p[uptw]
    return upper, elbow, h


def _world(S, local):
    return fk.world(S['parent'], local)


def _set_world_rot(S, local, W, j, qw):
    """Give joint j world rotation qw (position unchanged), update local[j]."""
    p = S['parent'][j]
    pq = W[p].q if p is not None else (0, 0, 0, 1)
    local[j] = fk.X(fk.qnorm(fk.qmul(fk.qconj(pq), qw)), local[j].t)


def ik_hand(S, local, chain, target_wrist):
    """Two-bone IK: move wrist to target_wrist, keep the hand's world rotation."""
    upper, elbow, hand = chain
    W = _world(S, local)
    hand_q = W[hand].q
    s, e, h = W[upper].t, W[elbow].t, W[hand].t
    a, b = _len(_sub(e, s)), _len(_sub(h, e))
    c = max(abs(a - b) + 1e-3, min(a + b - 1e-3, _len(_sub(target_wrist, s))))
    cur = math.acos(max(-1, min(1, _dot(_unit(_sub(s, e)), _unit(_sub(h, e))))))
    want = math.acos(max(-1, min(1, (a * a + b * b - c * c) / (2 * a * b))))
    axis = _unit(_cross(_sub(s, e), _sub(h, e)))
    if _len(axis) > 0.5 and abs(want - cur) > 1e-6:
        _set_world_rot(S, local, W, elbow, fk.qnorm(fk.qmul(_axis_angle(axis, want - cur), W[elbow].q)))
        W = _world(S, local)
    rot = _from_to(_sub(W[hand].t, s), _sub(target_wrist, s))
    _set_world_rot(S, local, W, upper, fk.qnorm(fk.qmul(rot, W[upper].q)))
    W = _world(S, local)
    _set_world_rot(S, local, W, hand, hand_q)
    return _world(S, local)


def fit_all(SD, ST, donor_body, target_clip, PS, prop, grip, rest_D, corr_rest, tol_full=3.0, tol_zero=12.0, jm=None, world_mode=False):
    """-> (new body clip bytes, new prop clip bytes or None, report). prop may be None (EXPLODE)."""
    jm = jm or joint_map(SD, ST)
    td = EC.decode(target_clip)
    nbody = td['frames']
    hands = [h for h, g in grip.items() if g is not None and h in jm]
    chains = {h: arm_chain(ST, jm[h]) for h in hands}
    A = {h: fk.X(q) for h, q in hand_align(SD, ST, jm, hands, world_mode).items()}
    bindT = rig.bind_of(ST)
    nprop = prop['frames'] if prop else 0
    # 1) per frame: hold weights, target hand spots
    info = []
    for f in range(nbody):
        WD = rig.world_at(SD, donor_body, f)
        P = EC.pose(td, f, bindT)
        local = [fk.X(P[j][0], P[j][1]) for j in range(ST['nj'])]
        WT = _world(ST, local)
        Bd = _bomb_world(PS, prop, f) if prop else None
        ws, spots, rels = {}, {}, {}
        if Bd is not None:
            for h in hands:
                rel = WD[h].inv() * Bd
                e = math.dist(rel.t, grip[h])
                w = 1.0 if e <= tol_full else max(0.0, 1 - (e - tol_full) / (tol_zero - tol_full))
                if w > 0:
                    ws[h] = w
                    rels[h] = A[h] * rel
                    spots[h] = (WT[jm[h]] * rels[h]).t
        info.append((local, WT, Bd, ws, spots, rels))
    # 2) bomb path
    bomb = []
    if prop:
        anchors = {}
        for f in range(nprop):
            _, _, Bd, ws, spots, _ = info[f] if f < nbody else (None, None, _bomb_world(PS, prop, f), {}, {}, {})
            tw = sum(ws.values())
            if math.dist(Bd.t, rest_D) < 1.0:          # the shared rest spot: same for every clip
                anchors[f] = corr_rest
            elif tw >= 0.999:
                Pm = _mul(tuple(sum(spots[h][i] * ws[h] for h in ws) for i in range(3)), 1 / tw)
                Pm = _reachable(Pm, info[f][1], {h: chains[h] for h in ws}, spots, ws)
                anchors[f] = _sub(Pm, Bd.t)
        for f in (0, nprop - 1):
            anchors.setdefault(f, (0.0, 0.0, 0.0))
        keys = sorted(anchors)
        corrs = []
        for f in range(nprop):
            lo = max(k for k in keys if k <= f); hi = min(k for k in keys if k >= f)
            t = 0 if hi == lo else (f - lo) / (hi - lo)
            t = t * t * (3 - 2 * t)
            corrs.append(tuple(a + (b - a) * t for a, b in zip(anchors[lo], anchors[hi])))
        # smooth the offset in time (pinned: shared rest spot and the clip ends)
        pinned = {0, nprop - 1} | {f for f in anchors if anchors[f] is corr_rest}
        for _ in range(24):
            corrs = [c if (f in pinned or f == 0 or f == nprop - 1) else
                     tuple((a + 2 * b + d) / 4 for a, b, d in zip(corrs[f - 1], c, corrs[f + 1]))
                     for f, c in enumerate(corrs)]
        bomb = [_add(_bomb_world(PS, prop, f).t, corrs[f]) for f in range(nprop)]
    # 3) hands to the bomb
    new_rot = {j: [] for c in chains.values() for j in c}
    worst = 0.0
    for f in range(nbody):
        local, WT, Bd, ws, spots, rels = info[f]
        local = list(local)
        if bomb and ws:
            B = bomb[min(f, nprop - 1)]
            for h, w in ws.items():
                ch = chains[h]
                W = _world(ST, local)
                spot = (W[jm[h]] * rels[h]).t
                tgt = _add(W[jm[h]].t, _mul(_sub(B, spot), w))
                W = ik_hand(ST, local, ch, tgt)
            W = _world(ST, local)
            for h, w in ws.items():
                if w >= 0.999:
                    worst = max(worst, math.dist((W[jm[h]] * rels[h]).t, B))
        for j in new_rot:
            new_rot[j].append(local[j].q)
    # 4) write body clip with dense keys for the arm joints
    d = dict(td)
    lists = {k: list(v) for k, v in td['lists'].items()}
    const = {k: list(v) for k, v in td['const'].items()}
    anim = {k: list(v) for k, v in td['anim'].items()}
    for j, qs in new_rot.items():
        if j in lists['cR']:
            i = lists['cR'].index(j); del lists['cR'][i]; del const['cR'][i]
        ks = [EC.Key(f, EC.enc48(q)) for f, q in enumerate(qs)]
        if j in lists['aR']:
            anim['aR'][lists['aR'].index(j)] = ks
        else:
            lists['aR'].append(j); anim['aR'].append(ks)
    order = sorted(range(len(lists['aR'])), key=lambda i: lists['aR'][i])
    lists['aR'] = [lists['aR'][i] for i in order]; anim['aR'] = [anim['aR'][i] for i in order]
    d.update(lists=lists, const=const, anim=anim)
    body = EC.write(EC.resplit(d))
    pclip = None
    if prop:
        pd = dict(prop); pd['anim'] = dict(prop['anim'])
        assert prop['lists']['aT'] == [0]
        pd['anim']['aT'] = [[EC.Key(f, struct.pack('>3f', *bomb[f])) for f in range(nprop)]]
        pclip = EC.write(EC.resplit(pd))
    step = max((math.dist(bomb[i], bomb[i + 1]) for i in range(len(bomb) - 1)), default=0)
    return body, pclip, dict(frames=nbody, prop_frames=nprop, held=sum(1 for x in info if x[3]),
                             worst_grip_err=round(worst, 2), max_bomb_step=round(step, 1))


# ---------------------------------------------------------------- rigs with a different rest pose (Vampire)
def body_clip_world(c, SD, ST, jm, height_ratio=1.0):
    """Retarget by matching bone directions in world space (handles A-pose vs T-pose rigs).
    jm: donor joint -> target joint. Writes dense keys for every mapped joint."""
    d = EC.decode(c)
    inv = {t: s_ for s_, t in jm.items()}
    bD, bT = rig.bind_of(SD), rig.bind_of(ST)
    BDw = fk.world(SD['parent'], [fk.X(b[0], b[1]) for b in bD])
    BTw = fk.world(ST['parent'], [fk.X(b[0], b[1]) for b in bT])
    C = bind_correction(SD, ST, jm, BDw, BTw)
    root_d = next(j for j in range(SD['nj']) if SD['parent'][j] is None)
    rt = jm[root_d]
    rots = {t: [] for t in inv}
    trans = []
    for f in range(d['frames']):
        WD = rig.world_at(SD, d, f)
        local = [fk.X(bT[j][0], bT[j][1]) for j in range(ST['nj'])]
        WT = [None] * ST['nj']
        for t in range(ST['nj']):
            p = ST['parent'][t]
            if t in inv:
                s_ = inv[t]
                q = fk.qmul(fk.qmul(WD[s_].q, fk.qconj(BDw[s_].q)), fk.qmul(C[t], BTw[t].q))
                pq = WT[p].q if p is not None else (0, 0, 0, 1)
                local[t] = fk.X(fk.qnorm(fk.qmul(fk.qconj(pq), q)), local[t].t)
            if t == rt:
                P = EC.pose(d, f, bD)
                tl = [bT[t][1][i] + (P[root_d][1][i] - bD[root_d][1][i]) * height_ratio for i in range(3)]
                local[t] = fk.X(local[t].q, tl)
            WT[t] = local[t] if p is None else WT[p] * local[t]
        for t in rots:
            rots[t].append(local[t].q)
        trans.append(local[rt].t)
    same_users = SD['user'] == ST['user']
    lists = {k: [] for k in EC.KINDS}
    const = {k: [] for k in ('cR', 'cT', 'cS', 'cU')}
    anim = {k: [] for k in ('aR', 'aT', 'aS', 'aU')}
    for t in sorted(rots):
        lists['aR'].append(t)
        anim['aR'].append([EC.Key(f, EC.enc48(q)) for f, q in enumerate(rots[t])])
    lists['aT'] = [rt]
    anim['aT'] = [[EC.Key(f, struct.pack('>3f', *v)) for f, v in enumerate(trans)]]
    if same_users:
        lists['cU'], const['cU'] = list(d['lists']['cU']), list(d['const']['cU'])
        lists['aU'], anim['aU'] = list(d['lists']['aU']), list(d['anim']['aU'])
    out = dict(d)
    out.update(nj=ST['nj'], lists=lists, const=const, anim=anim, upad=ST['nu'] if ST['nu'] else d['upad'])
    if d['weights']:
        n = ST['nj'] + ST['nu']
        w = bytearray(n + (-n) % 16)
        for t in range(ST['nj']):
            w[t] = d['weights'][inv[t]] if t in inv else 0xFF
        for u in range(ST['nu']):
            w[ST['nj'] + u] = d['weights'][SD['nj'] + u] if same_users else 0xFF
        out['weights'] = bytes(w)
    return EC.write(EC.resplit(out))


def bind_correction(SD, ST, jm, BDw=None, BTw=None):
    """Per target joint: world rotation turning its rest-pose bone direction onto the donor's."""
    inv = {t: s_ for s_, t in jm.items()}
    if BDw is None:
        BDw = fk.world(SD['parent'], [fk.X(b[0], b[1]) for b in rig.bind_of(SD)])
        BTw = fk.world(ST['parent'], [fk.X(b[0], b[1]) for b in rig.bind_of(ST)])
    kids = {}
    for j, p in enumerate(ST['parent']):
        if p is not None:
            kids.setdefault(p, []).append(j)

    def mapped_desc(t):          # nearest mapped joints below t (one per child branch)
        out = []
        for k in kids.get(t, []):
            if k in inv:
                out.append(k)
            else:
                out += mapped_desc(k)
        return out
    C = {}
    for t in range(ST['nj']):
        p = ST['parent'][t]
        md = mapped_desc(t) if t in inv else []
        if t in inv and len(md) == 1:
            dT = _sub(BTw[md[0]].t, BTw[t].t)
            dD = _sub(BDw[inv[md[0]]].t, BDw[inv[t]].t)
            C[t] = _from_to(dT, dD)
        else:
            C[t] = C[p] if p is not None else (0.0, 0.0, 0.0, 1.0)
    return C


def hand_align(SD, ST, jm, hands, world_mode):
    """Rotation taking a donor-hand-space offset into the target hand's own axes."""
    BDw = fk.world(SD['parent'], [fk.X(b[0], b[1]) for b in rig.bind_of(SD)])
    BTw = fk.world(ST['parent'], [fk.X(b[0], b[1]) for b in rig.bind_of(ST)])
    C = bind_correction(SD, ST, jm, BDw, BTw) if world_mode else {}
    out = {}
    for h in hands:
        t = jm[h]
        bt = fk.qmul(C[t], BTw[t].q) if world_mode else BTw[t].q
        out[h] = fk.qnorm(fk.qmul(fk.qconj(bt), BDw[h].q))
    return out


VAMPIRE_FROM_GRAN = {
    0: 1, 11: 24, 12: 25, 13: 26, 14: 27, 38: 53, 39: 54, 41: 55, 42: 56, 43: 57, 44: 58, 45: 59,
    1: 4, 2: 5, 3: 6, 4: 7, 6: 14, 7: 15, 8: 16, 9: 17,
    15: 29, 16: 30, 18: 31, 21: 32, 22: 33,
    23: 34, 24: 35, 25: 36, 26: 37, 27: 38, 28: 39, 32: 43, 33: 44, 34: 45, 29: 40, 30: 41, 31: 42,
    35: 46, 36: 47, 37: 48,
    48: 62, 49: 63, 51: 64, 52: 65, 53: 66,
    54: 67, 55: 68, 56: 69, 57: 70, 58: 71, 59: 72, 63: 76, 64: 77, 65: 78, 60: 73, 61: 74, 62: 75,
    66: 79, 67: 80, 68: 81,
}


def held_point(SD, ST, donor_body, target_body_d, PS, prop, grip, f, jm, world_mode, tol_full=3.0, tol_zero=12.0):
    """Weighted mean of the target hands' grip spots at frame f (same weights as fit_all)."""
    hands = [h for h, g in grip.items() if g is not None and h in jm]
    A = {h: fk.X(q) for h, q in hand_align(SD, ST, jm, hands, world_mode).items()}
    WD = rig.world_at(SD, donor_body, f)
    WT = rig.world_at(ST, target_body_d, f)
    Bd = _bomb_world(PS, prop, f)
    acc, tw = (0.0, 0.0, 0.0), 0.0
    for h in hands:
        rel = WD[h].inv() * Bd
        e = math.dist(rel.t, grip[h])
        w = 1.0 if e <= tol_full else max(0.0, 1 - (e - tol_full) / (tol_zero - tol_full))
        if w > 0:
            acc = _add(acc, _mul((WT[jm[h]] * (A[h] * rel)).t, w))
            tw += w
    assert tw > 0, 'bomb not held at HOLD frame 0'
    return _mul(acc, 1 / tw)


def _reachable(P, WT, chains, spots, ws, margin=0.97):
    """Pull the bomb point toward any (mostly) holding arm's shoulder until that hand can reach it."""
    for _ in range(12):
        moved = False
        for h, (upper, elbow, hand) in chains.items():
            if ws[h] <= 0:
                continue
            reach = (_len(_sub(WT[elbow].t, WT[upper].t)) + _len(_sub(WT[hand].t, WT[elbow].t))) * margin
            wrist = _add(WT[hand].t, _sub(P, spots[h]))          # wrist target for this hand
            v = _sub(wrist, WT[upper].t)
            d = _len(v)
            if d > reach + 1e-3:
                P = _sub(P, _mul(_unit(v), (d - reach) * ws[h]))
                moved = True
        if not moved:
            break
    return P
