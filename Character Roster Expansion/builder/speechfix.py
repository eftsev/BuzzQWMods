"""Register Stevie's / Robbie's commentary lines in <LANG>SCRIPTS speechinfo.clu.

The game only plays a commentary line (voice AND mood animation) when speechinfo.clu
registers it: AddCommentaryItem(id, uid, 1, takes) + AddCommentaryItemVariation(id, take,
animation, 0, 1, 1, bus) per take.  Usage: speechfix.py install | restore
"""
import collections
import os
import re
import shutil
import sys
import zipfile

import luabc
import moodfix as M
import tvcommon
import zipedit

BKS = M.BK + 'speechinfo/'
BUS = 'ContestantRazor'          # QW has no audio bus for the new characters
CHARS = {5: ('00', 'CHRSND05.PAK'), 46: ('26', 'CHRSND46.PAK'),
         2: ('04', 'CHRSND02.PAK'), 3: ('02', 'CHRSND03.PAK'), 8: ('10', 'CHRSND08.PAK'), 12: ('01', 'CHRSND12.PAK'),
         13: ('03', 'CHRSND13.PAK'), 18: ('13', 'CHRSND18.PAK'), 25: ('11', 'CHRSND25.PAK'), 35: ('15', 'CHRSND35.PAK')}
NOT_TV = {46}                    # Robbie (Music Quiz): no Quiz TV animation table
TV_SCRIPTS = tvcommon.TVROOT + 'GBRSCRIPTS.PAK'


def targets(L):
    return [(M.GAME + L + 'SCRIPTS.PAK', 'pak'), (M.PATCHED + L + 'SCRIPTS.SDAT.dec', 'dec')]


def member(L):
    return L + '/SCRIPTS/speechinfo.clu'


def bkfile(L):
    return BKS + L + '_speechinfo.clu'


def calls_of(f):
    """Decode the GETGLOBAL/LOADK.../CALL sequences of a speechinfo function."""
    out, cur = [], None
    for ins in f['code']:
        op, a, bx = ins & 0x3F, (ins >> 6) & 0xFF, ins >> 14
        if op == luabc.OP_GETGLOBAL:
            cur = [f['consts'][bx][1].decode('latin1')]
        elif op == luabc.OP_LOADK and cur is not None:
            t, v = f['consts'][bx]
            cur.append(v.decode('latin1') if t == 4 else round(luabc.struct.unpack('>f', v)[0], 3))
        elif op == luabc.OP_CALL and cur is not None:
            out.append(cur)
            cur = None
    return out


def anim_tables(orig_calls):
    """Per block: most common QW contestant animation.  TV: per id, per take animation."""
    uid = {c[1]: c[2] for c in orig_calls if c[0] == 'AddCommentaryItem'}
    blk = collections.defaultdict(collections.Counter)
    for c in orig_calls:
        if c[0] == 'AddCommentaryItemVariation' and uid.get(c[1], 0) > 0:
            blk[c[1][2:7]][c[3]] += 1
    tvc = calls_of(luabc.Chunk(zipfile.ZipFile(TV_SCRIPTS).read('GBR/SCRIPTS/speechinfo.clu')).main['subs'][0])
    tv = collections.defaultdict(dict)
    for c in tvc:
        if c[0] == 'AddCommentaryItemVariation':
            tv[c[1]][int(c[2])] = c[3]
    return {b: cnt.most_common(1)[0][0] for b, cnt in blk.items()}, tv


def lines_for(L, uid):
    """comments.dat lines of this character -> list of 5-digit blocks."""
    d = zipfile.ZipFile(M.PATCHED + L + '.EDAT.dec').read(M.member(L)).decode('latin1')
    return sorted(set(re.findall(r'\n80(\d{5})\d\d,%d,\[' % uid, d)))


def build(L, orig):
    ch = luabc.Chunk(orig)
    f = ch.main['subs'][0]
    oc = calls_of(f)
    have = {c[1] for c in oc if c[0] == 'AddCommentaryItem'}
    common, tv = anim_tables(oc)
    app = luabc.Appender(ch, f)
    report = []
    for uid, (cc, pack) in CHARS.items():
        names = zipfile.ZipFile(M.GAME + pack).namelist()
        for blk in lines_for(L, uid):
            sid = '90%s%s' % (blk, cc)
            assert sid not in have, sid
            pre = '%s/Audio/Commentary/PreLoaded/%s' % (L, sid)
            takes = sorted(int(n[-6:-4]) for n in names if n.startswith(pre) and n.endswith('.rsf'))
            if not takes:
                continue
            app.call('AddCommentaryItem', sid, float(uid), 1.0, float(len(takes)))
            for t in takes:
                anim = tv.get(sid, {}).get(t, common[blk]) if uid not in NOT_TV else common[blk]
                app.call('AddCommentaryItemVariation', sid, float(t), float(anim), 0.0, 1.0, 1.0, BUS)
            report.append((uid, blk, len(takes)))
    app.finish()
    new = ch.dump()
    assert luabc.Chunk(new).dump() == new
    return new, report


def install():
    os.makedirs(BKS, exist_ok=True)
    for L in M.LANGS:
        if not os.path.exists(bkfile(L)):
            orig = zipfile.ZipFile(targets(L)[0][0]).read(member(L))
            open(bkfile(L), 'wb').write(orig)
        orig = open(bkfile(L), 'rb').read()
        new, rep = build(L, orig)
        global CHARS
        full, CHARS = CHARS, {u: CHARS[u] for u in (5, 46)}    # earlier Stevie + Robbie version = known state
        prev = build(L, orig)[0]
        CHARS = full
        for p, _ in targets(L):
            cur = zipfile.ZipFile(p).read(member(L))
            assert cur in (orig, new, prev) or len(cur) <= len(new), p
            zipedit.put(p, [(member(L), new)])
        s = collections.Counter(u for u, _, _ in rep)
        print('%s: lines registered per uid' % L, dict(sorted(s.items())))


def restore():
    for L in M.LANGS:
        orig = open(bkfile(L), 'rb').read()
        for p, _ in targets(L):
            zipedit.put(p, [(member(L), orig)])
    print('speechinfo restored')


if __name__ == '__main__':
    {'install': install, 'restore': restore}[sys.argv[1]]()
