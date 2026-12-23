"""Automatic structural joint map donor skeleton -> target skeleton (2026-12-12), for Over the Edge loans.

Each skeleton is split by its bind-pose SHAPE (z up, T-pose) into roles:
  root/pelvis (lowest common ancestor of the feet), spine chain to the chest (lca of the wrists), neck/head chain
  (chest -> highest joint), legs (pelvis -> lowest joint per side, + toe = farthest-forward joint under the foot),
  arms (chest -> wrist; wrists = rig.hands), fingers (wrist children chains, paired by direction from the wrist).
Chains are matched by normalised arc length (each donor joint -> nearest target joint at the same fraction).
"""
import numpy as np

import fk
import rig


def _world(S):
    return fk.world(S['parent'], [fk.X(p[0:4], p[4:7]) for p in S['pose']])


def _kids(S):
    k = {}
    for j, p in enumerate(S['parent']):
        if p is not None:
            k.setdefault(p, []).append(j)
    return k


def _anc(S, i):
    out = [i]
    while S['parent'][out[-1]] is not None:
        out.append(S['parent'][out[-1]])
    return out


def _lca(S, a, b):
    A = _anc(S, a)
    return next(x for x in _anc(S, b) if x in A)


def _path(S, top, tip):
    """top ... tip inclusive (tip must be under top)."""
    p = []
    i = tip
    while i != top:
        p.append(i)
        i = S['parent'][i]
    p.append(top)
    return p[::-1]


def _sub(K, i):
    out = [i]
    for k in K.get(i, []):
        out += _sub(K, k)
    return out


def roles(S):
    W = _world(S)
    P = np.array([w.t for w in W])
    K = _kids(S)
    H = P[:, 2].max() - P[:, 2].min()
    lw, rw, _ = rig.hands(S)                     # sorted by x: lw = most negative x
    side = lambda sg: [i for i in range(len(P)) if np.sign(P[i, 0]) == sg and abs(P[i, 0]) > 0.02 * H]
    feet = {sg: min(side(sg), key=lambda i: (P[i, 2], -P[i, 1])) for sg in (1, -1)}
    pel = _lca(S, feet[1], feet[-1])
    chest = _lca(S, lw, rw)
    r = dict(P=P, H=H, pelvis=pel, chest=chest, K=K)
    r['spine'] = _path(S, pel, chest)
    neck_root = [k for k in K.get(chest, []) if k not in _anc(S, lw) and k not in _anc(S, rw)]
    head_c = [i for k in neck_root for i in _sub(K, k)]
    top = max(head_c, key=lambda i: P[i, 2]) if head_c else chest
    r['neck'] = _path(S, chest, top)[1:]
    for sg, w in ((-1, lw if P[lw, 0] < 0 else rw), (1, rw if P[rw, 0] > 0 else lw)):
        foot = feet[sg]
        leg = _path(S, pel, foot)[1:]
        # ankle = highest low joint whose subtree reaches out horizontally (the foot); toe = farthest of it
        hz = lambda j: max(np.linalg.norm(P[i, :2] - P[j, :2]) for i in _sub(K, j))
        low = [j for j in leg if P[j, 2] < 0.2 * H and hz(j) > 0.04 * H]
        if low:
            ank = low[0]
            toe = max(_sub(K, ank), key=lambda i: np.linalg.norm(P[i, :2] - P[ank, :2]))
            leg = _path(S, pel, ank)[1:] + _path(S, ank, toe)[1:]
            r['ankle%+d' % sg] = ank
        r['leg%+d' % sg] = leg
        r['arm%+d' % sg] = _path(S, chest, w)[1:]
        r['wrist%+d' % sg] = w
        r['fingers%+d' % sg] = _leaf_chains(S, K, w)
    return r


def _frac(P, chain):
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P[chain], axis=0), axis=1))]
    return d / d[-1] if d[-1] > 0 else np.linspace(0, 1, len(chain))


def _chain_map(PD, cD, PT, cT, out, used, oD=None, oT=None, force_end=False):
    """monotone alignment of two chains by position (relative to each chain's origin, scaled by chain length)."""
    if not cD or not cT:
        return
    oD = PD[cD[0]] if oD is None else oD
    oT = PT[cT[0]] if oT is None else oT
    lD = max(np.linalg.norm(PD[cD] - oD, axis=1).max(), 1e-6)
    lT = max(np.linalg.norm(PT[cT] - oT, axis=1).max(), 1e-6)
    A, B = (PD[cD] - oD) / lD, (PT[cT] - oT) / lT
    n, m = len(cD), len(cT)
    gain = 0.35 - np.linalg.norm(A[:, None] - B[None], axis=2)
    if force_end:
        gain[-1, -1] += 10
    S = np.zeros((n + 1, m + 1))
    for i in range(1, n + 1):
        for k in range(1, m + 1):
            S[i, k] = max(S[i - 1, k], S[i, k - 1], S[i - 1, k - 1] + gain[i - 1, k - 1])
    i, k = n, m
    while i and k:
        if S[i, k] == S[i - 1, k - 1] + gain[i - 1, k - 1] and gain[i - 1, k - 1] > 0:
            if cT[k - 1] not in used:
                out[cD[i - 1]] = cT[k - 1]
                used.add(cT[k - 1])
            i, k = i - 1, k - 1
        elif S[i, k] == S[i - 1, k]:
            i -= 1
        else:
            k -= 1


def _leaf_chains(S, K, w):
    """finger chains under a wrist: path wrist->leaf for each leaf, wrist excluded."""
    out = []
    for leaf in _sub(K, w):
        if leaf != w and not K.get(leaf):
            out.append(_path(S, w, leaf)[1:])
    return out


def arm_keys(R, sg):
    P, H, a = R['P'], R['H'], R['arm' + sg]
    w = a[-1]
    clav = a[0] if abs(P[a[0], 0]) < 0.05 * H and len(a) > 3 else None
    sh = a[1] if clav is not None else a[0]
    mid = (P[sh] + P[w]) / 2
    inner = a[a.index(sh) + 1:-1]
    el = min(inner, key=lambda j: np.linalg.norm(P[j] - mid)) if inner else None
    return (clav, sh, el, w)


def _finger_order(R, sg):
    P, w = R['P'], R['wrist' + sg]
    fs = [c for c in R['fingers' + sg] if c]
    if not fs:
        return []
    th = min(fs, key=lambda c: np.linalg.norm(P[c[0]] - P[w]))
    rest = [c for c in fs if c is not th]
    if not rest:
        return [th]
    B = np.array([P[c[0]] for c in rest])
    ctr = B.mean(0)
    if len(rest) > 1:
        ax = np.linalg.svd(B - ctr)[2][0]
    else:
        ax = P[th[0]] - ctr
    if (P[th[0]] - ctr) @ ax < 0:
        ax = -ax
    rest.sort(key=lambda c: -(P[c[0]] - ctr) @ ax)     # nearest the thumb first
    return [th] + rest


def _finger_pairs(fd, ft):
    if not fd or not ft:
        return [None] * len(fd)
    out = [ft[0]]
    rd, rt = fd[1:], ft[1:]
    for i in range(len(rd)):
        if not rt:
            out.append(None)
        elif len(rd) == len(rt):
            out.append(rt[i])
        else:
            k = round(i * (len(rt) - 1) / max(len(rd) - 1, 1))
            out.append(rt[k] if len(rd) <= len(rt) or k not in [x for x in out if x is not None] else None)
    return out


def automap(SD, ST):
    D, T = roles(SD), roles(ST)
    jm, used = {D['pelvis']: T['pelvis']}, {T['pelvis']}
    # spine: below chest only; chest -> chest
    _chain_map(D['P'], D['spine'][1:], T['P'], T['spine'][1:], jm, used, D['P'][D['pelvis']], T['P'][T['pelvis']], True)
    # head = neck-chain joint with the most children (face joints hang off it); neck aligned below it
    hD = max(D['neck'], key=lambda j: len(D['K'].get(j, []))) if D['neck'] else None
    hT = max(T['neck'], key=lambda j: len(T['K'].get(j, []))) if T['neck'] else None
    if hD is not None and hT is not None:
        jm[hD] = hT
        used.add(hT)
        _chain_map(D['P'], D['neck'][:D['neck'].index(hD)], T['P'], T['neck'][:T['neck'].index(hT)], jm, used,
                   D['P'][D['chest']], T['P'][T['chest']])
    for sg in ('-1', '+1'):
        _chain_map(D['P'], D['leg' + sg], T['P'], T['leg' + sg], jm, used, D['P'][D['pelvis']], T['P'][T['pelvis']], True)
        kD, kT = arm_keys(D, sg), arm_keys(T, sg)       # clavicle, shoulder, elbow, wrist
        for a_, b_ in zip(kD, kT):
            if a_ is not None and b_ is not None and b_ not in used:
                jm[a_] = b_
                used.add(b_)
        for (a0, a1), (b0, b1) in zip(zip(kD, kD[1:]), zip(kT, kT[1:])):    # twist joints between the keys
            if None in (a0, a1, b0, b1):
                continue
            cD, cT = _path(SD, a0, a1)[1:-1], _path(ST, b0, b1)[1:-1]
            _chain_map(D['P'], cD, T['P'], cT, jm, used, D['P'][a0], T['P'][b0])
        # fingers: thumb = chain whose base is nearest the wrist; the others ranked across the hand, starting
        # from the thumb side, and paired by rank (fraction of rank when the counts differ)
        for f_, t_ in zip(_finger_order(D, sg), _finger_pairs(_finger_order(D, sg), _finger_order(T, sg))):
            if t_ is not None:                  # joint by joint (hands may point different ways in bind)
                for i, j in enumerate(f_):
                    k = round(i * (len(t_) - 1) / max(len(f_) - 1, 1))
                    if t_[k] not in used:
                        jm[j] = t_[k]
                        used.add(t_[k])
    # leftovers: an unmapped donor joint whose parent is mapped -> nearest unmapped target joint under that
    # parent's target (2 levels), positions relative to the parents, scaled by height
    head_sub = set(_sub(D['K'], hD)) if hD is not None else set()     # face rigs stay at bind (like ote.py)
    for j in range(len(D['P'])):
        p = SD['parent'][j]
        if j in jm or p is None or p not in jm or j in head_sub:
            continue
        tp = jm[p]
        cand = [c for c in T['K'].get(tp, []) if c not in used]
        cand += [g for c in T['K'].get(tp, []) for g in T['K'].get(c, []) if g not in used]
        if not cand:
            continue
        rel = (D['P'][j] - D['P'][p]) / D['H']
        best = min(cand, key=lambda c: np.linalg.norm((T['P'][c] - T['P'][tp]) / T['H'] - rel))
        if np.linalg.norm((T['P'][best] - T['P'][tp]) / T['H'] - rel) < 0.03:
            jm[j] = best
            used.add(best)
    return jm, D, T


def ote_params(SD, ST, jm, D, T):
    """the constants ote.retarget needs, derived from the two rigs."""
    def ankle(R, leg):
        P = R['P']
        for a_, b_ in zip(leg, leg[1:]):
            v = P[b_] - P[a_]
            if P[a_, 2] < 0.2 * R['H'] and abs(v[2]) < np.linalg.norm(v[:2]):
                return a_
        return leg[-1]
    ankD = tuple(D.get('ankle' + s) or ankle(D, D['leg' + s]) for s in ('-1', '+1'))
    ankT = tuple(jm.get(a, ankle(T, T['leg' + s])) for a, s in zip(ankD, ('-1', '+1')))
    hipsD = tuple(D['leg' + s][0] for s in ('-1', '+1'))
    hipsT = tuple(T['leg' + s][0] for s in ('-1', '+1'))
    arms = []
    for s in ('-1', '+1'):
        _, sh, el, wt = arm_keys(T, s)
        arms.append((D['wrist' + s], (sh, el, wt)))
    a0 = float(min(D['P'][a, 2] for a in ankD))
    return dict(pelvis=D['pelvis'], ank_d=ankD, ank_t=ankT, hips_d=hipsD, hips_t=hipsT, arms=tuple(arms),
                donor_ank0=a0)
