"""Vampire 1-3 (Music Quiz models) get Vampire's native Quiz TV bomb animations (2026-12-12).

Source = installed VAMPIRE4 (built from Quiz TV; its BOMB clips + bomb prop clips are TV's, already in QW form).
Body clips retargeted onto each costume's skeleton with ote2.retarget (automap; hands IK'd to the source wrists, so
they sit where TV's hands are on the bomb); bomb prop clips copied as they are; the costume's own face (user
channels) held at its IDLE_NEUTRAL frame-0 values. Soot materials/clips untouched.
usage: bomb_tv.py check|install
"""
import os, shutil, sys, zipfile
import fk, es01, edgeclip as EC, skins_build as SB, ote2, ote_map as OM, bombfit as BF, zipedit, rig, numpy as np
from an_common import INST

BACKUP = 'unused-%s'
# target (char, cap) -> Quiz TV source costume (char, cap, costume) whose native bomb clips are used (user 2026-12-12)
PLAN = {
    ('VAMPIRE', 'Vampire'): ('VAMPIRE', 'Vampire', 4),
    ('RAZOR', 'Razor'): ('ACTIONGIRL', 'ActionGirl', 1),        # Trixie (was Vampire4, then Ash: head clipped)
    ('ROBOTSUIT', 'RobotSuit'): ('PELVIS', 'Pelvis', 1),
    ('BALLERINA', 'Ballerina'): ('ACTIONGIRL', 'ActionGirl', 1),  # Trixie (was Sakura, 80sGirl, Gran)
}


# extra forward room for the bomb (model much deeper than its donor): (dx, dy, dz) in character space
BOMB_OFFSET = {'ROBOTSUIT': (0.0, 10.0, 0.0), 'BALLERINA': (0.0, 10.0, 6.0)}   # Ballerina: clear the tutu   # Ballerina <- Gran: out of the lap, over the tutu
# seat (hip) height scaled by target/donor hip height (donor much shorter: Gran -> Ballerina)
SCALE_SEAT = set()
# neck + head rotations damped to this fraction of the donor's (Robbie's box head clipped into his body)
DAMP_HEAD = {'ROBOTSUIT': 0.25, 'BALLERINA': 0.8}
# forearm/wrist/finger rotations clamped to the costume's own range (+ margin) (Razor's hands twisted, user 2026-12-12)
CLAMP_HANDS = {}            # tried on Razor: turned his palm sideways under the bomb; open fingers alone are better
# fingers held open (bind = flat hand) instead of the donor's curl (Vampire's claws curled into the bomb on Razor)
OPEN_FINGERS = set()        # was Razor <- Vampire's claws; Ash has normal hands
# palm orientation from hand geometry matched to the donor (Razor's palm faced sideways where Vampire's faces up)
ALIGN_HANDS = {'RAZOR', 'BALLERINA'}
# after palm align: hand direction relative to the forearm copied from the donor
# (Ballerina's palm align bent her wrist ~45 deg where Trixie's is straight: user's red/cyan screenshot)
HAND_DIR = set()   # tried on Ballerina: hand stood up beside the bomb in game (user screenshot); replaced by CONTACT
RAMP = 6            # frames to ease the offset in/out at the handover ends (CATCH start, THROW end)


# {char: (donor hand sign, clips)}: donor hand that lets go of the bomb mid-clip is kept on it
# (Trixie's right hand leaves the bomb in HOLD; on Ballerina it floated beside the bomb in game)
PIN_HAND = {}   # tried on Ballerina 2026-12-14 (keep Trixie's free hand on the bomb): user rejected, reverted
PIN_GAP = 15.5          # palm-centre to bomb-centre beyond this = hand off the bomb (rest ~14.7)
PIN_RAMP = 6


def pin_hand_fix(SD, D, sg, dclip, pclip, PS, lag=0):
    """-> donor_fix(f, WD) keeping the donor's hand at its frame-0 place on the bomb while it strays."""
    par = SD['parent']
    w0 = D['wrist' + sg]
    sub = [w0] + [j for j in range(SD['nj']) if _under(par, j, w0)]
    tips = [f[0] for f in OM._finger_order(D, sg)[1:]]
    d = EC.decode(dclip)
    pd = EC.decode(pclip)
    nf = d['frames']
    bomb = lambda f: rig.world_at(PS, pd, max(0, min(f - lag, pd['frames'] - 1)))[0]
    W0, B0 = rig.world_at(SD, d, 0), bomb(0)
    rel = {j: B0.inv() * W0[j] for j in sub}
    off = []
    for f in range(nf):
        W = rig.world_at(SD, d, f)
        pc = np.mean([W[j].t for j in tips], 0)
        off.append(np.linalg.norm(pc - np.array(bomb(f).t)) > PIN_GAP)
    wt = [max([max(0.0, 1 - abs(f - g) / PIN_RAMP) for g in range(nf) if off[g]] or [0.0]) for f in range(nf)]
    wt = [w * w * (3 - 2 * w) for w in wt]

    def fix(f, WD):
        w = wt[f]
        if w <= 0:
            return WD
        B = bomb(f)
        WD = list(WD)
        for j in sub:
            P = B * rel[j]
            q = ote2._slerp(WD[j].q, P.q, w)
            t = tuple(np.array(WD[j].t) * (1 - w) + np.array(P.t) * w)
            WD[j] = fk.X(q, t)
        return WD
    fix.frames = sum(1 for w in wt if w > 0)
    return fix


def _under(par, j, a):
    j = par[j]
    while j is not None:
        if j == a:
            return True
        j = par[j]
    return False


# palms put on the real bomb (Mix_Bomb.emo: sphere r 13.6 at the prop anchor, scale 1) while the donor's are on it
CONTACT = set()   # tried on Ballerina 2026-12-14: palms ended up open under the bomb in game; reverted to the 'ready' state
BOMB_R = 13.6
PALM_SKIN = 2.5          # palm-centre joint line to palm skin


def _palm(S, R, W, sg):
    fo = OM._finger_order(R, sg)
    wp = np.array(W[R['wrist' + sg]].t)
    base = np.mean([W[f[0]].t for f in fo[1:]], 0)
    x = base - wp
    x /= np.linalg.norm(x)
    y = np.array(W[fo[0][0]].t) - base
    y -= x * (y @ x)
    y /= np.linalg.norm(y)
    return (wp + base) / 2, np.cross(x, y)


def donor_contact(SD, D, dclip, pclip, PS, lag):
    """-> per hand sign: [weights], sign (palm normal toward the bomb), from the donor's own clip."""
    d, pd = EC.decode(dclip), EC.decode(pclip)
    out = {}
    for sg in ('-1', '+1'):
        raw, dots = [], []
        for f in range(d['frames']):
            fb = f - lag
            if fb < 0:
                raw.append(None)
                continue
            c = np.array(rig.world_at(PS, pd, min(fb, pd['frames'] - 1))[0].t)
            pc, n = _palm(SD, D, rig.world_at(SD, d, f), sg)
            dist = np.linalg.norm(pc - c)
            dot = float(n @ (c - pc) / dist)
            raw.append((dist, dot, _w_height(c[2])))
            if dist < 18:
                dots.append(dot)
        sign = 1.0 if (np.mean(dots) if dots else 0) >= 0 else -1.0
        wt = [0.0 if r is None else float(np.clip((22 - r[0]) / 6, 0, 1) * np.clip(sign * r[1] / 0.5, 0, 1) * r[2]) for r in raw]
        k = 2                                            # 5-frame smoothing: no pops where contact starts/ends
        wt = [float(np.mean(wt[max(0, i - k):i + k + 1])) for i in range(len(wt))]
        out[sg] = (wt, np.mean(dots) if dots else 0.0)
    return out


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
    # donor without a neck joint (TV rigs: head on the chest) -> the target's unmapped neck joints share the bend
    neck_share = None
    hd_t = next((jm[j] for j in D['neck'] if j in jm and jm[j] == max(T['neck'], key=lambda x: len(T['K'].get(x, [])))), None)
    if hd_t is not None:
        free = [j for j in T['neck'][:T['neck'].index(hd_t)] if j not in jm.values()]
        if free:
            neck_share = (free, hd_t)
            rep['neck_share'] = (free, hd_t)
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
    hdir = None
    if c in HAND_DIR:
        hdir = []
        for sg in ('-1', '+1'):
            ends = []
            for S_, R_ in ((SD, D), (ST, T)):
                w = R_['wrist' + sg]
                e = S_['parent'][w]
                B = fk.world(S_['parent'], [fk.X(b[0], b[1]) for b in rig.bind_of(S_)])
                while np.linalg.norm(np.array(B[e].t) - B[w].t) < 5:     # skip forearm twist joints at the wrist
                    e = S_['parent'][e]
                ends.append((e, w, [f[0] for f in OM._finger_order(R_, sg)[1:]]))
            hdir.append(tuple(ends))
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
        dfix = None
        if c in PIN_HAND and s in PIN_HAND[c][1]:
            p_ = BF.PROP.get(s)
            if p_:
                pe = SE[SB.h('MO.BOMBPARENT.%s%s.ANIM' % (sc, p_))]
                dfix = pin_hand_fix(SD, D, PIN_HAND[c][0], SE[hs]['clip'], pe['clip'], es01.parse(pe['sec'], at=0))
                rep['pin_' + s] = dfix.frames
        cont = None
        if c in CONTACT and s in BF.PROP:
            p_ = BF.PROP[s]
            pe = SE[SB.h('MO.BOMBPARENT.%s%s.ANIM' % (sc, p_))]
            PSd = es01.parse(pe['sec'], at=0)
            nb = EC.decode(SE[hs]['clip'])['frames']
            lag = nb - EC.decode(pe['clip'])['frames'] if s == 'CATCH' else 0
            dc = donor_contact(SD, D, SE[hs]['clip'], pe['clip'], PSd, lag)
            tclip = offset_prop(pe['clip'], PSd, s, off)[0] if off else pe['clip']
            td = EC.decode(tclip)
            cen = [np.array(rig.world_at(PSd, td, min(f - lag, td['frames'] - 1))[0].t) if f >= lag else None for f in range(nb)]
            hands = []
            for sg in ('-1', '+1'):
                wts, dot = dc[sg]
                if abs(dot) < 0.3:
                    continue
                fo = OM._finger_order(T, sg)
                hands.append((T['wrist' + sg], [x[0] for x in fo[1:]], 1.0 if dot > 0 else -1.0, wts))
            thumbs = {T['wrist' + sg]: OM._finger_order(T, sg)[0][0] for sg in ('-1', '+1')}
            cont = {'centres': cen, 'radius': BOMB_R + PALM_SKIN, 'hands': hands, 'thumb': thumbs}
            rep['contact_' + s] = [round(dc[sg][1], 2) for sg in ('-1', '+1')]
        new = ote2.retarget(SE[hs]['clip'], SD, ST, jm, prm, report=r, user_const=uc, ik_offset=ikoff, damp=damp, clamp=clamp, hand_fix=hand_fix, hand_align=align, seat_scale=seat_scale, neck_share=neck_share, donor_fix=dfix, hand_dir=hdir, contact=cont)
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
