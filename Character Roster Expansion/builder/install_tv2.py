"""Stage 2: Quiz TV costumes for characters Quiz World already has (built like stage 1: TV mesh + TV clips,
under the QW character's name; pie bones renamed to the QW script's names).
usage: install_tv2.py [install] [QWCHAR...]   (without 'install' = dry build + report only; scripts skip costumes already listed)"""
import os, sys, shutil, struct, zipfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import skins_build as SB, tvbuild, tvcommon, jmap, zipedit, scripts_patch
from an_common import CLEAN
from tvcommon import U32

import paths
ROOT = paths.WORK.rstrip('/')
disc = os.path.join(ROOT, 'game/runtime/disc/PS3_GAME/USRDIR/GAME')
patched = os.path.join(ROOT, 'game/runtime/dev_hdd0/game/BCES00647/USRDIR/Patched')
glob_pak = os.path.join(disc, 'GLOBAL.PAK')
script_paks = [os.path.join(disc, 'GLOBALSCRIPTS.PAK'), os.path.join(patched, 'GLOBALSCRIPTS.SDAT.dec')]

# QW character: (TV name, cap, script, QW pie bones, TV portrait base, TV costumes to add)
CHARS = {
    '80SGIRL':  ('80SGIRL', '80sGirl', 32, ('Rig_Spine3', 'RigHead'), '80sGirl', (4,)),
    'CHEERY':   ('CHEERY', 'Cheery', 9, ('RigSpine3', 'RigHead'), 'Cheery', (4,)),
    'MIME':     ('MIME', 'Mime', 4, ('Rig_Spine3', 'RigHead'), 'Mime', (4,)),
    'VAMPIRE':  ('VAMPIRE', 'Vampire', 34, ('RigSpine3', 'RigHead'), 'Vampire', (4,)),
#    'OVERLORD': ('VADAR', 'Overlord', 7, ('OverlordSpine3', 'OverlordHead'), 'Vader', (4,)),   # removed 2026-12-12 at user's request (Vadar4 looked wrong)
    'QUIZMAN':  ('QUIZMAN', 'Quizman', 6, ('RigSpine3', 'RigHead'), 'Quizman', (1, 2, 3, 4)),
    'WRESTLER': ('WRESTLER', 'Wrestler', 24, ('RigSpine3', 'RigHead'), 'Wrestler', (1, 2, 3, 4)),
}
SUF = ['', '_A', '_B', '_C']
RENAME = {'VADAR': ('OVERLORD',)}        # TV PIP node/camera ids -> the QW character's (from its costume 1)


def qw_ids(qw, cap):
    import emo_convert as E
    q = jmap.G.read(SB.ROOT % (qw, cap, 1, 'emo'))
    e = jmap.G.read(SB.ROOT % (qw, cap, 1, 'esc'))
    return U32(q, E.qw_layout(q)['node'] + 4), U32(e, 0x24)


def swap_words(b, old, new):
    b = bytearray(b)
    n = 0
    for o in range(0, len(b) - 3, 4):
        if U32(b, o) == old:
            struct.pack_into('>I', b, o, new)
            n += 1
    return bytes(b), n


def build_all(z, clean):
    entries, costumes, rep_all = [], {}, []
    have = {}
    for qw, (tv, cap, uid, bones, pbase, tvvs) in CHARS.items():
        nq = 3                                  # every one of these has 3 original costumes
        costumes[qw] = []
        for i, tvv in enumerate(tvvs):
            outv = nq + 1 + i
            tn, tp, tx = jmap.tv_skel(z, tv, tvv)
            s3, hd = jmap.pie_joints(tp, tx)
            qn = {s3: tvbuild.jh(bones[0]), hd: tvbuild.jh(bones[1])}
            files, rep = tvbuild.build_costume(z, clean, tv, tvv, qw, cap, outv, keep_bone_names=tuple(qn.values()),
                                               qw_names=qn)
            if tv in RENAME:
                t = z.read(tvcommon.tvname(z, tv, tvv, 'emo'))
                L = tvbuild.tvemo.tv_layout(t)
                o, tvcam = tvbuild.tvemo.pip_node(t, L)
                qnode, qcam = qw_ids(qw, cap)
                for k in list(files):
                    if k.endswith(('.emo', '.esc')):
                        files[k], a = swap_words(files[k], U32(t, o + 4), qnode)
                        files[k], b = swap_words(files[k], tvcam, qcam)
                        rep.setdefault('renamed', []).append((k[-3:], a, b))
            entries += sorted(files.items())
            portrait = 'BZ3_GUI_COSTUME_SEL_%s%s' % (pbase, SUF[tvv - 1])
            costumes[qw].append(('%s%d' % (cap, outv), portrait, rep['prefix'] + 'PIESPLAT_'))
            rep_all.append((qw, outv, 'TV%d' % tvv, rep['joints_in'], rep['joints_out'], rep['segments'],
                            len(rep['standins']), rep.get('renamed')))
            print(rep_all[-1], flush=True)
    return entries, costumes, rep_all


if __name__ == '__main__':
    z, clean = tvcommon.tvpak(), zipfile.ZipFile(CLEAN)
    only = [a for a in sys.argv[1:] if a != 'install']
    if only:
        for k in list(CHARS):
            if k not in only:
                del CHARS[k]
    entries, costumes, rep_all = build_all(z, clean)
    # portraits
    cs = 'Global/GRAPHICS/BZ3_GUI/ContSel.ete'
    inst = zipfile.ZipFile(glob_pak)
    have = {hh for hh, _ in SB.ete_rows(inst.read(cs))}
    tvcs = dict(tvbuild.tvmat2.tvmat.tv_ete_rows(z.read(cs)))
    extra = []
    for qw, lst in costumes.items():
        for _, p, _ in lst:
            k = SB.h(p + '.GTF')
            assert k in tvcs, p
            if k not in have:
                extra.append((k, tvcs[k]))
    contsel, _ = SB.ete(inst.read(cs), extra)
    inst.close()
    entries.append((cs, contsel))
    print('costumes', {k: [c[0] for c in v] for k, v in costumes.items()}, 'portraits added', len(extra))
    if 'install' not in sys.argv[1:]:
        sys.exit(0)
    bk = os.path.join(ROOT, 'Backups', 'before-tv-stage2-2026-12-11')
    if not os.path.isdir(bk):
        for t in [glob_pak] + script_paks:
            sub = 'disc' if t.startswith(disc) else 'Patched'
            os.makedirs(os.path.join(bk, sub), exist_ok=True)
            shutil.copy2(t, os.path.join(bk, sub, os.path.basename(t)))
        print('backed up to', bk)
    zipedit.put(glob_pak, entries)
    chk = zipfile.ZipFile(glob_pak)
    assert all(chk.read(n) == b for n, b in entries)
    chk.close()
    print('GLOBAL.PAK: %d entries written + verified' % len(entries))
    for t in script_paks:
        zz = zipfile.ZipFile(t)
        out = []
        for qw, lst in costumes.items():
            nm = 'Global/SCRIPTS/character_%d.clu' % CHARS[qw][2]
            d = zz.read(nm)
            for src, p, pie in lst:
                if qw == 'OVERLORD':          # two region lists (default + USA): add to both
                    for region in ('default', 'USA'):
                        d = scripts_patch.add_costume_to(d, src.upper(), p, pie, region)
                else:
                    d = scripts_patch.add_costume(d, src.upper(), p, pie)
            out.append((nm, d))
        zz.close()
        zipedit.put(t, out)
        print(os.path.basename(t), 'scripts:', [n.split('/')[-1] for n, _ in out])
