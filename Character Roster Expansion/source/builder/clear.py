"""Body clearance learnt from a character's own animations: how close its wrists/elbows ever get to the spine."""
import math
import edgeclip as EC
import rig, fk


def spine(S):
    """(pelvis joint, neck-ish joint): the arms' common ancestor and the hips (first joint with 3+ children low down)."""
    hl, hr, W = rig.hands(S)
    a = set(); j = hl
    while j is not None:
        a.add(j); j = S['parent'][j]
    j = hr
    while j not in a:
        j = S['parent'][j]
    chest = j
    anc = []
    p = S['parent'][chest]
    while p is not None:
        anc.append(p); p = S['parent'][p]
    anc = [j for j in anc if W[j].t[2] > 30] or [chest]
    pel = min(anc, key=lambda j: W[j].t[2])
    return pel, chest


def seg_dist_h(p, a, b):
    """horizontal (xy) distance from p to the segment a-b, and the segment parameter."""
    ab = [b[i] - a[i] for i in range(3)]
    t = max(0.0, min(1.0, sum((p[i] - a[i]) * ab[i] for i in range(3)) / max(1e-9, sum(x * x for x in ab))))
    c = [a[i] + ab[i] * t for i in range(3)]
    return math.hypot(p[0] - c[0], p[1] - c[1]), t


def own_clearance(S, clips, exclude=()):
    import bombfit as BF
    pel, chest = spine(S)
    hl, hr, _ = rig.hands(S)
    el = [BF.arm_chain(S, h)[1] for h in (hl, hr)]
    wr, eb = [], []
    for hh, c in clips.items():
        if hh in exclude:
            continue
        try:
            d = EC.decode(c)
        except Exception:
            continue
        if d['nj'] != S['nj']:
            continue
        for f in range(0, d['frames'], 2):
            W = rig.world_at(S, d, f)
            a, b = W[pel].t, W[chest].t
            for j, acc in ((hl, wr), (hr, wr), (el[0], eb), (el[1], eb)):
                dd, t = seg_dist_h(W[j].t, a, b)
                if 0.0 < t < 1.0:
                    acc.append(dd)
    wr.sort(); eb.sort()
    pc = lambda v, q: v[int(len(v) * q)] if v else None
    return dict(pelvis=pel, chest=chest, wrist=pc(wr, 0.03), elbow=pc(eb, 0.03), n=len(wr))


BIN = 8.0


def axis_point(W, pel, chest, z):
    """Spine axis point (pelvis-chest line, clamped) at height z."""
    a, b = W[pel].t, W[chest].t
    t = max(0.0, min(1.0, (z - a[2]) / (b[2] - a[2]) if abs(b[2] - a[2]) > 1e-6 else 0.0))
    return [a[i] + (b[i] - a[i]) * t for i in range(3)]


def wrist_profile(S, clips, q=0.03):
    """{height bin (relative to pelvis): low percentile of wrist horizontal distance from the spine axis}"""
    pel, chest = spine(S)
    hl, hr, _ = rig.hands(S)
    acc = {}
    for c in clips:
        try:
            d = EC.decode(c)
        except Exception:
            continue
        if d['nj'] != S['nj']:
            continue
        for f in range(0, d['frames'], 2):
            W = rig.world_at(S, d, f)
            for h in (hl, hr):
                p = W[h].t
                ax = axis_point(W, pel, chest, p[2])
                b = int(math.floor((p[2] - W[pel].t[2]) / BIN))
                acc.setdefault(b, []).append(math.hypot(p[0] - ax[0], p[1] - ax[1]))
    return {b: sorted(v)[int(len(v) * q)] for b, v in acc.items() if len(v) >= 20}
