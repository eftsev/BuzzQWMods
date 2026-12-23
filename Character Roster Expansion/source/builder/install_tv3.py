"""Stage 2b (2026-12-12): the 5 costumes still missing after surveying QTV EU/USA, QW USA/AU and UMQ.

  Overlord_US1  QW's own green Overlord: already in GLOBAL.PAK, only listed for USA -> script only
  Overlord4     QTV EU Vadar4  (green, colour-shift cape)
  Overlord5     QTV USA Vadar_US1 (red)
  Overlord6     QTV USA Vadar_US2 (white, blue cape)
  Sakura5       QTV USA Sakura_US1 (navy sailor top)

usage: install_tv3.py preview [KEY...]   build only + textured preview sheets (writes nothing to the game)
       install_tv3.py install [KEY...]   back up, then install (KEY = OVERLORD_US1 OVERLORD4 OVERLORD5 OVERLORD6 SAKURA5)
"""
import os
import shutil
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import skins_build as SB
import tvbuild
import tvcommon
import tvsource
import jmap
import zipedit
import scripts_patch
import install_tv2 as T2
from an_common import CLEAN
from tvcommon import U32

ROOT = T2.ROOT
glob_pak, script_paks = T2.glob_pak, T2.script_paks
BACKUP = os.path.join(ROOT, 'Backups', 'before-tv-stage2b-2026-12-12')
PREVIEW = os.environ.get('PREVIEW_DIR', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'preview_stage2b'))

# key: (source 'EU'|'US', TV char, TV number (US = tvsource alias), QW char, cap, out number, script uid,
#       pie bones, TV portrait)
BUILD = {
    'OVERLORD4': ('EU', 'VADAR', 4, 'OVERLORD', 'Overlord', 4, 7, ('OverlordSpine3', 'OverlordHead'),
                  'BZ3_GUI_COSTUME_SEL_Vader_C'),
    'OVERLORD5': ('US', 'VADAR', 5, 'OVERLORD', 'Overlord', 5, 7, ('OverlordSpine3', 'OverlordHead'),
                  'BZ3_GUI_COSTUME_SEL_Vader_US'),
    'OVERLORD6': ('US', 'VADAR', 6, 'OVERLORD', 'Overlord', 6, 7, ('OverlordSpine3', 'OverlordHead'),
                  'BZ3_GUI_COSTUME_SEL_Vader_A_US'),
    'SAKURA5': ('US', 'SAKURA', 5, 'SAKURA', 'Sakura', 5, 25, ('SakuraRigSpine3', 'SakuraRigHead'),
                'BZ3_GUI_COSTUME_SEL_Sakura_US'),
}
# menu order for Overlord after the 3 originals: green (QW), red, white/blue, green/purple
SCRIPT_ONLY = {'OVERLORD_US1': (7, 'OVERLORD_US1', 'BZ9_GUI_COSTUME_SEL_Overlord_US', 'BZ9_OVERLORD_US_PIESPLAT_')}
ORDER = ['OVERLORD_US1', 'OVERLORD5', 'OVERLORD6', 'OVERLORD4', 'SAKURA5']


# QW costume whose own materials are the templates (same shaders in Quiz TV / closest QW look)
TWINS = {'OVERLORD5': ('OVERLORD', 'Overlord2'), 'OVERLORD6': ('OVERLORD', 'Overlord2'),
         'OVERLORD4': ('OVERLORD', 'Overlord_US1')}


def build(key, src, clean):
    if key not in TWINS:
        return _build(key, src, clean)
    import twin, tvmat2
    files, rep = _build(key, src, clean)              # pass 1: geometry for the body-part vote
    tw = twin.qw_costume(*TWINS[key])
    blocks, glow, votes = twin.plan(files, tw)
    tvmat2.TWIN = {'blocks': blocks, 'glow': glow, 'tex': twin.twin_textures(tw)}
    try:
        files, rep = _build(key, src, clean)          # pass 2: twin materials
    finally:
        tvmat2.TWIN = None
    rep['twin'] = (TWINS[key][1], votes)
    return files, rep


def _build(key, src, clean):
    srcname, tv, tvv, qw, cap, outv, uid, bones, portrait = BUILD[key]
    z = src[srcname]
    if qw == tv:            # a character we imported whole (stage 1): its own bone names, no renaming
        files, rep = tvbuild.build_costume(z, clean, tv, tvv, qw, cap, outv, keep_bone_names=bones)
        return files, rep
    tn, tp, tx = jmap.tv_skel(z, tv, tvv)
    s3, hd = jmap.pie_joints(tp, tx)
    qn = {s3: tvbuild.jh(bones[0]), hd: tvbuild.jh(bones[1])}
    files, rep = tvbuild.build_costume(z, clean, tv, tvv, qw, cap, outv, keep_bone_names=tuple(qn.values()),
                                       qw_names=qn)
    if tv in T2.RENAME:     # Vadar's PIP node/camera ids -> Overlord's
        t = z.read(tvcommon.tvname(z, tv, tvv, 'emo'))
        L = tvbuild.tvemo.tv_layout(t)
        o, tvcam = tvbuild.tvemo.pip_node(t, L)
        qnode, qcam = T2.qw_ids(qw, cap)
        for k in list(files):
            if k.endswith(('.emo', '.esc')):
                files[k], a = T2.swap_words(files[k], U32(t, o + 4), qnode)
                files[k], b = T2.swap_words(files[k], tvcam, qcam)
                rep.setdefault('renamed', []).append((k[-3:], a, b))
    return files, rep


def portrait_image(src, name):
    import numpy as np
    from PIL import Image
    import texpreview
    cs = dict(tvbuild.tvmat2.tvmat.tv_ete_rows(src['EU'].read('Global/GRAPHICS/BZ3_GUI/ContSel.ete')))
    g = cs.get(SB.h(name + '.GTF'))
    if g is None:
        return None
    return Image.fromarray((texpreview._tex_image(g) * 255).astype(np.uint8))


def main():
    mode = sys.argv[1]
    keys = [k for k in sys.argv[2:]] or list(ORDER)
    assert mode in ('preview', 'install') and all(k in ORDER for k in keys), sys.argv
    src = {'EU': tvcommon.tvpak(), 'US': tvsource.USView()}
    clean = zipfile.ZipFile(CLEAN)
    built = {}
    for key in [k for k in ORDER if k in keys and k in BUILD]:
        files, rep = build(key, src, clean)
        built[key] = (files, rep)
        print(key, 'joints %s->%s segs %s mats %s tex %s standins %d renamed %s' % (
            rep['joints_in'], rep['joints_out'], rep['segments'], rep.get('materials'), rep.get('textures'),
            len(rep['standins']), rep.get('renamed')), flush=True)
        if 'twin' in rep:
            print('   twin', rep['twin'][0], rep['twin'][1], ' shaders added', rep.get('shaders_added'), flush=True)
    if mode == 'preview':
        import texpreview
        os.makedirs(PREVIEW, exist_ok=True)
        for key, (files, rep) in built.items():
            out = os.path.join(PREVIEW, key + '.png')
            texpreview.sheet(files, rep['prefix'], portrait_image(src, BUILD[key][8]), out, key)
            print('preview', out)
        return
    # ---------------- install
    if not os.path.isdir(BACKUP):
        for t in [glob_pak] + script_paks:
            sub = 'disc' if t.startswith(T2.disc) else 'Patched'
            os.makedirs(os.path.join(BACKUP, sub), exist_ok=True)
            shutil.copy2(t, os.path.join(BACKUP, sub, os.path.basename(t)))
        with open(os.path.join(BACKUP, 'README.txt'), 'w') as f:
            f.write('Before the 5 extra costumes (Overlord_US1 in the default list, Overlord4-6, Sakura5).\n'
                    'Restore: copy disc/* to game/runtime/disc/PS3_GAME/USRDIR/GAME and Patched/* to '
                    'game/runtime/dev_hdd0/game/BCES00647/USRDIR/Patched.\n')
        print('backed up to', BACKUP)
    entries = []
    for key, (files, rep) in built.items():
        entries += sorted(files.items())
    cs = 'Global/GRAPHICS/BZ3_GUI/ContSel.ete'
    inst = zipfile.ZipFile(glob_pak)
    have = {hh for hh, _ in SB.ete_rows(inst.read(cs))}
    tvcs = dict(tvbuild.tvmat2.tvmat.tv_ete_rows(src['EU'].read(cs)))
    extra = []
    for key in built:
        k = SB.h(BUILD[key][8] + '.GTF')
        if k not in have:
            extra.append((k, tvcs[k]))
    if extra:
        contsel, _ = SB.ete(inst.read(cs), extra)
        entries.append((cs, contsel))
    inst.close()
    if entries:
        zipedit.put(glob_pak, entries)
        chk = zipfile.ZipFile(glob_pak)
        assert all(chk.read(n) == b for n, b in entries)
        chk.close()
    print('GLOBAL.PAK: %d entries written + verified, portraits added %d' % (len(entries), len(extra)))
    # scripts: costumes appended in ORDER
    adds = {}
    for key in [k for k in ORDER if k in keys]:
        if key in SCRIPT_ONLY:
            uid, source, portrait, pie = SCRIPT_ONLY[key]
        else:
            _, _, _, qw, cap, outv, uid, _, portrait = BUILD[key]
            source, pie = '%s%d' % (qw, outv), built[key][1]['prefix'] + 'PIESPLAT_'
        adds.setdefault(uid, []).append((source, portrait, pie))
    for t in script_paks:
        zz = zipfile.ZipFile(t)
        out = []
        for uid, lst in adds.items():
            nm = 'Global/SCRIPTS/character_%d.clu' % uid
            d = zz.read(nm)
            for source, portrait, pie in lst:
                regions = ('default', 'USA') if uid == 7 else ('default',)
                for region in regions:
                    if uid == 7 and region == 'USA' and source == 'OVERLORD_US1':
                        continue                    # already the USA list's first costume
                    d = scripts_patch.add_costume_to(d, source, portrait, pie, region)
            out.append((nm, d))
        zz.close()
        zipedit.put(t, out)
        print(os.path.basename(t), 'scripts:', [n.split('/')[-1] for n, _ in out])


if __name__ == '__main__':
    main()
