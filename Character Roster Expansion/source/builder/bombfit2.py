"""Bomb animations v2: hands copy the donor's grip relative to the bomb, the bomb is placed by the target's
torso proportions with body clearance, elbows are kept off the body, pick-ups ramp in over several frames,
shared handover points stay pinned, and face joints / face channels stay within the target's own ranges.

fit_clip(ctx, s) -> (body bytes, prop bytes or None, report)
"""
import math
import struct

import edgeclip as EC
import fk
import rig
import bombfit as BF
from bombfit import _sub, _add, _mul, _dot, _len, _cross, _unit, _axis_angle, _from_to, _world, _set_world_rot

R_BOMB = 12.0          # bomb radius (units)
T_MIN = 0.35           # bomb never lower than 35% of the way from pelvis to chest (keeps it off legs / skirts)
RAMP = 0.10            # max change of a hand's hold weight per frame
HANDOVER = ((62.0, 33.0, 131.0), (-42.0, 31.0, 131.0))   # shared catch start / throw end (character space)


# ---------------------------------------------------------------- small helpers
def _slerp(a, b, t):
    d = sum(x * y for x, y in zip(a, b))
    if d < 0:
        b = tuple(-x for x in b); d = -d
    if d > 0.9995:
        return fk.qnorm(tuple(x + (y - x) * t for x, y in zip(a, b)))
    th = math.acos(min(1.0, d))
    s = math.sin(th)
    wa, wb = math.sin((1 - t) * th) / s, math.sin(t * th) / s
    return fk.qnorm(tuple(wa * x + wb * y for x, y in zip(a, b)))


def _ang(q):
    return 2 * math.degrees(math.acos(min(1.0, abs(q[3]))))


def _bind_world(S):
    return fk.world(S['parent'], [fk.X(p[0:4], p[4:7]) for p in S['pose']])


def _dframe(W, BW, j):
    """Frame at joint j's position, rotated by j's rotation change from its bind (identity at bind)."""
    return fk.X(fk.qnorm(fk.qmul(W[j].q, fk.qconj(BW[j].q))), W[j].t)


def _ramp(ws, rate=RAMP):
    """Dilate hold weights with linear ramps so hands approach / leave the bomb over several frames."""
    n = len(ws)
    out = list(ws)
    for f in range(n):
        if ws[f] <= 0:
            continue
        r = int(math.ceil(ws[f] / rate))
        for g in range(max(0, f - r), min(n, f + r + 1)):
            out[g] = max(out[g], ws[f] - rate * abs(f - g))
    return out


def hand_len(S, h):
    W = _bind_world(S)
    kids = [k for k, p in enumerate(S['parent']) if p == h]
    tips = []
    for k in kids:
        j = k
        while True:
            ch = [c for c, p in enumerate(S['parent']) if p == j]
            if not ch:
                break
            j = ch[0]
        tips.append(math.dist(W[h].t, W[j].t))
    return max(tips) if tips else 15.0


def _seg_h(p, a, b):
    ab = _sub(b, a)
    t = max(0.0, min(1.0, _dot(_sub(p, a), ab) / max(1e-9, _dot(ab, ab))))
    c = _add(a, _mul(ab, t))
    return math.hypot(p[0] - c[0], p[1] - c[1]), t, c


# ---------------------------------------------------------------- face limits from the target's own clips
def own_ranges(S, clips, face):
    """Max rotation (deg) / translation per face joint and [min, max] per user channel over the target's own clips."""
    bT = rig.bind_of(S)
    R, T, U = {}, {}, {}
    for c in clips:
        try:
            d = EC.decode(c)
        except Exception:
            continue
        if d['nj'] != S['nj']:
            continue
        for j, ks in zip(d['lists']['aR'], d['anim']['aR']):
            if j in face:
                R[j] = max(R.get(j, 0.0), max(_ang(fk.qmul(fk.qconj(bT[j][0]), EC.quat48(k.raw))) for k in ks))
        for j, raw in zip(d['lists']['cR'], d['const']['cR']):
            if j in face:
                R[j] = max(R.get(j, 0.0), _ang(fk.qmul(fk.qconj(bT[j][0]), EC.quat48(raw))))
        for j, ks in zip(d['lists']['aT'], d['anim']['aT']):
            T[j] = max(T.get(j, 0.0), max(math.dist(struct.unpack('>3f', k.raw), bT[j][1]) for k in ks))
        for j, raw in zip(d['lists']['cT'], d['const']['cT']):
            T[j] = max(T.get(j, 0.0), math.dist(struct.unpack('>3f', raw), bT[j][1]))
        for u, ks in zip(d['lists']['aU'], d['anim']['aU']):
            vs = [struct.unpack('>f', k.raw)[0] for k in ks]
            a, b = U.get(u, (1e9, -1e9))
            U[u] = (min(a, min(vs)), max(b, max(vs)))
        for u, raw in zip(d['lists']['cU'], d['const']['cU']):
            v = struct.unpack('>f', raw[:4])[0]
            a, b = U.get(u, (1e9, -1e9))
            U[u] = (min(a, v), max(b, v))
    return R, T, U


def face_limit(d, S, face, R, T, U, tol=5.0, T_all=()):
    """Clamp face joints and user channels of decoded clip d (in place) to the target's own ranges;
    T_all: other joints whose translation is limited the same way (T must hold their own range)."""
    bT = rig.bind_of(S)
    stats = dict(rot=0, trans=0, user=0)

    def clamp_q(j, q):
        lim = R.get(j, 0.0) + (tol if j in R else 0.0)
        rel = fk.qmul(fk.qconj(bT[j][0]), q)
        a = _ang(rel)
        if a <= lim + 1e-6:
            return q, False
        k = lim / a if a > 1e-6 else 0.0
        return fk.qmul(bT[j][0], _slerp((0.0, 0.0, 0.0, 1.0), rel if rel[3] >= 0 else tuple(-x for x in rel), k)), True

    def clamp_t(j, t):
        lim = T.get(j, 0.0) * 1.1
        v = _sub(t, bT[j][1])
        L = _len(v)
        if L <= lim + 1e-6:
            return t, False
        return _add(bT[j][1], _mul(v, lim / L if L > 1e-9 else 0.0)), True

    for kind in ('aR', 'cR'):
        for i, j in enumerate(d['lists'][kind]):
            if j not in face:
                continue
            if kind == 'aR':
                for k in d['anim'][kind][i]:
                    q, ch = clamp_q(j, EC.quat48(k.raw))
                    if ch:
                        k.raw = EC.enc48(q); stats['rot'] += 1
            else:
                q, ch = clamp_q(j, EC.quat48(d['const'][kind][i]))
                if ch:
                    d['const'][kind][i] = EC.enc48(q); stats['rot'] += 1
    for i, j in enumerate(d['lists']['aT']):
        if j in face or j in T_all:
            for k in d['anim']['aT'][i]:
                t, ch = clamp_t(j, struct.unpack('>3f', k.raw))
                if ch:
                    k.raw = struct.pack('>3f', *t); stats['trans'] += 1
    for i, j in enumerate(d['lists']['cT']):
        if j in face or j in T_all:
            t, ch = clamp_t(j, struct.unpack('>3f', d['const']['cT'][i]))
            if ch:
                d['const']['cT'][i] = struct.pack('>3f', *t); stats['trans'] += 1
    # user (face) channels: keep inside the target's own range; drop channels its own clips never move
    for kind in ('aU', 'cU'):
        keep_l, keep_v = [], []
        for i, u in enumerate(d['lists'][kind]):
            lo, hi = U.get(u, (None, None))
            if lo is None or hi - lo < 1e-6 and kind == 'aU':
                stats['user'] += 1
                if lo is None:
                    continue
            item = d['anim'][kind][i] if kind == 'aU' else d['const'][kind][i]
            if kind == 'aU':
                for k in item:
                    v = struct.unpack('>f', k.raw)[0]
                    c = max(lo, min(hi, v))
                    if c != v:
                        k.raw = struct.pack('>f', c); stats['user'] += 1
            else:
                v = struct.unpack('>f', item[:4])[0]
                c = max(lo, min(hi, v))
                if c != v:
                    item = struct.pack('>f', c) + item[4:]; stats['user'] += 1
            keep_l.append(u); keep_v.append(item)
        d['lists'][kind] = keep_l
        (d['anim'] if kind == 'aU' else d['const'])[kind] = keep_v
    return stats


# ---------------------------------------------------------------- context per (target costume, donor)
class Ctx:
    pass


def _is_anc(S, a, j):
    while j is not None:
        if j == a:
            return True
        j = S['parent'][j]
    return False


def make_ctx(SD, ST, jm, world_mode, donor_clips, target_body, PS, props_d, own_clips, face):
    c = Ctx()
    c.SD, c.ST, c.jm, c.world_mode, c.PS = SD, ST, jm, world_mode, PS
    c.donor, c.body, c.props = donor_clips, target_body, props_d
    c.BDw, c.BTw = _bind_world(SD), _bind_world(ST)
    import clear
    c.pel_d, c.chest_d = clear.spine(SD)
    c.pel_t, c.chest_t = clear.spine(ST)
    cl = clear.own_clearance(ST, dict(enumerate(own_clips)))
    c.wrist_min, c.elbow_min = cl['wrist'], cl['elbow']
    hl, hr, _ = rig.hands(SD)
    c.hands = [h for h in (hl, hr) if h in jm]
    c.chain_d = {h: BF.arm_chain(SD, h) for h in c.hands}
    c.chain_t = {}
    for h in c.hands:
        ch = c.chain_d[h]
        c.chain_t[h] = tuple(jm[j] for j in ch) if all(j in jm for j in ch) else BF.arm_chain(ST, jm[h])
    arm = lambda S, ch, W: math.dist(W[ch[0]].t, W[ch[1]].t) + math.dist(W[ch[1]].t, W[ch[2]].t)
    c.k = sum(arm(ST, c.chain_t[h], c.BTw) for h in c.hands) / sum(arm(SD, c.chain_d[h], c.BDw) for h in c.hands)
    c.hlen = {h: hand_len(ST, jm[h]) - hand_len(SD, h) for h in c.hands}
    c.A = {h: q for h, q in BF.hand_align(SD, ST, jm, c.hands, world_mode).items()}
    sh = [c.chain_t[h][0] for h in c.hands]
    if len(sh) == 2:                               # elbows only need to stay beside the torso (shoulder width)
        c.elbow_min = min(c.elbow_min, 0.9 * math.dist(c.BTw[sh[0]].t, c.BTw[sh[1]].t) / 2)
    c.need = R_BOMB + 8.0                          # bomb centre's minimum horizontal distance from the spine
    c.h_d = c.BDw[c.chest_d].t[2] - c.BDw[c.pel_d].t[2]
    c.h_t = c.BTw[c.chest_t].t[2] - c.BTw[c.pel_t].t[2]
    c.face = face
    import soot
    desc = lambda S, r: [j for j in range(S['nj']) if j != r and _is_anc(S, r, j)]
    c.fing_d = {h: desc(SD, h) or [h] for h in c.hands}
    c.fing_t = {h: desc(ST, jm[h]) or [jm[h]] for h in c.hands}
    c.head_t = sorted(soot.head_set(ST))
    c.profile = clear.wrist_profile(ST, own_clips)
    return c


def _spine_local(c, S, W, BW, pel, chest, p):
    """p (world) -> (t up the spine, horizontal offset from the spine axis in the pelvis delta frame)."""
    F = _dframe(W, BW, pel)
    loc = fk.qrot(fk.qconj(F.q), _sub(p, F.t))
    a = _sub(BW[chest].t, BW[pel].t)                      # spine axis at bind (pelvis frame == world at bind)
    t = loc[2] / a[2]
    ax = _mul(a, max(0.0, min(1.0, t)))
    return t, (loc[0] - ax[0], loc[1] - ax[1]), F


def map_point(c, WD, WT, p, held):
    """Donor bomb position -> target position (torso-proportional, with clearance when held)."""
    t, h, _ = _spine_local(c, c.SD, WD, c.BDw, c.pel_d, c.chest_d, p)
    h = (h[0] * c.k, h[1] * c.k)
    if held:
        t = max(t, T_MIN)
        L = math.hypot(*h)
        if L < c.need:
            h = (h[0] / L * c.need, h[1] / L * c.need) if L > 1e-3 else (0.0, c.need)
        t, h = _clear_body(c, t, h)
    return _from_local(c, WT, t, h)


def _from_local(c, WT, t, h):
    FT = _dframe(WT, c.BTw, c.pel_t)
    a = _sub(c.BTw[c.chest_t].t, c.BTw[c.pel_t].t)
    tc = max(0.0, min(1.0, t))
    loc = (a[0] * tc + h[0], a[1] * tc + h[1], a[2] * t)
    return _add(FT.t, fk.qrot(FT.q, loc))


def place(c, WD, WT, Bd_t, off, ws):
    """Held bomb position: mapped, reachable, clear of the body (lifting it out of skirts)."""
    M = map_point(c, WD, WT, Bd_t, True)
    for _ in range(4):
        M = _reach_fix(c, WT, M, off, ws)
        t, h, _ = _spine_local(c, c.ST, WT, c.BTw, c.pel_t, c.chest_t, M)
        t2, h2 = _clear_body(c, max(t, T_MIN), h)
        if abs(t2 - t) < 1e-3 and abs(math.hypot(*h2) - math.hypot(*h)) < 0.1:
            break
        M = _from_local(c, WT, t2, h2)
    return M


def _clear_body(c, t, h):
    """Keep the bomb (radius R_BOMB) outside the body region the target's own wrists never enter:
    lift it above obstacles below it (skirts), else move it forward."""
    import clear
    L = math.hypot(*h)

    def blocked(t_, L_):
        z = t_ * c.h_t
        lo, hi = int(math.floor((z - R_BOMB) / clear.BIN)), int(math.floor((z + R_BOMB) / clear.BIN))
        return max((c.profile.get(b, 0.0) * 0.9 for b in range(lo, hi + 1)), default=0.0) > L_ - R_BOMB * 0.5
    if not blocked(t, L):
        return t, h
    for k in range(1, 41):                       # lift in small steps, at most to 90% of the spine
        t2 = t + 0.0125 * k
        if t2 > 0.9:
            break
        if not blocked(t2, L):
            return t2, h
    z = t * c.h_t
    lo, hi = int(math.floor((z - R_BOMB) / clear.BIN)), int(math.floor((z + R_BOMB) / clear.BIN))
    need = max((c.profile.get(b, 0.0) * 0.9 for b in range(lo, hi + 1)), default=0.0) + R_BOMB * 0.5
    u = (h[0] / L, h[1] / L) if L > 1e-3 else (0.0, 1.0)
    return t, (u[0] * need, u[1] * need)


def _donor_frame(c, s, f):
    d = c.donor[s]
    return rig.world_at(c.SD, d, min(f, d['frames'] - 1))


def _target_local(c, s, f):
    d = c.body[s]
    P = EC.pose(d, min(f, d['frames'] - 1), rig.bind_of(c.ST))
    return [fk.X(P[j][0], P[j][1]) for j in range(c.ST['nj'])]


def hold_weights(c, s, nframes, bombs):
    """Per hand, per frame: 1 while the donor's wrist is within grip distance of the bomb, ramped."""
    out = {}
    for h in c.hands:
        raw = []
        for f in range(nframes):
            if bombs is None:
                raw.append(0.0); continue
            WD = _donor_frame(c, s, f)
            dist = math.dist(WD[h].t, bombs[min(f, len(bombs) - 1)].t)
            raw.append(1.0 if dist <= 24 else max(0.0, 1 - (dist - 24) / 14))
        out[h] = _ramp(raw)
    return out


def rest_point(c):
    """Target rest spot = mapped donor bomb at HOLD frame 0 (shared by every clip boundary)."""
    pd = c.props['HOLD']
    B0 = BF._bomb_world(c.PS, pd, 0)
    WD = _donor_frame(c, 'HOLD', 0)
    WT = _world(c.ST, _target_local(c, 'HOLD', 0))
    off = {h: _wrist_offset(c, WD, WT, h, B0) for h in c.hands}
    return B0.t, place(c, WD, WT, B0.t, off, {h: 1.0 for h in c.hands if math.dist(WD[h].t, B0.t) <= 24})


def _reach_fix(c, WT, B, wrist_off, ws):
    """Pull B toward the shoulders until every (mostly) holding hand can reach its wrist spot."""
    for _ in range(12):
        moved = False
        for h, w in ws.items():
            if w < 0.5:
                continue
            up, el, hd = c.chain_t[h]
            reach = (math.dist(WT[up].t, WT[el].t) + math.dist(WT[el].t, WT[hd].t)) * 0.97
            v = _sub(_add(B, wrist_off[h]), WT[up].t)
            d = _len(v)
            if d > reach + 1e-3:
                B = _sub(B, _mul(_unit(v), (d - reach) * w))
                moved = True
        if not moved:
            break
    return B


def fit_clip(c, s, rest_d, rest_t):
    body_d = c.body[s]
    nbody = body_d['frames']
    prop = c.props.get(s)
    nprop = prop['frames'] if prop else 0
    bombs_d = [BF._bomb_world(c.PS, prop, f) for f in range(nprop)] if prop else None
    # CATCH: the bomb clip plays over the END of the body clip (every QW character: body = bomb + 17 frames)
    lag = nbody - nprop if (prop and s == 'CATCH' and nbody > nprop) else 0
    nprop_clip = nprop
    if lag:
        bombs_d = [bombs_d[max(0, min(nprop - 1, f - lag))] for f in range(nbody)]
        nprop = nbody
    W = hold_weights(c, s, nbody, bombs_d)
    # ---- 1) bomb path
    bomb = []
    if prop:
        corr_rest = _sub(rest_t, rest_d)
        anchors, pinned = {}, set()
        for f in range(nprop):
            Bd = bombs_d[f].t
            if (s == 'CATCH' and f <= lag) or (s == 'THROW' and f == nprop - 1) or \
                    (s == 'INTRO' and f == 0) or (s == 'OUTRO' and f == nprop - 1):
                anchors[f] = (0.0, 0.0, 0.0); pinned.add(f)
            elif math.dist(Bd, rest_d) < 1.0:
                anchors[f] = corr_rest; pinned.add(f)
            elif f < nbody and max(W[h][f] for h in c.hands) >= 0.999:
                WD = _donor_frame(c, s, f)
                WT = _world(c.ST, _target_local(c, s, f))
                off = {h: _wrist_offset(c, WD, WT, h, bombs_d[f]) for h in c.hands}
                M = place(c, WD, WT, Bd, off, {h: W[h][f] for h in c.hands})
                anchors[f] = _sub(M, Bd)
        for f in (0, nprop - 1):
            if f not in anchors:
                anchors[f] = (0.0, 0.0, 0.0); pinned.add(f)
        for f in list(anchors):
            if f not in pinned and any(abs(f - p) <= 6 for p in pinned):
                del anchors[f]
        keys = sorted(anchors)
        corrs = []
        for f in range(nprop):
            lo = max(k for k in keys if k <= f); hi = min(k for k in keys if k >= f)
            t = 0 if hi == lo else (f - lo) / (hi - lo)
            t = t * t * (3 - 2 * t)
            corrs.append(tuple(a + (b - a) * t for a, b in zip(anchors[lo], anchors[hi])))
        for _ in range(24):
            corrs = [cc if (f in pinned or f == 0 or f == nprop - 1) else
                     tuple((a + 2 * b + d) / 4 for a, b, d in zip(corrs[f - 1], cc, corrs[f + 1]))
                     for f, cc in enumerate(corrs)]
        bomb = [_add(bombs_d[f].t, corrs[f]) for f in range(nprop)]
        bomb = _head_clear(c, s, bomb, pinned)
    # ---- 2) arms
    arm_joints = sorted({j for ch in c.chain_t.values() for j in ch})
    extra = None
    for _pass in (0, 1):
      worst, elbow_fix, swivels = 0.0, 0, {h: [] for h in c.hands}
      frames = []
      deficit = {h: [0.0] * nbody for h in c.hands}
      for f in range(nbody):
          local = _target_local(c, s, f)
          WT = _world(c.ST, local)
          WD = _donor_frame(c, s, f)
          if bomb:
              fb = min(f, nprop - 1)
              Bd = bombs_d[fb]
              Bt = bomb[fb]
              for h in c.hands:
                  w = W[h][f]
                  if w <= 0:
                      continue
                  if getattr(c, 'grip', None):
                      want, R = _palm_grip(c, WD, WT, h, Bd, Bt)
                  else:
                      off = _wrist_offset(c, WD, WT, h, Bd)
                      want = _add(Bt, off)
                      R = _hand_rot(c, WD, WT, h)
                  cur = WT[c.chain_t[h][2]]
                  tgt = _add(cur.t, _mul(_sub(want, cur.t), w))
                  rq = _slerp(cur.q, R, w)
                  ik(c.ST, local, c.chain_t[h], tgt, rq)
                  WT = _world(c.ST, local)
                  if w >= 0.999:
                      worst = max(worst, math.dist(WT[c.chain_t[h][2]].t, want))
          if bomb and _pass == 0:
              for h in c.hands:
                  if W[h][f] > 0.3:
                      fd = _finger_min(c.SD, WD, c.fing_d[h], Bd.t)
                      ft = _finger_min(c.ST, WT, c.fing_t[h], Bt)
                      deficit[h][f] = max(0.0, fd - ft) * W[h][f]
          frames.append(local)
      if not bomb or _pass == 1:
          break
      break                                  # (finger clearance is handled by opening the fingers below)
    new_rot = {j: [] for j in arm_joints}
    # wrists out of the body / skirt where the target's own animations never put them (hands not on the bomb)
    pushed = 0
    import clear
    for h in c.hands:
        hj = c.chain_t[h][2]
        pv = []
        for f, local in enumerate(frames):
            Wf = _world(c.ST, local)
            p = Wf[hj].t
            ax = clear.axis_point(Wf, c.pel_t, c.chest_t, p[2])
            b = int(math.floor((p[2] - Wf[c.pel_t].t[2]) / clear.BIN))
            need = c.profile.get(b)
            if need is not None and b > 0:          # above the hips only the torso itself matters
                need = min(need, c.elbow_min + 4.0)
            dh = math.hypot(p[0] - ax[0], p[1] - ax[1])
            w = W[h][f] if bomb else 0.0
            if need is None or dh >= need * 0.9:
                pv.append((0.0, 0.0, 0.0)); continue
            u = ((p[0] - ax[0]) / dh, (p[1] - ax[1]) / dh, 0.0) if dh > 1e-3 else (0.0, 1.0, 0.0)
            pv.append(_mul(u, (need * 0.9 - dh) * (1 - w)))
        raw_m = [_len(v) for v in pv]
        dirs = list(pv)
        for _ in range(80):
            dirs = [dirs[i] if i in (0, len(dirs) - 1) else
                    tuple((x + 2 * a + y) / 4 for x, a, y in zip(dirs[i - 1], dirs[i], dirs[i + 1]))
                    for i in range(len(dirs))]
        env = list(raw_m)
        for _ in range(6):                     # smooth envelope that stays above the needed push
            env = [max(m, e) for m, e in zip(raw_m, env)]
            for _ in range(4):
                env = [env[i] if i in (0, len(env) - 1) else (env[i - 1] + 2 * env[i] + env[i + 1]) / 4
                       for i in range(len(env))]
        env = [max(m, e) for m, e in zip(raw_m, env)]
        pv = [_mul(_unit(dv), e) if _len(dv) > 1e-6 else _mul(_unit(rv), e) if _len(rv) > 1e-6 else (0.0, 0.0, 0.0)
              for dv, rv, e in zip(dirs, pv, env)]
        for f, local in enumerate(frames):
            if _len(pv[f]) > 0.05:
                Wf = _world(c.ST, local)
                ik(c.ST, local, c.chain_t[h], _add(Wf[hj].t, pv[f]), Wf[hj].q)
                pushed += 1
    # elbows off the body: swivel each arm about its shoulder-wrist axis (smoothed in time)
    for h in c.hands:
        angs = []
        prev = 0.0
        for f, local in enumerate(frames):
            a = _elbow_swivel(c, local, c.chain_t[h], prev)
            angs.append(a)
            if abs(a) > 1e-4:
                prev = a
        sm = list(angs)
        for _ in range(16):
            sm = [sm[i] if i in (0, len(sm) - 1) else (sm[i - 1] + 2 * sm[i] + sm[i + 1]) / 4 for i in range(len(sm))]
        for f, local in enumerate(frames):
            if abs(sm[f]) > 1e-4:
                _apply_swivel(c.ST, local, c.chain_t[h], sm[f])
                elbow_fix += 1
        swivels[h] = max((abs(a) for a in sm), default=0.0)
    # hands: tilt at the wrist so the (longer) fingers sit no deeper in the bomb than the donor's
    fing_open = {}
    if bomb and getattr(c, 'grip', None):
        bT = rig.bind_of(c.ST)
        for h in c.hands:
            js = c.fing_t[h]
            al = []
            for f, local in enumerate(frames):
                if W[h][f] <= 0.05:
                    al.append(0.0); continue
                Bt = bomb[min(f, nprop - 1)]
                best = 1.0
                for k in range(0, 11):
                    a = k / 10
                    trial = list(local)
                    for j in js:
                        trial[j] = fk.X(fk.qnorm(_slerp(local[j].q, bT[j][0], a)), local[j].t)
                    if _finger_min(c.ST, _world(c.ST, trial), js, Bt) >= R_BOMB - 0.5:
                        best = a; break
                al.append(best * W[h][f])
            al = _envelope(al)
            for f, local in enumerate(frames):
                if al[f] > 0.01:
                    for j in js:
                        local[j] = fk.X(fk.qnorm(_slerp(local[j].q, bT[j][0], al[f])), local[j].t)
            fing_open[h] = round(max(al, default=0.0), 2)
            for j in js:
                if j not in new_rot:
                    new_rot[j] = []
    elif bomb:
        for h in c.hands:
            hj = c.chain_t[h][2]
            js = c.fing_t[h]
            tips = [j for j in js if not any(c.ST['parent'][k] == j for k in range(c.ST['nj']))]
            th, axes = [], []
            shorts = [0.0] * len(frames)
            for f, local in enumerate(frames):
                if deficit[h][f] <= 0.3:
                    th.append(0.0); axes.append(None); continue
                Bt = bomb[min(f, nprop - 1)]
                need = _finger_min(c.SD, _donor_frame(c, s, f), c.fing_d[h], bombs_d[min(f, nprop - 1)].t) - 0.5
                Wf = _world(c.ST, local)
                wp = Wf[hj].t
                v = _sub(tuple(sum(Wf[t].t[i] for t in tips) / len(tips) for i in range(3)), wp)
                r = _sub(Bt, wp)
                ax = _cross(r, v)
                if _len(ax) < 1e-6:
                    th.append(0.0); axes.append(None); continue
                ax = _unit(ax)
                best, short = math.radians(26), 0.0
                for k in range(1, 14):
                    t = math.radians(2 * k)
                    trial = list(local)
                    _tilt(c.ST, trial, hj, ax, t)
                    fm = _finger_min(c.ST, _world(c.ST, trial), js, Bt)
                    if fm >= need:
                        best = t; break
                    short = need - fm
                else:
                    shorts[f] = 1.8 * short * W[h][f]
                th.append(best * W[h][f]); axes.append(ax)
            env = _envelope(th)
            last = None
            for f, local in enumerate(frames):
                ax = axes[f] or last
                if axes[f]:
                    last = axes[f]
                if env[f] > 1e-3 and ax:
                    _tilt(c.ST, local, hj, ax, env[f])
            out = _envelope(shorts)
            for f, local in enumerate(frames):
                if out[f] > 0.05:
                    Wf = _world(c.ST, local)
                    Bt = bomb[min(f, nprop - 1)]
                    u = _unit(_sub(Wf[hj].t, Bt))
                    ik(c.ST, local, c.chain_t[h], _add(Wf[hj].t, _mul(u, out[f])), Wf[hj].q)
            fing_open[h] = (round(math.degrees(max(env, default=0.0))), round(max(out, default=0.0), 1))
            for j in c.chain_t[h]:
                if j not in new_rot:
                    new_rot[j] = []
            if hj not in new_rot:
                new_rot[hj] = []
    # head: tilt the neck away where the head still meets the bomb (e.g. a nod after the bomb has settled)
    neck_tilt = 0.0
    if bomb:
        hr = min(c.head_t, key=lambda j: _depth_of(c.ST, j))
        nk = c.ST['parent'][hr]
        th, axes = [], []
        for f, local in enumerate(frames):
            Bt = bomb[min(f, nprop - 1)]
            Wf = _world(c.ST, local)
            j = min(c.head_t, key=lambda k: math.dist(Wf[k].t, Bt))
            d = math.dist(Wf[j].t, Bt)
            if d >= HEAD_CLEAR - 1.0 or nk is None:
                th.append(0.0); axes.append(None); continue
            ax = _cross(_sub(Bt, Wf[nk].t), _sub(Wf[j].t, Wf[nk].t))
            if _len(ax) < 1e-6:
                th.append(0.0); axes.append(None); continue
            ax = _unit(ax)
            best = math.radians(30)
            for k in range(1, 16):
                t = math.radians(2 * k)
                trial = list(local)
                _tilt(c.ST, trial, nk, ax, t)
                Wt = _world(c.ST, trial)
                if min(math.dist(Wt[q].t, Bt) for q in c.head_t) >= HEAD_CLEAR - 1.0:
                    best = t; break
            th.append(best); axes.append(ax)
        env = _envelope(th)
        last = None
        for f, local in enumerate(frames):
            if axes[f]:
                last = axes[f]
            ax = axes[f] or last
            if env[f] > 1e-3 and ax:
                _tilt(c.ST, local, nk, ax, env[f])
        neck_tilt = round(math.degrees(max(env, default=0.0)))
        if neck_tilt and nk not in new_rot:
            new_rot[nk] = []
    for local in frames:
        for j in new_rot:
            new_rot[j].append(local[j].q)
    # ---- 3) write the body clip
    d = dict(body_d)
    lists = {k: list(v) for k, v in body_d['lists'].items()}
    const = {k: list(v) for k, v in body_d['const'].items()}
    anim = {k: [list(x) for x in v] for k, v in body_d['anim'].items()}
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
    root = c.jm[min(c.jm)] if c.jm else 0
    t_all = {j for j in range(c.ST['nj']) if j != root and c.ST['parent'][j] is not None}
    fstats = face_limit(d, c.ST, c.face, *c.face_ranges, T_all=t_all)
    body = EC.write(EC.resplit(d))
    pclip = None
    if prop:
        pd = dict(prop); pd['anim'] = dict(prop['anim'])
        assert prop['lists']['aT'] == [0]
        pd['anim']['aT'] = [[EC.Key(f, struct.pack('>3f', *bomb[f + lag])) for f in range(nprop_clip)]]
        pclip = EC.write(EC.resplit(pd))
    step = max((math.dist(bomb[i], bomb[i + 1]) for i in range(len(bomb) - 1)), default=0)
    return body, pclip, dict(frames=nbody, worst_grip=round(worst, 2), max_bomb_step=round(step, 1),
                             elbow_swivel_deg={h: round(math.degrees(a)) for h, a in swivels.items()},
                             face=fstats, wrist_pushed=pushed, fingers_open=fing_open, neck_tilt=neck_tilt)


def _depth_of(S, j):
    k = 0
    while S['parent'][j] is not None:
        j = S['parent'][j]; k += 1
    return k


def _tilt(S, local, j, axis, ang):
    """Rotate joint j by ang about a world axis (keeps its position)."""
    W = _world(S, local)
    p = S['parent'][j]
    rq = (math.sin(ang / 2) * axis[0], math.sin(ang / 2) * axis[1], math.sin(ang / 2) * axis[2], math.cos(ang / 2))
    wq = fk.qnorm(fk.qmul(rq, W[j].q))
    lq = fk.qmul(fk.qconj(W[p].q), wq) if p is not None else wq
    local[j] = fk.X(fk.qnorm(lq), local[j].t)


def _finger_min(S, W, js, p):
    return min((math.dist(W[j].t, p) for j in js), default=99.0)


def _envelope(raw, passes=6):
    env = list(raw)
    for _ in range(passes):
        env = [max(m, e) for m, e in zip(raw, env)]
        for _ in range(4):
            env = [env[i] if i in (0, len(env) - 1) else (env[i - 1] + 2 * env[i] + env[i + 1]) / 4
                   for i in range(len(env))]
    return [max(m, e) for m, e in zip(raw, env)]


HEAD_CLEAR = 24.0     # bomb centre to any head/face joint (bomb radius ~12 + face)


def _head_clear(c, s, bomb, pinned):
    """Move the bomb away from the target's head where it gets closer than HEAD_CLEAR (smooth in time)."""
    n = len(bomb)
    push = []
    for f in range(n):
        WT = _world(c.ST, _target_local(c, s, min(f, c.body[s]['frames'] - 1)))
        best = min(c.head_t, key=lambda j: math.dist(WT[j].t, bomb[f]))
        d = math.dist(WT[best].t, bomb[f])
        if d >= HEAD_CLEAR or f in (0, n - 1) or f in pinned and s == 'CATCH' and f < n // 2:
            push.append((0.0, 0.0, 0.0)); continue
        u = _unit(_sub(bomb[f], WT[best].t)) if d > 1e-3 else (0.0, 1.0, 0.0)
        push.append(_mul(u, HEAD_CLEAR - d))
    mags = _envelope([_len(p) for p in push])
    dirs = list(push)
    for _ in range(40):
        dirs = [dirs[i] if i in (0, n - 1) else tuple((x + 2 * a + y) / 4 for x, a, y in zip(dirs[i - 1], dirs[i], dirs[i + 1]))
                for i in range(n)]
    out = []
    for f in range(n):
        if f in (0, n - 1) or mags[f] < 0.05 or _len(dirs[f]) < 1e-6:
            out.append(bomb[f])
        else:
            out.append(_add(bomb[f], _mul(_unit(dirs[f]), mags[f])))
    return out

# ---------------------------------------------------------------- palm grip (palms on the bomb, fingers along it)
def _mat_to_q(m):
    """3x3 rotation (rows) -> quaternion (x, y, z, w)."""
    (a, b, c), (d, e, f), (g, h, i) = m
    tr = a + e + i
    if tr > 0:
        s = math.sqrt(tr + 1.0) * 2
        return fk.qnorm(((h - f) / s, (c - g) / s, (d - b) / s, 0.25 * s))
    if a > e and a > i:
        s = math.sqrt(1.0 + a - e - i) * 2
        return fk.qnorm((0.25 * s, (b + d) / s, (c + g) / s, (h - f) / s))
    if e > i:
        s = math.sqrt(1.0 + e - a - i) * 2
        return fk.qnorm(((b + d) / s, 0.25 * s, (f + h) / s, (c - g) / s))
    s = math.sqrt(1.0 + i - a - e) * 2
    return fk.qnorm(((c + g) / s, (f + h) / s, 0.25 * s, (d - b) / s))


def _basis(n, f):
    n = _unit(n)
    f = _unit(_sub(f, _mul(n, _dot(f, n))))
    return n, f, _cross(n, f)


def _hand_geom(S, BW, hj):
    """Hand-local finger direction, side axis (index->pinky), palm centre; thumb and finger bases."""
    kids = [k for k, p in enumerate(S['parent']) if p == hj]
    X = BW[hj]
    loc = lambda p: fk.qrot(fk.qconj(X.q), _sub(p, X.t))
    base = {k: loc(BW[k].t) for k in kids}
    mean = _unit(tuple(sum(v[i] for v in base.values()) for i in range(3)))
    thumb = min(kids, key=lambda k: _dot(_unit(base[k]), mean))
    fingers = [k for k in kids if k != thumb]
    fdir = _unit(tuple(sum(base[k][i] for k in fingers) for i in range(3)))
    a, b = max(((x, y) for x in fingers for y in fingers if x < y), key=lambda p: math.dist(base[p[0]], base[p[1]]))
    pc = _mul(tuple(sum(base[k][i] for k in fingers) / len(fingers) for i in range(3)), 0.55)
    return dict(fdir=fdir, side=(a, b), pc=pc, thumb=thumb, fingers=fingers, base=base)


def setup_palm_grip(c):
    """Per hand: target palm normal (hand-local, pointing out of the palm) with its sign taken from the donor
    (the bomb lies on the palm side of the donor's holding hand)."""
    c.grip = {}
    for h in c.hands:
        ht = c.jm[h]
        gd = _hand_geom(c.SD, c.BDw, h)
        gt = _hand_geom(c.ST, c.BTw, ht)
        a, b = gd['side']
        nd = _unit(_cross(_sub(gd['base'][a], gd['base'][b]), gd['fdir']))
        # sign from donor HOLD frames where the hand holds the bomb
        sgn = 0.0
        pd = c.props['HOLD']
        for f in range(0, pd['frames'], 4):
            WD = _donor_frame(c, 'HOLD', f)
            B = BF._bomb_world(c.PS, pd, f).t
            if math.dist(WD[h].t, B) > 24:
                continue
            v = fk.qrot(fk.qconj(WD[h].q), _sub(B, WD[h].t))
            sgn += _dot(v, nd)
        sgn = 1.0 if sgn >= 0 else -1.0
        ta, tb = c.jm.get(a), c.jm.get(b)
        if ta in gt['base'] and tb in gt['base']:
            nt = _unit(_cross(_sub(gt['base'][ta], gt['base'][tb]), gt['fdir']))
        else:
            ta, tb = gt['side']
            nt = _unit(_cross(_sub(gt['base'][ta], gt['base'][tb]), gt['fdir']))
        c.grip[h] = dict(n=_mul(nt, sgn), f=gt['fdir'], pc=gt['pc'], nd=_mul(nd, sgn), fd=gd['fdir'],
                         pcd=gd['pc'], fingers=[j for j in c.fing_t[h]])


PALM_GAP = 2.0       # palm centre this far outside the bomb surface (palm thickness)
CRADLE_DEG = 40.0    # palms this far below the bomb's equator


def _palm_grip(c, WD, WT, h, Bd, Bt):
    """Wrist position + world rotation that put the palm on the bomb's surface facing its centre; the side
    of the bomb and the finger direction follow the donor's hand."""
    g = c.grip[h]
    FD = _dframe(WD, c.BDw, c.pel_d)
    FT = _dframe(WT, c.BTw, c.pel_t)
    rq = fk.qmul(FT.q, fk.qconj(FD.q))
    Xd = WD[h]
    palm_d = _add(Xd.t, fk.qrot(Xd.q, g['pcd']))
    u = _unit(fk.qrot(rq, _sub(palm_d, Bd.t)))                 # side of the bomb the palm is on (donor)
    uh = (u[0], u[1], 0.0)
    if _len(uh) > 0.2:                                            # cradle: lower side, fingers pointing up
        uh = _unit(uh)
        a = math.radians(CRADLE_DEG)
        u = _unit((uh[0] * math.cos(a), uh[1] * math.cos(a), -math.sin(a)))
        fw = (0.0, 0.0, 1.0)
    else:
        fw = fk.qrot(rq, fk.qrot(Xd.q, g['fd']))
        if abs(_dot(_unit(fw), u)) > 0.95:
            fw = (0.0, 0.0, 1.0)
    W = _basis(_mul(u, -1.0), fw)                                # palm faces the centre, fingers tangent
    Lb = _basis(g['n'], g['f'])
    M = [[sum(W[k][r] * Lb[k][col] for k in range(3)) for col in range(3)] for r in range(3)]
    q = _mat_to_q(M)
    palm = _add(Bt, _mul(u, R_BOMB + PALM_GAP))
    wrist = _sub(palm, fk.qrot(q, g['pc']))
    return wrist, q


def _wrist_offset(c, WD, WT, h, Bd):
    """Donor wrist relative to the bomb, turned into the target's torso frame, lengthened for hand size."""
    if getattr(c, 'grip', None):                  # palm grip: wrist spot relative to the bomb centre
        return _palm_grip(c, WD, WT, h, Bd, (0.0, 0.0, 0.0))[0]
    off = _sub(WD[h].t, Bd.t)
    FD = _dframe(WD, c.BDw, c.pel_d)
    FT = _dframe(WT, c.BTw, c.pel_t)
    rq = fk.qmul(FT.q, fk.qconj(FD.q))
    off = fk.qrot(rq, off)
    L = _len(off)
    return _mul(off, (L + c.hlen[h] * 0.5) / L) if L > 1e-6 else off


def _hand_rot(c, WD, WT, h):
    FD = _dframe(WD, c.BDw, c.pel_d)
    FT = _dframe(WT, c.BTw, c.pel_t)
    rq = fk.qmul(FT.q, fk.qconj(FD.q))
    return fk.qnorm(fk.qmul(rq, fk.qmul(WD[h].q, fk.qconj(c.A[h]))))


def ik(S, local, chain, target, hand_q):
    """Two-bone IK on (upper, elbow, hand): wrist to target, hand to world rotation hand_q."""
    upper, elbow, hand = chain
    W = _world(S, local)
    s, e, hpos = W[upper].t, W[elbow].t, W[hand].t
    a, b = _len(_sub(e, s)), _len(_sub(hpos, e))
    cc = max(abs(a - b) + 1e-3, min(a + b - 1e-3, _len(_sub(target, s))))
    cur = math.acos(max(-1, min(1, _dot(_unit(_sub(s, e)), _unit(_sub(hpos, e))))))
    want = math.acos(max(-1, min(1, (a * a + b * b - cc * cc) / (2 * a * b))))
    axis = _unit(_cross(_sub(s, e), _sub(hpos, e)))
    if _len(axis) > 0.5 and abs(want - cur) > 1e-6:
        _set_world_rot(S, local, W, elbow, fk.qnorm(fk.qmul(_axis_angle(axis, want - cur), W[elbow].q)))
        W = _world(S, local)
    rot = _from_to(_sub(W[hand].t, s), _sub(target, s))
    _set_world_rot(S, local, W, upper, fk.qnorm(fk.qmul(rot, W[upper].q)))
    W = _world(S, local)
    _set_world_rot(S, local, W, hand, hand_q)


def _elbow_dist(c, W, elbow):
    d, t, _ = _seg_h(W[elbow].t, W[c.pel_t].t, W[c.chest_t].t)
    return d if 0.0 < t < 1.0 else 1e9


def _elbow_swivel(c, local, chain, prev=0.0):
    """Smallest swivel angle (radians) that keeps the elbow at least elbow_min from the spine axis
    (same turning direction as the previous frame when possible)."""
    W = _world(c.ST, local)
    upper, elbow, hand = chain
    if _elbow_dist(c, W, elbow) >= c.elbow_min:
        return 0.0
    best = (_elbow_dist(c, W, elbow), 0.0)
    order = (1, -1) if prev >= 0 else (-1, 1)
    for k in range(1, 10):
        for sgn in order:
            a = sgn * math.radians(10 * k)
            loc = list(local)
            _apply_swivel(c.ST, loc, chain, a)
            dd = _elbow_dist(c, _world(c.ST, loc), elbow)
            if dd >= c.elbow_min:
                return a
            if dd > best[0]:
                best = (dd, a)
    return best[1]


def _apply_swivel(S, local, chain, a):
    upper, elbow, hand = chain
    W = _world(S, local)
    hand_q = W[hand].q
    axis = _unit(_sub(W[hand].t, W[upper].t))
    if _len(axis) < 0.5:
        return
    _set_world_rot(S, local, W, upper, fk.qnorm(fk.qmul(_axis_angle(axis, a), W[upper].q)))
    W = _world(S, local)
    _set_world_rot(S, local, W, hand, hand_q)
