"""Quiz World scripts for imported Quiz TV characters (QW-style character_N.clu from the Vampire template)."""
import lua51 as L
import scripts_patch as SP

S = 'Global/SCRIPTS/'

# name: uid, folder/cap (CD_STREAM), male, pie-fight bones (QW scripts take 2), portrait base, display name
CHARS = {
    'STEVIE': dict(uid=5, cap='Stevie', male=True, bones=('StevieSpine3', 'StevieHead'), portrait='Stevie',
                   name='Stevie'),
    # stage 1 (2026-12-11): the other Quiz TV-only characters, same ids as in Quiz TV (free in QW)
    'NERD': dict(uid=2, cap='Nerd', male=True, bones=('Nerd_Spine3', 'Nerd_Head'), portrait='Nerd', name='Dwayne'),
    'PELVIS': dict(uid=3, cap='Pelvis', male=True, bones=('PelvisSpine3', 'PelvisHead'), portrait='Pelvis',
                   name='Pelvis'),
    'ACTIONGIRL': dict(uid=8, cap='ActionGirl', male=False, bones=('AGirl_Spine3', 'AGirl_Head'), portrait='Trixie',
                       name='Trixie'),
    'GINA': dict(uid=12, cap='Gina', male=False, bones=('GinaSpine2', 'GinaHead'), portrait='Gina', name='Gina'),
    'ASH': dict(uid=13, cap='Ash', male=True, bones=('AshSpine3', 'AshHead'), portrait='Ash', name='Ash'),
    'NAPOLEON': dict(uid=18, cap='Napoleon', male=True, bones=('Nap_Spine3', 'Nap_Head'), portrait='Napoleon',
                     name='Leon'),
    'SAKURA': dict(uid=25, cap='Sakura', male=False, bones=('SakuraRigSpine3', 'SakuraRigHead'), portrait='Sakura',
                   name='Sakura'),
    'CAVEGIRL': dict(uid=35, cap='CaveGirl', male=False, bones=('Cavegirl_SpineCATRigSpine1', 'Cavegirl_Head'),
                     portrait='CaveGirl', name='Rockelle'),
}


def character_script(vampire, ch, prefixes):
    """vampire: QW character_34.clu bytes; prefixes: pie material prefix per costume (4)."""
    c = CHARS[ch]
    cap, p, uid = c['cap'], c['portrait'], c['uid']
    ren = {
        'MODEL_VAMPIRE': 'MODEL_' + ch, 'VAMPIRE': ch, 'Vampire': cap,
        'CharacterName_34': 'CharacterName_%d' % uid,
        'BZ9_GUI_CONT_SEL_Vampire': 'BZ3_GUI_CONT_SEL_' + p,
        'BZ9_GUI_CONT_SEL_Vampire_OFF': 'BZ3_GUI_CONT_SEL_%s_OFF' % p,
        'VAMPIRE1': ch + '1', 'VAMPIRE2': ch + '2', 'VAMPIRE3': ch + '3',
        'BZ9_GUI_COSTUME_SEL_Vampire': 'BZ3_GUI_COSTUME_SEL_' + p,
        'BZ9_GUI_COSTUME_SEL_Vampire_A': 'BZ3_GUI_COSTUME_SEL_%s_A' % p,
        'BZ9_GUI_COSTUME_SEL_Vampire_B': 'BZ3_GUI_COSTUME_SEL_%s_B' % p,
        'BZ9_VAMPIRE_PIESPLAT_': prefixes[0] + 'PIESPLAT_',
        'BZ9_VAMPIRE_ALT01_PIESPLAT_': prefixes[1] + 'PIESPLAT_',
        'BZ9_VAMPIRE_ALT02_PIESPLAT_': prefixes[2] + 'PIESPLAT_',
        'RigSpine3': c['bones'][0], 'RigHead': c['bones'][1],
        # no over-the-edge camera exists for TV characters in the QW studio: use the Knight's
        'CAMERA_OVERTHEEDGE_ELIMINATION_VAMPIRE_PARENT': 'CAMERA_OVERTHEEDGE_ELIMINATION_KNIGHT_PARENT',
        'CAMERA_OVERTHEEDGE_ELIMINATION_VAMPIRE_CAMERA': 'CAMERA_OVERTHEEDGE_ELIMINATION_KNIGHT_CAMERA',
        'ANIMATION_CAMERA_OVERTHEEDGE_VAMPIRE_ELIMINATION': 'ANIMATION_CAMERA_OVERTHEEDGE_KNIGHT_ELIMINATION',
        'ANIMATION_CAMERA_OVERTHEEDGE_VAMPIRE_ELIMINATION_FOV': 'ANIMATION_CAMERA_OVERTHEEDGE_KNIGHT_ELIMINATION_FOV',
    }
    chunk = L.load(vampire)
    f = chunk.main
    seen = set()
    for i, (t, v) in enumerate(f['consts']):
        if t == 4 and v in ren:
            f['consts'][i] = (4, ren[v])
            seen.add(v)
        elif t == 3 and L.fnum(v) == 34.0:
            f['consts'][i] = (3, L.num(float(uid)))
            seen.add(34)
    missing = (set(ren) | {34}) - seen
    assert not missing, missing
    op, a, b, cc, _ = L.decode(f['code'][2])
    assert op == 'LOADBOOL' and a == 0 and L.decode(f['code'][3])[0] == 'SETGLOBAL'
    f['code'][2] = L.abc('LOADBOOL', 0, 1 if c['male'] else 0, 0)
    if f['src']:
        f['src'] = f['src'].replace('34', str(uid))
    out = chunk.dump()
    return SP.add_costume(out, ch + '4', 'BZ3_GUI_COSTUME_SEL_%s_C' % p, prefixes[3] + 'PIESPLAT_')


def patch(read, chars, prefixes):
    """read(name) -> current script bytes. prefixes: {char: [4 prefixes]}. Returns {name: bytes}."""
    out = {}
    roster = read(S + 'characterlist.clu')
    for ch in chars:
        out[S + 'character_%d.clu' % CHARS[ch]['uid']] = character_script(read(S + 'character_34.clu'), ch,
                                                                           prefixes[ch])
        roster = SP.add_to_roster(roster, 'Character_%d' % CHARS[ch]['uid'])
    out[S + 'characterlist.clu'] = roster
    out[S + 'quizsupportcode_contestants.clu'] = SP.contestants(read(S + 'quizsupportcode_contestants.clu'), list(chars))
    out[S + 'quizsupportcode_contestants_edge.clu'] = SP.gunge_exceptions(
        read(S + 'quizsupportcode_contestants_edge.clu'), list(chars))
    return out
