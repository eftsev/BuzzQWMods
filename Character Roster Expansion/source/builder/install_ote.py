"""Over the Edge for every imported Quiz TV costume (2026-12-12): donor clips retargeted (ote2) onto the INSTALLED
costume's skeleton and written into its .ean in GLOBAL.PAK (nothing else of the costume changes).

usage: install_ote.py check|install [CHAR ...]
"""
import os
import shutil
import sys
import zipfile

import numpy as np

import es01
import ote2
import ote_map as OM
import skins_build as SB
import zipedit
from an_common import INST

import paths
ROOT = paths.WORK.rstrip('/')
BACKUP = os.path.join(ROOT, 'Backups', 'before-ote-2026-12-12')

# target character -> (donor char, donor cap, costumes to patch (None = all), prop rule)
PLAN = {
    'NERD': ('MONSTER', 'Monster', None, None),          # Dwayne <- Goblin
    'GINA': ('NURSE', 'Nurse', None, None),
    'SAKURA': ('CHEERY', 'Cheery', None, None),
    'NAPOLEON': ('GENERAL', 'General', None, None),      # Leon
    'CAVEGIRL': ('CHEERY', 'Cheery', None, 'clubgrip'),  # Rockelle (was Knight; user 2026-12-12): club in her own grip
    'ASH': ('GRAN', 'Gran', None, None),
    'ACTIONGIRL': ('NURSE', 'Nurse', None, None),        # Trixie
    'PELVIS': ('80SGIRL', '80sGirl', None, None),
    # Quiz TV costumes of QW characters: the character's own QW costume 1
    'QUIZMAN': ('QUIZMAN', 'Quizman', (4, 5, 6, 7), None),
    'WRESTLER': ('WRESTLER', 'Wrestler', (4, 5, 6, 7), None),
    'OVERLORD': ('OVERLORD', 'Overlord', (4, 5, 6), None),
    'MIME': ('MIME', 'Mime', (4,), None),
    'CHEERY': ('CHEERY', 'Cheery', (4,), None),
    '80SGIRL': ('80SGIRL', '80sGirl', (4,), None),
    'VAMPIRE': ('VAMPIRE', 'Vampire', (4,), None),
}
KNIGHT_SWORD, SWORD_HAND = 69, '-1'


def costumes(z, ch):
    pre = 'Global/GRAPHICS/BZ3_CONTESTANTS/BZ3_%s/' % ch
    out = []
    for n in z.namelist():
        if n.startswith(pre) and n.endswith('.emo'):
            stem = n[len(pre):-4]
            cap = stem.rstrip('0123456789')
            out.append((int(stem[len(cap):] or 0), cap, n))
    return sorted(out)


def club_joint(emo, S):
    """Rockelle's club: a non-body joint whose vertices reach the floor away from the legs."""
    R = OM.roles(S)
    body = set([R['pelvis']] + R['spine'] + R['neck'])
    for sg in ('-1', '+1'):
        body |= set(R['leg' + sg]) | set(R['arm' + sg]) | {j for f in R['fingers' + sg] for j in f}
    best = None
    for j in range(S['nj']):
        if j in body:
            continue
        pts = ote2.prop_axis(emo, j)
        if len(pts) < 30:
            continue
        ext = pts.max(0) - pts.min(0)
        if ext[2] > 0.35 * R['H'] and (best is None or len(pts) > best[1]):
            best = (j, len(pts))
    return best[0] if best else None


def main():
    mode = sys.argv[1]
    only = [a.upper() for a in sys.argv[2:]]
    z = zipfile.ZipFile(INST)
    entries = []
    for ch, (dn, dcap, which, prop) in PLAN.items():
        if only and ch not in only:
            continue
        for v, cap, n in costumes(z, ch):
            if which and v not in which:
                continue
            emo, ean = z.read(n), z.read(n[:-3] + 'ean')
            S = es01.parse(emo)
            pr = None
            if prop == 'clubgrip':
                cj = club_joint(emo, S)
                pr = ('grip', '+1', cj, 'BZ9_CAVEGIRL_IDLE_NEUTRAL.ANIM') if cj is not None else None
            elif prop == 'club':
                cj = club_joint(emo, S)
                pr = (KNIGHT_SWORD, SWORD_HAND, cj) if cj is not None else None
            new, rep = ote2.patch_ean(ean, emo, ch, z, (dn, dcap), prop=pr)
            summ = {s: (rep[s]['wrist_gap_max'], rep[s]['stand_frames'], rep[s]['dz']) for s in ote2.SUFFIXES}
            print('%-10s %-2d <- %-8s mapped %d/%d  prop %s  %s' % (ch, v, dn, rep['mapped'], rep['donor_joints'],
                                                                   pr, summ), flush=True)
            entries.append((n[:-3] + 'ean', new))
    z.close()
    if mode != 'install':
        return
    os.makedirs(os.path.join(BACKUP, 'disc'), exist_ok=True)
    dst = os.path.join(BACKUP, 'disc', 'GLOBAL.PAK')
    if not os.path.exists(dst):
        shutil.copy2(INST, dst)
        with open(os.path.join(BACKUP, 'README.txt'), 'w') as f:
            f.write('Before Over the Edge donor clips for TV costumes (install_ote.py). Restore: copy disc/GLOBAL.PAK '
                    'back to game/runtime/disc/PS3_GAME/USRDIR/GAME.\n')
    zipedit.put(INST, entries)
    chk = zipfile.ZipFile(INST)
    assert all(chk.read(n) == b for n, b in entries)
    print('GLOBAL.PAK: %d .ean written + verified' % len(entries))


if __name__ == '__main__':
    main()
