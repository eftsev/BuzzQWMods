"""Over the Edge clips loaned from any donor, retargeted onto any built costume (2026-12-12).

Generalises ote.py (Razor -> Stevie, hand-made joint map): the joint map and the rig constants come from
ote_map.automap / ote_params. Same method as ote.retarget: world-space bone directions + bind correction, hips
kept at the donor's seat while off its feet, lowered/raised while standing so the feet stay on the floor, IK hands
to the donor's hand positions.

PROP: a held prop rides in a hand like the donor's prop (Knight's sword -> Rockelle's club): each frame the target
prop joint is put where the donor's prop is relative to the donor's holding wrist (moved into the target wrist's
frame, scaled by height), pointing its long axis where the donor prop's long axis points.
"""
import struct

import numpy as np

import edgeclip as EC
import fk
import rig
import ote
import ote_map as OM
from bombfit import bind_correction, ik_hand

SUFFIXES = ote.SUFFIXES
RAZOR_H, RAZOR_ANK = 170.66, 12.47          # ote.py's floor constants were tuned on Razor


def _from_to(a, b):
    a = a / np.linalg.norm(a)
    b = b / np.linalg.norm(b)
    c = np.cross(a, b)
    d = float(a @ b)
    if d < -0.9999:
        ax = np.cross(a, [1, 0, 0])
        if np.linalg.norm(ax) < 1e-6:
            ax = np.cross(a, [0, 1, 0])
        ax /= np.linalg.norm(ax)
        return (ax[0], ax[1], ax[2], 0.0)
    q = np.array([c[0], c[1], c[2], 1 + d])
    q /= np.linalg.norm(q)
    return tuple(q)


def _hand_frame(W, w, th, fs):
    p = np.array(W[w].t)
    base = np.mean([W[j].t for j in fs], 0)
    x = base - p
    x /= np.linalg.norm(x)
    y = np.array(W[th].t) - base
    y -= x * (y @ x)
    y /= np.linalg.norm(y)
    return np.c_[x, y, np.cross(x, y)]


def _mat_q(R):
    t = np.trace(R)
    if t > 0:
        s_ = np.sqrt(t + 1) * 2
        q = ((R[2, 1] - R[1, 2]) / s_, (R[0, 2] - R[2, 0]) / s_, (R[1, 0] - R[0, 1]) / s_, s_ / 4)
    else:
        i = int(np.argmax(np.diag(R)))
        j, k = (i + 1) % 3, (i + 2) % 3
        s_ = np.sqrt(1 + R[i, i] - R[j, j] - R[k, k]) * 2
        q = [0, 0, 0, 0]
        q[i] = s_ / 4
        q[j] = (R[j, i] + R[i, j]) / s_
        q[k] = (R[k, i] + R[i, k]) / s_
        q[3] = (R[k, j] - R[j, k]) / s_
    q = np.array(q)
    return tuple(q / np.linalg.norm(q))


def _from_to_q(a, b):
    a = np.array(a, float); b = np.array(b, float)
    a /= np.linalg.norm(a); b /= np.linalg.norm(b)
    c = np.cross(a, b); d = float(a @ b)
    if d < -0.999999:
        ax = np.cross(a, (1, 0, 0) if abs(a[0]) < 0.9 else (0, 1, 0))
        ax /= np.linalg.norm(ax)
        return (ax[0], ax[1], ax[2], 0.0)
    q = np.array([c[0], c[1], c[2], 1 + d])
    q /= np.linalg.norm(q)
    return tuple(q)


def _slerp(a, b, k):
    a, b = np.array(a, float), np.array(b, float)
    if a @ b < 0:
        b = -b
    d = min(1.0, float(a @ b))
    th = np.arccos(d)
    if th < 1e-5:
        q = a + k * (b - a)
    else:
        q = (np.sin((1 - k) * th) * a + np.sin(k * th) * b) / np.sin(th)
    return tuple(q / np.linalg.norm(q))


def prop_axis(emo, joint):
    """(tip direction in the joint's bind-world frame) from the vertices this joint dominates."""
    import graft
    from tvcommon import U16, U32
    L, sb, recs, *_ = graft._seg_info(emo)
    pts = []
    for r in recs:
        nv = U16(r, 8)
        p0, w0 = sb + U32(r, 0x18), sb + U32(r, 0x40)
        pos = np.frombuffer(emo[p0:p0 + 12 * nv], '>f4').reshape(nv, 3).astype(float)
        sk = np.frombuffer(emo[w0:w0 + 8 * nv], np.uint8).reshape(nv, 4, 2)
        js = graft._joints_of(r)
        for v in range(nv):
            k = sk[v, :, 0].argmax()
            if sk[v, k, 1] < len(js) and js[sk[v, k, 1]] == joint:
                pts.append(pos[v])
    pts = np.array(pts)
    return pts


def _long_axis(pts, origin):
    c = pts - pts.mean(0)
    ax = np.linalg.svd(c, full_matrices=False)[2][0]
    proj = (pts - origin) @ ax
    return ax if abs(proj.max()) >= abs(proj.min()) else -ax       # towards the far end (blade tip / club head)


def retarget(c, SD, ST, jm, prm, report=None, prop=None, user_const=None, ik_offset=None, damp=None, hand_fix=None, clamp=None, hand_align=None, seat_scale=None, neck_share=None, donor_fix=None, hand_dir=None, contact=None):
    d = EC.decode(c)
    inv = {t: s_ for s_, t in jm.items()}
    bD, bT = rig.bind_of(SD), rig.bind_of(ST)
    BDw = fk.world(SD['parent'], [fk.X(b[0], b[1]) for b in bD])
    BTw = fk.world(ST['parent'], [fk.X(b[0], b[1]) for b in bT])
    C = bind_correction(SD, ST, jm, BDw, BTw)
    rt = jm[prm['pelvis']]
    above = []                                       # joints above the target pelvis (Music Quiz rigs): kept at bind
    j = ST['parent'][rt]
    while j is not None:
        above.append(j)
        j = ST['parent'][j]
    Wabove = BTw[ST['parent'][rt]] if above else fk.X((0, 0, 0, 1), (0, 0, 0))
    nf = d['frames']
    hD = max(w.t[2] for w in BDw) - min(w.t[2] for w in BDw)
    k = hD / RAZOR_H
    a0 = prm['donor_ank0']
    floor_min = a0 - (RAZOR_ANK - ote.FLOOR_MIN) * k
    band = (a0 + (ote.STAND_BAND[0] - RAZOR_ANK) * k, a0 + (ote.STAND_BAND[1] - RAZOR_ANK) * k)
    donor_ank0 = min(BDw[a].t[2] for a in prm['ank_d'])
    target_ank0 = min(BTw[a].t[2] for a in prm['ank_t'])
    locals_, WDs = [], []
    for f in range(nf):
        WD = rig.world_at(SD, d, f)
        if donor_fix:                                   # callable(f, WD) -> WD: edit the donor pose first
            WD = donor_fix(f, WD)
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
                seat = np.mean([WD[a].t for a in prm['hips_d']], 0)
                if seat_scale:                       # donor much shorter/taller: seat height scaled
                    seat = np.array([seat[0], seat[1], seat[2] * seat_scale])
                own = np.mean([BTw[a].t for a in prm['hips_t']], 0) - np.array(BTw[rt].t)
                wq = fk.qmul(Wabove.q, local[t].q)                  # pelvis world rotation
                wt = seat - np.array(fk.qrot(wq, tuple(own)))
                local[t] = fk.X(local[t].q, Wabove.inv().apply(tuple(wt)))
            WT[t] = local[t] if p is None else WT[p] * local[t]
        locals_.append((local, WT))
        WDs.append(WD)
    dank = np.array([min(W[a].t[2] for a in prm['ank_d']) for W in WDs])
    tank = np.array([min(WT[a].t[2] for a in prm['ank_t']) for _, WT in locals_])
    stand_off = (dank - donor_ank0) - (tank - target_ank0)
    w = np.clip((band[1] - dank) / (band[1] - band[0]), 0, 1) * (dank > floor_min)
    w = ote._smooth(w)
    dz = w * stand_off
    rots = {t: [] for t in inv}
    if neck_share:
        for j in neck_share[0]:
            rots.setdefault(j, [])
    trans = []
    if prop and prop.get('grip') is not None:
        pt = prop['target']
        rots.setdefault(pt, [])
    elif prop:
        pd, pt, wd, wt = prop['donor'], prop['target'], prop['donor_wrist'], prop['target_wrist']
        rots.setdefault(pt, [])
        Cw = fk.qmul(fk.qconj(BTw[wt].q), BDw[wd].q)          # donor-wrist frame -> target-wrist frame
        u_d = np.array(fk.qrot(fk.qconj(BDw[pd].q), tuple(prop['axis_d'])))   # tip dir in the donor prop's frame
        hT = max(x.t[2] for x in BTw) - min(x.t[2] for x in BTw)
        sc = hT / hD
    for f, (local, _) in enumerate(locals_):
        tt = local[rt].t
        up = fk.qrot(fk.qconj(Wabove.q), (0, 0, dz[f]))       # world-up lift in the pelvis parent's frame
        local[rt] = fk.X(local[rt].q, (tt[0] + up[0], tt[1] + up[1], tt[2] + up[2]))
        for dw, chain in prm['arms']:
            tgt_w = np.array(WDs[f][dw].t) + (ik_offset[f] if ik_offset is not None else 0)
            ik_hand(ST, local, chain, tuple(tgt_w))
        if damp:                                        # {joint: k}: local rotation k of the way from bind
            for t, k in damp.items():
                local[t] = fk.X(_slerp(bT[t][0], local[t].q, k), local[t].t)
        if hand_align:                                  # palm frame from hand geometry, matched to the donor's
            for (dw, dth, dfs), (tw, tth, tfs) in hand_align:
                WT = fk.world(ST['parent'], local)
                FD = _hand_frame(WDs[f], dw, dth, dfs)
                FT = _hand_frame(WT, tw, tth, tfs)
                Rm = FD @ FT.T
                qr = _mat_q(Rm)
                qw = fk.qnorm(fk.qmul(qr, WT[tw].q))
                pq = WT[ST['parent'][tw]].q
                local[tw] = fk.X(fk.qnorm(fk.qmul(fk.qconj(pq), qw)), local[tw].t)
        if hand_dir:                                    # forearm->hand bend copied from the donor (wrist kink)
            for (de, dw, dfs), (te, tw, tfs) in hand_dir:
                WT = fk.world(ST['parent'], local)
                WDf = WDs[f]
                fa_d = np.array(WDf[dw].t) - WDf[de].t
                hd_d = np.mean([WDf[j].t for j in dfs], 0) - WDf[dw].t
                fa_t = np.array(WT[tw].t) - WT[te].t
                hd_t = np.mean([WT[j].t for j in tfs], 0) - WT[tw].t
                want = np.array(fk.qrot(_from_to_q(fa_d, fa_t), tuple(hd_d)))
                r = _from_to_q(hd_t, want)
                qw = fk.qnorm(fk.qmul(r, WT[tw].q))
                pq = WT[ST['parent'][tw]].q
                local[tw] = fk.X(fk.qnorm(fk.qmul(fk.qconj(pq), qw)), local[tw].t)
        if contact:                                     # palm onto the bomb sphere: face its centre, sit on its surface
            cen, rad = contact['centres'][f], contact['radius']
            for (tw, tfs, sgn, wts) in contact['hands']:
                cw = wts[f]
                if cw <= 0 or cen is None:
                    continue
                chain = next(ch for _, ch in prm['arms'] if ch[2] == tw)
                for _ in range(3):
                    WT = fk.world(ST['parent'], local)
                    wp = np.array(WT[tw].t)
                    base = np.mean([WT[j].t for j in tfs], 0)
                    pc = (wp + base) / 2
                    x = base - wp
                    x /= np.linalg.norm(x)
                    y = np.array(WT[contact['thumb'][tw]].t) - base
                    y -= x * (y @ x)
                    y /= np.linalg.norm(y)
                    n = sgn * np.cross(x, y)                 # palm normal (out of the palm)
                    u = np.array(cen) - pc
                    u /= np.linalg.norm(u)
                    r = _slerp((0, 0, 0, 1), _from_to_q(n, u), cw)
                    qw = fk.qnorm(fk.qmul(r, WT[tw].q))
                    pq = WT[ST['parent'][tw]].q
                    local[tw] = fk.X(fk.qnorm(fk.qmul(fk.qconj(pq), qw)), local[tw].t)
                    WT = fk.world(ST['parent'], local)
                    wp = np.array(WT[tw].t)
                    pc = (wp + np.mean([WT[j].t for j in tfs], 0)) / 2
                    v = pc - cen
                    want = np.array(cen) + v / np.linalg.norm(v) * rad
                    ik_hand(ST, local, chain, tuple(wp + (want - pc) * cw))
        if neck_share:                                  # (neck joints, head): head's bend spread over the neck
            necks, hd = neck_share
            WT = fk.world(ST['parent'], local)
            Wh = WT[hd]
            n = len(necks) + 1
            for i, nj in enumerate(necks):
                WT = fk.world(ST['parent'], local)
                pw = WT[ST['parent'][nj]]
                # head world if this neck stayed at bind and everything below the head followed
                rest = pw * fk.X(local[nj].q, local[nj].t)
                chain = rest
                for k in necks[i + 1:] + [hd]:
                    chain = chain * fk.X(local[k].q if k != hd else bT[k][0], local[k].t)
                R = fk.qmul(Wh.q, fk.qconj(chain.q))
                Rk = _slerp((0, 0, 0, 1), R, 1.0 / (n - i))
                nw = fk.qnorm(fk.qmul(Rk, rest.q))
                local[nj] = fk.X(fk.qnorm(fk.qmul(fk.qconj(pw.q), nw)), local[nj].t)
            WT = fk.world(ST['parent'], local)
            ph = WT[ST['parent'][hd]]
            local[hd] = fk.X(fk.qnorm(fk.qmul(fk.qconj(ph.q), Wh.q)), local[hd].t)
        if clamp:                                       # {joint: max degrees from bind}: target's own range
            for t, lim in clamp.items():
                qb = np.array(bT[t][0], float)
                qa = np.array(local[t].q, float)
                a_ = np.degrees(2 * np.arccos(min(1.0, abs(float(qa @ qb)))))
                if a_ > lim:
                    local[t] = fk.X(_slerp(bT[t][0], local[t].q, lim / a_), local[t].t)
        if hand_fix:                                    # {joint: local quaternion}: fixed hand/finger pose
            for t, q in hand_fix.items():
                local[t] = fk.X(q, local[t].t)
        if prop and prop.get('grip') is not None:       # own grip: prop rigid in the target's hand
            WT = fk.world(ST['parent'], local)
            Wc = WT[prop['target_wrist']] * prop['grip']
            par = ST['parent'][pt]
            Wp = WT[par] if par is not None else fk.X((0, 0, 0, 1), (0, 0, 0))
            Lc = Wp.inv() * Wc
            local[pt] = fk.X(fk.qnorm(Lc.q), Lc.t)
            prop.setdefault('trans', {}).setdefault(f, Lc.t)
        elif prop:
            WT = fk.world(ST['parent'], local)
            WD = WDs[f]
            rel = WD[wd].inv() * WD[pd]
            pos = WT[wt].apply(fk.qrot(Cw, tuple(np.array(rel.t) * sc)))
            dir_w = np.array(fk.qrot(WD[pd].q, tuple(u_d)))                       # donor tip, world
            dir_w = fk.qrot(WT[wt].q, fk.qrot(Cw, fk.qrot(fk.qconj(WD[wd].q), tuple(dir_w))))
            qw = fk.qnorm(fk.qmul(_from_to(np.array(prop['axis_t']), np.array(dir_w)), BTw[pt].q))
            par = ST['parent'][pt]
            Wp = WT[par] if par is not None else fk.X((0, 0, 0, 1), (0, 0, 0))
            lq = fk.qnorm(fk.qmul(fk.qconj(Wp.q), qw))
            lt = Wp.inv().apply(tuple(pos))
            local[pt] = fk.X(lq, lt)
            prop.setdefault('trans', {}).setdefault(f, lt)
        for t in rots:
            rots[t].append(local[t].q)
        trans.append(local[rt].t)
    if report is not None:
        report.update(frames=nf, stand_frames=int((w > 0.5).sum()),
                      dz=(round(float(dz.min()), 1), round(float(dz.max()), 1)))
    lists = {kk: [] for kk in EC.KINDS}
    const = {kk: [] for kk in ('cR', 'cT', 'cS', 'cU')}
    anim = {kk: [] for kk in ('aR', 'aT', 'aS', 'aU')}
    for t in sorted(rots):
        lists['aR'].append(t)
        anim['aR'].append([EC.Key(f, EC.enc48(q)) for f, q in enumerate(rots[t])])
    lists['aT'] = [rt]
    anim['aT'] = [[EC.Key(f, struct.pack('>3f', *v)) for f, v in enumerate(trans)]]
    if prop:
        lists['aT'].append(prop['target'])
        anim['aT'].append([EC.Key(f, struct.pack('>3f', *prop['trans'][f])) for f in range(nf)])
        prop.pop('trans', None)
    if user_const:                                  # target's own user channels (face), held constant
        lists['cU'] = sorted(user_const)
        const['cU'] = [user_const[u] for u in lists['cU']]
    out = dict(d)
    out.update(nj=ST['nj'], lists=lists, const=const, anim=anim, upad=ST['nu'] if ST['nu'] else d['upad'])
    if d['weights']:
        n = ST['nj'] + ST['nu']
        wb = bytearray(n + (-n) % 16)
        for t in range(ST['nj']):
            wb[t] = d['weights'][inv[t]] if t in inv else 0xFF
        for u in range(ST['nu']):
            wb[ST['nj'] + u] = 0xFF
        out['weights'] = bytes(wb)
    return EC.write(EC.resplit(out))


def check(c_new, c_src, SD, ST, jm, prm):
    dn, ds = EC.decode(c_new), EC.decode(c_src)
    (lwD, chL), (rwD, chR) = prm['arms']
    rows = []
    for f in range(ds['frames']):
        WD, WT = rig.world_at(SD, ds, f), rig.world_at(ST, dn, f)
        dist = lambda a, b: float(np.linalg.norm(np.array(WD[a].t) - np.array(WT[b].t)))
        rows.append(dict(f=f, lw=dist(lwD, chL[2]), rw=dist(rwD, chR[2]), hip=dist(prm['pelvis'], jm[prm['pelvis']]),
                         ank=min(WT[a].t[2] for a in prm['ank_t']), dank=min(WD[a].t[2] for a in prm['ank_d'])))
    return rows


def _clip_hash(entries, char, suffix):
    import skins_build as SB
    hs = {e['hash'] for e in entries}
    for pre in ('BZ9', 'BZ3'):
        h = SB.h('%s_%s_OVER_THE_EDGE_%s.ANIM' % (pre, char, suffix))
        if h in hs:
            return h
    raise KeyError((char, suffix))


def patch_ean(ean, emo, char, donor_pak, donor, prop=None):
    """replace the costume's 4 OVER_THE_EDGE clips with the donor's (donor = (CHAR, Cap[, costume])).
    prop = (donor prop joint, donor holding wrist side '-1'/'+1', target prop joint) or None."""
    import es01
    import skins_build as SB
    dn, dcap = donor[:2]
    dv = donor[2] if len(donor) > 2 else 1
    demo = donor_pak.read(SB.ROOT % (dn, dcap, dv, 'emo'))
    SD = es01.parse(demo)
    dents = SB.ean_entries(donor_pak.read(SB.ROOT % (dn, dcap, dv, 'ean')))
    ED = {e['hash']: e for e in dents}
    ST = es01.parse(emo)
    jm, D, T = OM.automap(SD, ST)
    prm = OM.ote_params(SD, ST, jm, D, T)
    pinfo = None
    if prop and prop[0] == 'grip':                 # ('grip', side, target joint, own clip name): keep own grip
        _, side, ptj, own = prop
        jm = {s_: t for s_, t in jm.items() if t != ptj}
        import edgeclip as EC
        oe = {e['hash']: e for e in SB.ean_entries(ean)}
        od = EC.decode(oe[SB.h(own)]['clip'])
        W0 = rig.world_at(ST, od, 0)
        pinfo = dict(target=ptj, target_wrist=T['wrist' + side], grip=W0[T['wrist' + side]].inv() * W0[ptj])
    elif prop:
        pdj, side, ptj = prop
        jm.pop(pdj, None)
        jm = {s_: t for s_, t in jm.items() if t != ptj}
        BDw = fk.world(SD['parent'], [fk.X(b[0], b[1]) for b in rig.bind_of(SD)])
        BTw = fk.world(ST['parent'], [fk.X(b[0], b[1]) for b in rig.bind_of(ST)])
        pinfo = dict(donor=pdj, target=ptj, donor_wrist=D['wrist' + side], target_wrist=T['wrist' + side],
                     axis_d=_long_axis(prop_axis(demo, pdj), np.array(BDw[pdj].t)),
                     axis_t=_long_axis(prop_axis(emo, ptj), np.array(BTw[ptj].t)))
    entries = SB.ean_entries(ean)
    rep = {'mapped': len(jm), 'donor_joints': SD['nj'], 'target_joints': ST['nj']}
    for s in SUFFIXES:
        src = ED[_clip_hash(dents, dn, s)]['clip']
        r = {}
        new = retarget(src, SD, ST, jm, prm, report=r, prop=pinfo)
        hh = _clip_hash(entries, char, s)
        e = next(e for e in entries if e['hash'] == hh)
        e['clip'] = new
        rows = check(new, src, SD, ST, jm, prm)
        sc = (max(x.t[2] for x in fk.world(ST['parent'], [fk.X(b[0], b[1]) for b in rig.bind_of(ST)])) /
              max(x.t[2] for x in fk.world(SD['parent'], [fk.X(b[0], b[1]) for b in rig.bind_of(SD)])))
        r['wrist_gap_max'] = round(max(max(x['lw'], x['rw']) for x in rows), 1)
        r['min_ankle'] = round(min(x['ank'] for x in rows), 1)
        rep[s] = r
    return SB.ean_write(entries), rep
