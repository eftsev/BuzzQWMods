"""Over the Edge clips loaned from a QW donor (Razor) and retargeted onto an imported TV character (Stevie).

Rotations: world-space bone directions (as bombfit.body_clip_world).
Hips: kept at the donor's world position while the donor is off its feet (sitting on the buzzer, falling), so
the seat and the hands land where the donor's do; lowered/raised while the donor stands, so the feet stay on the
floor (blend by the donor's ankle height).
"""
import struct
import numpy as np

import edgeclip as EC
import fk
import rig
from bombfit import bind_correction, ik_hand

SUFFIXES = ('TRANS_IN', 'TEETER', 'TRANS_OUT', 'FALL')

# Razor joint -> Stevie joint (structural match of the two rigs; see skeldump.py)
RAZOR_TO_STEVIE = {
    1: 0, 10: 2, 11: 5, 12: 9, 16: 12, 38: 13, 39: 21, 57: 36,
    # legs (left = -x): hip, knee, ankle, toe tip (Stevie's platform-shoe toe)
    2: 3, 3: 4, 4: 7, 5: 17,
    6: 1, 7: 6, 8: 8, 9: 15,
    # left arm: clavicle, shoulder, elbow, forearm twist, wrist
    17: 19, 18: 20, 20: 29, 21: 41, 22: 42,
    # left fingers: thumb, index, middle, ring, pinky
    35: 51, 36: 62, 37: 67, 23: 44, 24: 56, 25: 73, 26: 46, 27: 57, 28: 72, 32: 50, 33: 63, 34: 66,
    29: 53, 30: 55, 31: 64,
    # right arm
    59: 14, 60: 22, 62: 24, 63: 40, 64: 43,
    77: 47, 78: 61, 79: 68, 65: 45, 66: 58, 67: 71, 68: 48, 69: 59, 70: 69, 74: 49, 75: 60, 76: 70,
    71: 52, 72: 54, 73: 65,
}
DONOR_PELVIS = 1
DONOR_ANKLES = (4, 8)
TARGET_ANKLES = (7, 8)
DONOR_HIPS = (2, 6)             # the seat: midpoint of the donor's thigh joints (its pelvis joint sits ~4 higher)
TARGET_HIPS = (3, 1)
ARMS = ((22, (20, 29, 42)), (64, (22, 24, 43)))   # donor wrist -> target (shoulder, elbow, wrist)
FLOOR_MIN = 8.0                 # donor ankle lower than this = falling past the floor, not standing
STAND_BAND = (13.0, 21.0)       # donor ankle height: below = standing (feet carry the weight), above = off its feet


def _smooth(x, r=3):
    if len(x) < 3:
        return x
    k = np.ones(2 * r + 1) / (2 * r + 1)
    return np.convolve(np.pad(x, r, mode='edge'), k, mode='valid')


def retarget(c, SD, ST, jm=RAZOR_TO_STEVIE, report=None):
    d = EC.decode(c)
    inv = {t: s_ for s_, t in jm.items()}
    bD, bT = rig.bind_of(SD), rig.bind_of(ST)
    BDw = fk.world(SD['parent'], [fk.X(b[0], b[1]) for b in bD])
    BTw = fk.world(ST['parent'], [fk.X(b[0], b[1]) for b in bT])
    C = bind_correction(SD, ST, jm, BDw, BTw)
    rt = jm[DONOR_PELVIS]
    assert ST['parent'][rt] is None
    nf = d['frames']
    donor_ank0 = min(BDw[a].t[2] for a in DONOR_ANKLES)
    target_ank0 = min(BTw[a].t[2] for a in TARGET_ANKLES)
    locals_, WDs = [], []
    for f in range(nf):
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
                seat = np.mean([WD[a].t for a in DONOR_HIPS], 0)
                own = np.mean([BTw[a].t for a in TARGET_HIPS], 0) - np.array(BTw[rt].t)   # pelvis above own seat
                local[t] = fk.X(local[t].q, tuple(seat - fk.qrot(local[t].q, tuple(own))))
            WT[t] = local[t] if p is None else WT[p] * local[t]
        locals_.append((local, WT))
        WDs.append(WD)
    # hip height: keep the feet on the floor while the donor stands
    dank = np.array([min(W[a].t[2] for a in DONOR_ANKLES) for W in WDs])
    tank = np.array([min(WT[a].t[2] for a in TARGET_ANKLES) for _, WT in locals_])
    stand_off = (dank - donor_ank0) - (tank - target_ank0)
    w = np.clip((STAND_BAND[1] - dank) / (STAND_BAND[1] - STAND_BAND[0]), 0, 1) * (dank > FLOOR_MIN)
    w = _smooth(w)
    dz = w * stand_off
    rots = {t: [] for t in inv}
    trans = []
    for f, (local, _) in enumerate(locals_):
        tt = local[rt].t
        local[rt] = fk.X(local[rt].q, (tt[0], tt[1], tt[2] + dz[f]))
        for dw, chain in ARMS:                     # hands to the donor's hand positions (grip on the buzzer)
            ik_hand(ST, local, chain, tuple(WDs[f][dw].t))
        for t in rots:
            rots[t].append(local[t].q)
        trans.append(local[rt].t)
    if report is not None:
        report.update(frames=nf, stand_frames=int((w > 0.5).sum()), dz=(round(float(dz.min()), 1), round(float(dz.max()), 1)))
    lists = {k: [] for k in EC.KINDS}
    const = {k: [] for k in ('cR', 'cT', 'cS', 'cU')}
    anim = {k: [] for k in ('aR', 'aT', 'aS', 'aU')}
    for t in sorted(rots):
        lists['aR'].append(t)
        anim['aR'].append([EC.Key(f, EC.enc48(q)) for f, q in enumerate(rots[t])])
    lists['aT'] = [rt]
    anim['aT'] = [[EC.Key(f, struct.pack('>3f', *v)) for f, v in enumerate(trans)]]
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


def check(c_new, c_src, SD, ST, jm=RAZOR_TO_STEVIE):
    """per-frame distances target vs donor: wrists, hips, ankles (world)."""
    dn, ds = EC.decode(c_new), EC.decode(c_src)
    rows = []
    for f in range(ds['frames']):
        WD, WT = rig.world_at(SD, ds, f), rig.world_at(ST, dn, f)
        dist = lambda a, b: float(np.linalg.norm(np.array(WD[a].t) - np.array(WT[b].t)))
        rows.append(dict(f=f, lw=dist(22, jm[22]), rw=dist(64, jm[64]), hip=dist(1, jm[1]),
                         ank=min(WT[a].t[2] for a in TARGET_ANKLES), dank=min(WD[a].t[2] for a in DONOR_ANKLES)))
    return rows


def map_ok(SD, ST, jm=RAZOR_TO_STEVIE):
    """sanity check of the joint map on this target skeleton: same side (x sign) and similar height share."""
    BDw = fk.world(SD['parent'], [fk.X(b[0], b[1]) for b in rig.bind_of(SD)])
    BTw = fk.world(ST['parent'], [fk.X(b[0], b[1]) for b in rig.bind_of(ST)])
    hD = max(w.t[2] for w in BDw)
    hT = max(w.t[2] for w in BTw)
    bad = []
    for s_, t in jm.items():
        a, b = BDw[s_].t, BTw[t].t
        if abs(a[0]) > 3 and abs(b[0]) > 3 and np.sign(a[0]) != np.sign(b[0]):
            bad.append((s_, t, 'side'))
        if abs(a[2] / hD - b[2] / hT) > 0.12:
            bad.append((s_, t, 'height', round(a[2] / hD, 2), round(b[2] / hT, 2)))
    return bad


def patch_ean(ean, emo, char, donor_pak, donor=('RAZOR', 'Razor')):
    """replace the character's 4 OVER_THE_EDGE clips with the donor's, retargeted onto emo's skeleton."""
    import es01
    import skins_build as SB
    dn, dcap = donor
    SD = es01.parse(donor_pak.read(SB.ROOT % (dn, dcap, 1, 'emo')))
    ED = {e['hash']: e for e in SB.ean_entries(donor_pak.read(SB.ROOT % (dn, dcap, 1, 'ean')))}
    ST = es01.parse(emo)
    bad = map_ok(SD, ST)
    assert not bad, bad
    entries = SB.ean_entries(ean)
    rep = {}
    for s in SUFFIXES:
        src = ED[SB.h('BZ9_%s_OVER_THE_EDGE_%s.ANIM' % (dn, s))]['clip']
        r = {}
        new = retarget(src, SD, ST, report=r)
        hh = SB.h('BZ9_%s_OVER_THE_EDGE_%s.ANIM' % (char, s))
        e = next(e for e in entries if e['hash'] == hh)
        e['clip'] = new
        rows = check(new, src, SD, ST)
        r['wrist_gap_max'] = round(max(max(x['lw'], x['rw']) for x in rows), 1)
        rep[s] = r
    return SB.ean_write(entries), rep
