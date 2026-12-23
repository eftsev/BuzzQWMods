"""Vampire 1-3 (Music Quiz models) get Vampire's native Quiz TV bomb animations (2026-12-12).

Source = installed VAMPIRE4 (built from Quiz TV; its BOMB clips + bomb prop clips are TV's, already in QW form).
Body clips retargeted onto each costume's skeleton with ote2.retarget (automap; hands IK'd to the source wrists, so
they sit where TV's hands are on the bomb); bomb prop clips copied as they are; the costume's own face (user
channels) held at its IDLE_NEUTRAL frame-0 values. Soot materials/clips untouched.
usage: bomb_tv.py check|install
"""
import os, shutil, sys, zipfile
import es01, edgeclip as EC, skins_build as SB, ote2, ote_map as OM, bombfit as BF, zipedit, rig, numpy as np
from an_common import INST

BACKUP = 'unused-%s'
# target (char, cap) -> Quiz TV source costume (char, cap, costume) whose native bomb clips are used (user 2026-12-12)
PLAN = {
    ('VAMPIRE', 'Vampire'): ('VAMPIRE', 'Vampire', 4),
    ('RAZOR', 'Razor'): ('ASH', 'Ash', 1),                      # was Vampire4 (user: not great)
    ('ROBOTSUIT', 'RobotSuit'): ('PELVIS', 'Pelvis', 1),
    ('BALLERINA', 'Ballerina'): ('GRAN', 'Gran', 1),           # was Sakura ("boring"), then 80sGirl (not great)
}


# extra forward room for the bomb (model much deeper than its donor): (dx, dy, dz) in character space
BOMB_OFFSET = {'ROBOTSUIT': (0.0, 10.0, 0.0), 'BALLERINA': (0.0, 32.0, 20.0)}   # Ballerina <- Gran: out of the lap, over the tutu
# seat (hip) height scaled by target/donor hip height (donor much shorter: Gran -> Ballerina)
SCALE_SEAT = {'BALLERINA'}
# neck + head rotations damped to this fraction of the donor's (Robbie's box head clipped into his body)
DAMP_HEAD = {'ROBOTSUIT': 0.25}
# forearm/wrist/finger rotations clamped to the costume's own range (+ margin) (Razor's hands twisted, user 2026-12-12)
CLAMP_HANDS = {}            # tried on Razor: turned his palm sideways under the bomb; open fingers alone are better
# fingers held open (bind = flat hand) instead of the donor's curl (Vampire's claws curled into the bomb on Razor)
OPEN_FINGERS = set()        # was Razor <- Vampire's claws; Ash has normal hands
# palm orientation from hand geometry matched to the donor (Razor's palm faced sideways where Vampire's faces up)
ALIGN_HANDS = {'RAZOR', 'BALLERINA'}
RAMP = 6            # frames to ease the offset in/out at the handover ends (CATCH start, THROW end)


def _w_height(z):
    return float(np.clip(1 - (z - 120) / 60, 0, 1))      # held (low) = 1, flying in/out from above = 0


def offset_prop(pclip, PS, s, off):
    """bomb prop clip with the offset applied (weighted per frame) -> (clip bytes, per-bomb-frame weights)"""
    d = EC.decode(pclip)
    nf = d['frames']
    W = []
    for f in range(nf):
        z = rig.world_at(PS, d, f)[0].t[2]
        w = _w_height(z)
        if s == 'CATCH':
            w *= min(1.0, f / RAMP)
        if s == 'THROW':
            w *= min(1.0, (nf - 1 - f) / RAMP)
        W.append(w)
    off = np.array(off)
    import struct
    if 0 in d['lists']['aT']:
        k = d['lists']['aT'].index(0)
        for key in d['anim']['aT'][k]:
            v = np.array(struct.unpack('>3f', key.raw)) + W[key.frame] * off
            key.raw = struct.pack('>3f', *v)
    else:
        raise RuntimeError('bomb translation not animated')
    return EC.write(EC.resplit(d)), W


def hname(names, fmt, char):
    for pre in ('BZ9', 'BZ3'):
        h = SB.h(fmt % (pre, char))
        if h in names:
            return h
    raise KeyError(fmt % ('?', char))


def user_consts(d):
    out = {u: raw for u, raw in zip(d['lists']['cU'], d['const']['cU'])}
    for u, keys in zip(d['lists']['aU'], d['anim']['aU']):
        out[u] = keys[0].raw
    return out


def build(z, tgt, v):
    c, cap = tgt
    sc, scap, sv = PLAN[tgt]
    semo = z.read(SB.ROOT % (sc, scap, sv, 'emo'))
    SE = {e['hash']: e for e in SB.ean_entries(z.read(SB.ROOT % (sc, scap, sv, 'ean')))}
    emo, ean = z.read(SB.ROOT % (c, cap, v, 'emo')), z.read(SB.ROOT % (c, cap, v, 'ean'))
    SD, ST = es01.parse(semo), es01.parse(emo)
    jm, D, T = OM.automap(SD, ST)
    prm = OM.ote_params(SD, ST, jm, D, T)
    ents = SB.ean_entries(ean)
    have = {e['hash']: e for e in ents}
    uc = user_consts(EC.decode(have[hname(have, '%s_%s_IDLE_NEUTRAL.ANIM', c)]['clip']))
    rep = {'mapped': len(jm), 'from': '%s%d' % (scap, sv)}
    damp = {t: DAMP_HEAD[c] for t in T['neck']} if c in DAMP_HEAD else None
    seat_scale = float(T['P'][T['pelvis'], 2] / D['P'][D['pelvis'], 2]) if c in SCALE_SEAT else None
    clamp = None
    if c in CLAMP_HANDS:
        bind = rig.bind_of(ST)
        js = set()
        for sg in ('-1', '+1'):
            _, sh, el, wr = OM.arm_keys(T, sg)
            js |= set(OM._path(ST, el, wr)[1:]) | {j for f in T['fingers' + sg] for j in f}
        lim = {j: [] for j in js}
        for hh, e in have.items():
            if hh in {SB.h(n % c) for n in ('BZ9_%s_BOMB_HOLD.ANIM',)} or e['clip'][:4] != b'EA03':
                continue
            if any(hh == SB.h('%s_%s_BOMB_%s.ANIM' % (pre, c, b_)) for pre in ('BZ9', 'BZ3') for b_ in BF.BOMB):
                continue
            try:
                dd = EC.decode(e['clip'])
            except Exception:
                continue
            for f in range(0, dd['frames'], 8):
                P = EC.pose(dd, f, bind)
                for j in js:
                    a_ = np.degrees(2 * np.arccos(min(1.0, abs(float(np.dot(P[j][0], bind[j][0]))))))
                    lim[j].append(a_)
        clamp = {j: float(np.percentile(v, 95)) + CLAMP_HANDS[c] for j, v in lim.items()}   # typical range, not extremes
        rep['clamp_wrists'] = [round(clamp[OM.arm_keys(T, sg)[3]]) for sg in ('-1', '+1')]
    align = None
    if c in ALIGN_HANDS:
        align = []
        for sg in ('-1', '+1'):
            fo_d, fo_t = OM._finger_order(D, sg), OM._finger_order(T, sg)
            align.append(((D['wrist' + sg], fo_d[0][0], [f[0] for f in fo_d[1:]]),
                          (T['wrist' + sg], fo_t[0][0], [f[0] for f in fo_t[1:]])))
    hand_fix = None
    if c in OPEN_FINGERS:
        bind = rig.bind_of(ST)
        hand_fix = {j: tuple(bind[j][0]) for sg in ('-1', '+1') for f in T['fingers' + sg] for j in f}
        if clamp:
            for j in hand_fix:
                clamp.pop(j, None)
    off = BOMB_OFFSET.get(c)
    pw = {}
    if off:
        for s, p in BF.PROP.items():
            e = SE[SB.h('MO.BOMBPARENT.%s%s.ANIM' % (sc, p))]
            _, pw[s] = offset_prop(e['clip'], es01.parse(e['sec'], at=0), s, off)
    for s in BF.BOMB:
        hs = hname(SE, '%s_%s_BOMB_' + s + '.ANIM', sc)
        ikoff = None
        if off:
            nb = EC.decode(SE[hs]['clip'])['frames']
            W = pw.get(s, [])
            lag = nb - len(W) if s == 'CATCH' else 0
            ikoff = [np.array(off) * (W[min(f - lag, len(W) - 1)] if W and f - lag >= 0 else 0.0) for f in range(nb)]
        ht = hname(have, '%s_%s_BOMB_' + s + '.ANIM', c)
        r = {}
        new = ote2.retarget(SE[hs]['clip'], SD, ST, jm, prm, report=r, user_const=uc, ik_offset=ikoff, damp=damp, clamp=clamp, hand_fix=hand_fix, hand_align=align, seat_scale=seat_scale)
        rows = ote2.check(new, SE[hs]['clip'], SD, ST, jm, prm)
        r = round(max(max(x['lw'], x['rw']) for x in rows), 1)
        have[ht]['clip'] = new
        rep[s] = r
    for s, p in BF.PROP.items():
        hs, ht = SB.h('MO.BOMBPARENT.%s%s.ANIM' % (sc, p)), SB.h('MO.BOMBPARENT.%s%s.ANIM' % (c, p))
        for k in ('clip', 'sec', 'sec_hash', 'sec_count'):
            have[ht][k] = SE[hs][k]
        if off:
            have[ht]['clip'], _ = offset_prop(SE[hs]['clip'], es01.parse(SE[hs]['sec'], at=0), s, off)
    out = SB.ean_write(ents)
    SB.check_ean(out)
    return out, rep


def main():
    only = [a.upper() for a in sys.argv[2:]]
    z = zipfile.ZipFile(INST)
    puts = []
    for tgt in PLAN:
        if only and tgt[0] not in only:
            continue
        for v in (1, 2, 3):
            out, rep = build(z, tgt, v)
            print('%s%d' % (tgt[1], v), rep, flush=True)
            puts.append((SB.ROOT % (tgt[0], tgt[1], v, 'ean'), out))
    z.close()
    if sys.argv[1] != 'install':
        return
    bk = BACKUP % '-'.join(sorted(only)).lower()
    os.makedirs(bk + '/disc', exist_ok=True)
    if not os.path.exists(bk + '/disc/GLOBAL.PAK'):
        shutil.copy2(INST, bk + '/disc/GLOBAL.PAK')
        open(bk + '/README.txt', 'w').write('Before Quiz TV bomb clips for %s (bomb_tv.py). Restore: copy '
                                            'disc/GLOBAL.PAK back to game/runtime/disc/PS3_GAME/USRDIR/GAME.\n' % only)
    zipedit.put(INST, puts)
    chk = zipfile.ZipFile(INST)
    assert all(chk.read(n) == b for n, b in puts)
    print('GLOBAL.PAK: %d .ean written + verified' % len(puts))


if __name__ == '__main__':
    main()
