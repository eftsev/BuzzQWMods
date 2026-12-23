"""Give Stevie (uid 5) and Robbie (uid 46) their per-character Buzz lines, incl. the 4 colour-button moods.

A colour press plays commentary line 24080 / 24127 / 24925 / 24926; the engine picks the variant whose
uid column matches the contestant's character and does nothing when none matches. comments.dat lists no
uid 5 or 46, so their moods were silent no-ops. Line id 80GGGGSCC (CC = character voice index) plays
CHRSND<uid>.PAK file 90GGGGSCCTT.rsf (TT = take).
Stevie index 00, Robbie index 26. A line is added only where the take-00 file exists in the pack.
Stevie has no 24925/24926 lines: his 24127 takes are copied in as stand-ins.
usage: moodfix.py install | restore
"""
import os
import re
import shutil
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import zipedit

import paths
ROOT = paths.WORK.rstrip('/')
GAME = ROOT + '/game/runtime/disc/PS3_GAME/USRDIR/GAME/'
PATCHED = ROOT + '/game/runtime/dev_hdd0/game/BCES00647/USRDIR/Patched/'
LANGS = ['CRO', 'CZE', 'GRC', 'POL', 'RUS']
TARGETS = [(GAME + L + '.PAK', L) for L in LANGS] + [(PATCHED + L + '.EDAT.dec', L) for L in LANGS]
BK = ROOT + '/Backups/before-moodfix-2026-12-10/'
CHARS = [(5, 0, 'Stevie'), (46, 26, 'Robbie'),
         # stage 1 Quiz TV characters (uid, TV voice index, name)
         (2, 4, 'Dwayne'), (3, 2, 'Pelvis'), (8, 10, 'Trixie'), (12, 1, 'Gina'), (13, 3, 'Ash'), (18, 13, 'Leon'),
         (25, 11, 'Sakura'), (35, 15, 'Rockelle')]
# TV characters have no 24925/24926 lines: borrow their 24127 takes
STANDINS = {u: {'24925': '24127', '24926': '24127'} for u in (5, 2, 3, 8, 12, 13, 18, 25, 35)}


def member(lang):
    return '%s/COMMENTARY/comments.dat' % lang


def pack(uid):
    return GAME + 'CHRSND%02d.PAK' % uid


def files(uid):
    return {n.split('/')[-1][:-4] for n in zipfile.ZipFile(pack(uid)).namelist() if n.startswith('GRC/')}


def add_standins():
    for uid, std in STANDINS.items():
        z = zipfile.ZipFile(pack(uid))
        idx = [c for u, c, _ in CHARS if u == uid][0]
        add = []
        for n in z.namelist():
            f = n.split('/')[-1]
            for blk, src in std.items():
                pre = '90%s%02d' % (src, idx)   # 90 + GGGGS + CC, then TT.rsf
                if f.startswith(pre):
                    new = '90%s%02d' % (blk, idx) + f[len(pre):]
                    add.append((n[:-len(f)] + new, z.read(n)))
        z.close()
        zipedit.put(pack(uid), add)
        print('CHRSND%02d: %d stand-in files added' % (uid, len(add)))


def patch(text):
    nl = '\r\r\n'
    lines = text.split(nl)
    have = {uid: files(uid) for uid, _, _ in CHARS}
    out, i, added = [], 0, []
    while i < len(lines):
        m = re.match(r'^(\d+),(\d+)$', lines[i])
        if m and i + 1 < len(lines) and '\t' in lines[i + 1]:
            blk, n = m.group(1), int(m.group(2))
            # gather block body up to next header
            j = i + 1
            while j < len(lines) and not (re.match(r'^\d+,\d+$', lines[j]) and j + 1 < len(lines) and '\t' in lines[j + 1]):
                j += 1
            body = lines[i + 1:j]
            var = [k for k, l in enumerate(body) if re.match(r'^80\d{7},\d+,', l)]
            uids = {int(body[k].split(',')[1]) for k in var}
            new = []
            if 44 in uids and len(blk) == 5:
                for uid, idx, name in CHARS:
                    if uid in uids:
                        continue
                    if any(f.startswith('90%s%02d' % (blk, idx)) for f in have[uid]):   # any take (Trixie starts at 01)
                        assert not any(l.startswith('80%s%02d,' % (blk, idx)) for l in body), (blk, idx)
                        new.append('80%s%02d,%d,[%s]' % (blk, idx, uid, name))
                        added.append((blk, name))
            if new:
                body = body[:var[-1] + 1] + new + body[var[-1] + 1:]
                out.append('%s,%d' % (blk, n + len(new)))
            else:
                out.append(lines[i])
            out += body
            i = j
            continue
        out.append(lines[i])
        i += 1
    return nl.join(out), added


def install():
    os.makedirs(BK, exist_ok=True)
    for L in LANGS:      # undo earlier ONDEMAND copies BEFORE touching comments.dat (undo restores the old directory)
        ondemand_undo(L)
    orig = zipfile.ZipFile(TARGETS[0][0]).read(member(LANGS[0]))
    if not os.path.exists(BK + 'comments.dat'):
        open(BK + 'comments.dat', 'wb').write(orig)
        shutil.copy2(pack(5), BK + 'CHRSND05.PAK')
        open(BK + 'README.txt', 'w').write('All 10 language comments.dat copies were identical to comments.dat here.\n'
                                           'Restore: moodfix.py restore (puts comments.dat back, copies CHRSND05.PAK back)\n')
    orig = open(BK + 'comments.dat', 'rb').read()
    shutil.copy2(BK + 'CHRSND05.PAK', pack(5))
    add_standins()
    txt, added = patch(orig.decode('latin1'))
    for blk, name in added:
        print('  +', blk, name)
    data = txt.encode('latin1')
    global CHARS
    full, CHARS = CHARS, CHARS[:2]          # the earlier Stevie + Robbie only version is also a known state
    prev = patch(orig.decode('latin1'))[0].encode('latin1')
    CHARS = full
    for path, L in TARGETS:
        cur = zipfile.ZipFile(path).read(member(L))
        assert cur in (orig, data, prev) or cur.count(b',[') <= data.count(b',['), path
        zipedit.put(path, [(member(L), data)])
    print('comments.dat patched in %d packs (%d lines added)' % (len(TARGETS), len(added)))
    # (the language-pack clip copies were useless and stay removed)


# The clips the game really uses for these per-character lines live in the LANGUAGE pack,
# <LANG>/AUDIO/COMMENTARY/PRELOADED/<file>.rsf (the CHRSND packs are never read for them). A line whose
# clip is missing there is skipped, mood animation included. So Stevie's/Robbie's clips are copied in.
# (Function names still say "ondemand" from an earlier attempt.)
def tail_file(L):
    return BK + 'ondemand_tail_%s.bin' % L


def ondemand_undo(L):
    """Cut the language pack back to its state before the ONDEMAND copies were added."""
    tf = tail_file(L)
    if not os.path.exists(tf):
        return
    blob = open(tf, 'rb').read()
    cd_off = int.from_bytes(blob[:8], 'little')
    with open(GAME + L + '.PAK', 'r+b') as f:
        f.truncate(cd_off)
        f.seek(cd_off)
        f.write(blob[8:])
    assert zipfile.ZipFile(GAME + L + '.PAK').testzip() is None


def ondemand_install():
    for L in LANGS:      # caller has undone earlier copies; snapshot the current directory for undo
        path = GAME + L + '.PAK'
        z = zipfile.ZipFile(path)
        cd_off = z.start_dir
        z.close()
        with open(path, 'rb') as f:
            f.seek(cd_off)
            open(tail_file(L), 'wb').write(cd_off.to_bytes(8, 'little') + f.read())
        add = []
        for uid, _, _ in CHARS:
            z = zipfile.ZipFile(pack(uid))
            names = z.namelist()
            lang = L if any(n.startswith(L + '/') for n in names) else 'GRC'
            for n in names:
                if n.startswith(lang + '/Audio/Commentary/PreLoaded/') and n.endswith('.rsf'):
                    add.append(('%s/AUDIO/COMMENTARY/PRELOADED/%s' % (L, n.split('/')[-1]), z.read(n)))
            z.close()
        zipedit.put(path, add)
        print('%s.PAK: %d on-demand clips added' % (L, len(add)))


def restore():
    for L in LANGS:
        ondemand_undo(L)
    orig = open(BK + 'comments.dat', 'rb').read()
    for path, L in TARGETS:
        zipedit.put(path, [(member(L), orig)])
    shutil.copy2(BK + 'CHRSND05.PAK', pack(5))
    print('restored')


if __name__ == '__main__':
    {'install': install, 'restore': restore}[sys.argv[1]]()
