"""Bomb animations v2 for the imported characters (see bombfit2). apply(pak, q) rewrites every costume's .ean."""
import zipfile
import skins_build as B, es01, rig, edgeclip as EC
import bombfit as BF, bombfit2 as BF2, soot

PLAN = {
    ('BALLERINA', 'Ballerina'): ('GRAN', 'Gran', None),
    ('RAZOR', 'Razor'): ('GRAN', 'Gran', None),
    ('GENERAL', 'General'): ('QUIZMAN', 'Quizman', None),
    ('ROBOTSUIT', 'RobotSuit'): ('WRESTLER', 'Wrestler', None),
    ('VAMPIRE', 'Vampire'): ('GRAN', 'Gran', 'VAMPIRE_FROM_GRAN'),
}


def face_set(S):
    return soot.head_set(S) - {min(soot.head_set(S), key=lambda j: _depth(S, j))}


def _depth(S, j):
    k = 0
    while S['parent'][j] is not None:
        j = S['parent'][j]; k += 1
    return k


PALM_GRIP = {'RAZOR', 'BALLERINA'}   # palms on the bomb (user sketch 2026-12-09)


def fit(q, n, c, cap, dn, dcap, v=1, manual=None, log=None):
    SD = es01.parse(q.read(B.ROOT % (dn, dcap, 1, 'emo')))
    ST = es01.parse(n.read(B.ROOT % (c, cap, v, 'emo')))
    ED = {e['hash']: e for e in B.ean_entries(q.read(B.ROOT % (dn, dcap, 1, 'ean')))}
    ET = {e['hash']: e for e in B.ean_entries(n.read(B.ROOT % (c, cap, v, 'ean')))}
    jm = manual or BF.joint_map(SD, ST)
    ratio = rig.bind_of(ST)[jm[0]][1][2] / rig.bind_of(SD)[0][1][2]
    src = {s: ED[B.h('BZ9_%s_BOMB_%s.ANIM' % (dn, s))]['clip'] for s in BF.BOMB}
    if manual:
        new = {s: BF.body_clip_world(src[s], SD, ST, jm, ratio) for s in BF.BOMB}
    else:
        new = {s: BF.body_clip(src[s], SD, ST, ratio) for s in BF.BOMB}
    props = {s: ED[B.h('MO.BOMBPARENT.%s%s.ANIM' % (dn, p))] for s, p in BF.PROP.items()}
    PS = es01.parse(props['HOLD']['sec'], at=0)
    assert PS['nj'] == 1 and PS['parent'][0] is None
    bomb_names = {B.h('BZ9_%s_BOMB_%s.ANIM' % (c, s)) for s in BF.BOMB}
    own = [e['clip'] for hh, e in ET.items() if hh not in bomb_names and e['clip'][:4] == b'EA03']
    face = face_set(ST)
    ctx = BF2.make_ctx(SD, ST, jm, bool(manual), {s: EC.decode(b) for s, b in src.items()},
                       {s: EC.decode(b) for s, b in new.items()}, PS,
                       {s: EC.decode(e['clip']) for s, e in props.items()}, own, face)
    ctx.face_ranges = BF2.own_ranges(ST, own, face)
    if c in PALM_GRIP:
        BF2.setup_palm_grip(ctx)
    rest_d, rest_t = BF2.rest_point(ctx)
    out, rep = {}, dict(k=round(ctx.k, 2), rest=[round(x, 1) for x in rest_t], need=round(ctx.need, 1),
                        elbow_min=round(ctx.elbow_min, 1))
    for s in BF.BOMB:
        body, pclip, r = BF2.fit_clip(ctx, s, rest_d, rest_t)
        out['BZ9_%s_BOMB_%s.ANIM' % (c, s)] = body
        if pclip:
            out['MO.BOMBPARENT.%s%s.ANIM' % (c, BF.PROP[s])] = pclip
        rep[s] = r
    return out, rep, ED


def face_soot(n, c, cap, v, ED_gran):
    """AN.SOOT_FACE.SHADERANIM (from Gran) + this costume's face and skin materials named as its target.
    -> (new ema bytes, clip entry)"""
    ema = bytearray(n.read(B.ROOT % (c, cap, v, 'ema')))
    model = n.read(B.ROOT % (c, cap, v, 'emo'))
    best = soot.face_material(model, bytes(ema))
    import struct
    renamed = []
    if best:
        # the head's skin material, and the body skin material (QW's own target, if the costume has it)
        for m in soot.ema_mats(bytes(ema)):
            if m['face_param'] and m['name'] not in soot.COMMON:     # head skin and body skin (QW: one skin material)
                ema[m['at'] + 0xC:m['at'] + 0x10] = struct.pack('>I', soot.FACE_NAME)
                renamed.append(hex(m['name']))
    e = dict(ED_gran[B.h('AN.SOOT_FACE.SHADERANIM')])
    return bytes(ema), e, renamed


def _is_skin(model, ema, m):
    return m['name'] == soot.FACE_NAME


def apply(pak, q, log=print, chars=None):
    import zipedit
    n = zipfile.ZipFile(pak)
    ED_gran = {e['hash']: e for e in B.ean_entries(q.read(B.ROOT % ('GRAN', 'Gran', 1, 'ean')))}
    puts, reports = [], {}
    for (c, cap), (dn, dcap, man) in PLAN.items():
        if chars and c not in chars:
            continue
        M = getattr(BF, man) if man else None
        for v in (1, 2, 3):
            out, rep, ED = fit(q, n, c, cap, dn, dcap, v, M)
            name = B.ROOT % (c, cap, v, 'ean')
            ents = B.ean_entries(n.read(name))
            have = {e['hash']: e for e in ents}
            for clip_name, data in out.items():
                e = have[B.h(clip_name)]
                e['clip'] = data
                if clip_name.startswith('MO.BOMBPARENT.'):
                    d_e = ED[B.h(clip_name.replace(c, dn, 1))]
                    e['sec'], e['sec_hash'], e['sec_count'] = d_e['sec'], d_e['sec_hash'], d_e['sec_count']
            ema, sootclip, renamed = face_soot(n, c, cap, v, ED_gran)
            if renamed:
                if sootclip['hash'] in have:
                    have[sootclip['hash']].update(sootclip)
                else:
                    ents.append(dict(sootclip))
                puts.append((B.ROOT % (c, cap, v, 'ema'), ema))
            new = B.ean_write(ents)
            B.check_ean(new)
            puts.append((name, new))
            rep['face_soot_materials'] = renamed
            reports[(c, v)] = rep
            log('%s%d <- %s: k %.2f rest %s worst grip %.2f, face soot on %s' % (
                cap, v, dcap, rep['k'], rep['rest'],
                max(r['worst_grip'] for r in rep.values() if isinstance(r, dict) and 'worst_grip' in r), renamed or '-'))
    n.close()
    zipedit.put(pak, puts)
    return reports
