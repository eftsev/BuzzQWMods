"""Quiz World script changes for the RobotSuit (character 46) and extra costumes.

patch(read) -> {zip name: new bytes}; read(name) returns the current script bytes.
"""
import lua51 as L

S = 'Global/SCRIPTS/'


def _find(f, op, a=None, k=None):
    """pcs of instructions `op` (optionally register a / constant string k in Bx or RK C)."""
    out = []
    for pc, ins in enumerate(f['code']):
        o, ra, b, c, bx = L.decode(ins)
        if o != op or (a is not None and ra != a):
            continue
        if k is not None:
            idx = bx if op in ('LOADK', 'GETGLOBAL', 'SETGLOBAL') else (b - 256 if op == 'SETTABLE' else c - 256)
            if idx < 0 or f['consts'][idx] != (4, k):
                continue
        out.append(pc)
    return out


def _rk(f, t, v):
    i = L.const(f, t, v)
    assert i < 256, 'constant index too large for RK'
    return i + 256


def robot_script(vampire):
    ch = L.load(vampire)
    f = ch.main
    ren = {
        'MODEL_VAMPIRE': 'MODEL_ROBOTSUIT', 'VAMPIRE': 'ROBOTSUIT', 'Vampire': 'RobotSuit',
        'CharacterName_34': 'CharacterName_46',
        'BZ9_GUI_CONT_SEL_Vampire': 'MUM_GUI_CONT_SEL_RobotSuit',
        'BZ9_GUI_CONT_SEL_Vampire_OFF': 'MUM_GUI_CONT_SEL_RobotSuit_OFF',
        'VAMPIRE1': 'ROBOTSUIT1', 'VAMPIRE2': 'ROBOTSUIT2', 'VAMPIRE3': 'ROBOTSUIT3',
        'BZ9_GUI_COSTUME_SEL_Vampire': 'MUM_GUI_COSTUME_SEL_RobotSuit',
        'BZ9_GUI_COSTUME_SEL_Vampire_A': 'MUM_GUI_COSTUME_SEL_RobotSuit_A',
        'BZ9_GUI_COSTUME_SEL_Vampire_B': 'MUM_GUI_COSTUME_SEL_RobotSuit_B',
        'BZ9_VAMPIRE_PIESPLAT_': 'BZ9_ROBOTSUIT_PIESPLAT_',
        'BZ9_VAMPIRE_ALT01_PIESPLAT_': 'BZ9_ROBOTSUIT_ALT01_PIESPLAT_',
        'BZ9_VAMPIRE_ALT02_PIESPLAT_': 'BZ9_ROBOTSUIT_ALT02_PIESPLAT_',
        'RigSpine3': 'RigBox_01', 'RigHead': 'RigRobotHead',          # Music Quiz's pie bones for the robot
        # no over-the-edge camera exists for the robot in the QW studio: use the Knight's
        'CAMERA_OVERTHEEDGE_ELIMINATION_VAMPIRE_PARENT': 'CAMERA_OVERTHEEDGE_ELIMINATION_KNIGHT_PARENT',
        'CAMERA_OVERTHEEDGE_ELIMINATION_VAMPIRE_CAMERA': 'CAMERA_OVERTHEEDGE_ELIMINATION_KNIGHT_CAMERA',
        'ANIMATION_CAMERA_OVERTHEEDGE_VAMPIRE_ELIMINATION': 'ANIMATION_CAMERA_OVERTHEEDGE_KNIGHT_ELIMINATION',
        'ANIMATION_CAMERA_OVERTHEEDGE_VAMPIRE_ELIMINATION_FOV': 'ANIMATION_CAMERA_OVERTHEEDGE_KNIGHT_ELIMINATION_FOV',
    }
    seen = set()
    for i, (t, v) in enumerate(f['consts']):
        if t == 4 and v in ren:
            f['consts'][i] = (4, ren[v])
            seen.add(v)
        elif t == 3 and L.fnum(v) == 34.0:
            f['consts'][i] = (3, L.num(46.0))
            seen.add(34)
    missing = (set(ren) | {34}) - seen
    assert not missing, missing
    op, a, b, c, _ = L.decode(f['code'][2])
    assert op == 'LOADBOOL' and a == 0 and L.decode(f['code'][3])[0] == 'SETGLOBAL'
    f['code'][2] = L.abc('LOADBOOL', 0, 1, 0)                       # CD_ISMALE = true
    if f['src']:
        f['src'] = f['src'].replace('34', '46')
    return ch.dump()


def add_to_roster(data, entry='Character_46', key='default'):
    ch = L.load(data)
    f = ch.main
    st = _find(f, 'SETTABLE', k=None)
    tgt = [pc for pc in st if L.decode(f['code'][pc])[2] - 256 >= 0 and f['consts'][L.decode(f['code'][pc])[2] - 256] == (4, key)]
    assert len(tgt) == 1, tgt
    sl = tgt[0] - 1
    op, a, n, c, _ = L.decode(f['code'][sl])
    assert op == 'SETLIST' and c == 1, (op, a, n, c)
    names = [f['consts'][L.decode(f['code'][pc])[4]][1] for pc in range(sl - n, sl)]
    if entry in names:
        return data
    reg = a + n + 1
    L.insert_code(f, sl, [L.abx('LOADK', reg, L.sconst(f, entry))])
    f['code'][sl + 1] = L.abc('SETLIST', a, n + 1, 1)
    f['ms'] = max(f['ms'], reg + 1)
    return ch.dump()


def _call_before_return(f, calls):
    """calls: list of (table global, field, [string args]) appended before the final RETURN, using r0.."""
    ret = len(f['code']) - 1
    assert L.decode(f['code'][ret])[0] == 'RETURN'
    code = []
    for g, field, args in calls:
        code.append(L.abx('GETGLOBAL', 0, L.sconst(f, g)))
        code.append(L.abc('GETTABLE', 0, 0, _rk(f, 4, field)))
        for i, s in enumerate(args):
            code.append(L.abx('LOADK', 1 + i, L.sconst(f, s)))
        code.append(L.abc('CALL', 0, len(args) + 1, 1))
        f['ms'] = max(f['ms'], len(args) + 1)
    L.insert_code(f, ret, code)


def contestants(data, chars):
    ch = L.load(data)
    pip, reg = ch.main['subs'][1], ch.main['subs'][4]
    have = set(L.strings(ch.main))
    new = [c for c in chars if 'CAMERA_%s_PIP' % c not in have]
    _call_before_return(pip, [('ResourceManagement', 'AddEdgeModelMapping', ['CAMERA_%s_PIP' % c, 'CA.PIP%sPARENT' % c]) for c in new])
    _call_before_return(reg, [('Contestants', 'RegisterCharacter', [c]) for c in new])
    return ch.dump()


def gunge_exceptions(data, chars):
    ch = L.load(data)
    f = ch.main
    have = set(L.strings(f))
    at = _find(f, 'SETTABLE', k=None)
    last = max(pc for pc in at if f['consts'][L.decode(f['code'][pc])[3] - 256 if L.decode(f['code'][pc])[3] >= 256 else 0] == (4, 'NO_ALTERNATIVE_AVAILABLE'))
    code = []
    for c in chars:
        for k in ('MODEL_%s_GUNGED_ANIMATION' % c, 'MODEL_%s_GUNGED_SHADER_ANIM' % c):
            if k in have:
                continue
            code += [L.abx('GETGLOBAL', 0, L.sconst(f, 'ContestantsEdge')),
                     L.abc('GETTABLE', 0, 0, _rk(f, 4, 'GeneralAnimationExceptions')),
                     L.abc('SETTABLE', 0, _rk(f, 4, k), _rk(f, 4, 'NO_ALTERNATIVE_AVAILABLE'))]
    L.insert_code(f, last + 1, code)
    return ch.dump()


def add_costume(data, source, portrait, pie):
    """Append a costume {source, selected_portrait, pie_material} to CD_CS_COSTUMES['default']."""
    ch = L.load(data)
    f = ch.main
    if (4, source) in f['consts']:
        return data
    g = _find(f, 'SETGLOBAL', k='CD_CS_COSTUMES')
    assert len(g) == 1
    sl = g[0] - 2
    op, a, n, c, _ = L.decode(f['code'][sl])
    assert op == 'SETLIST' and c == 1, (op, a, n, c)
    reg = a + n + 1
    code = [L.abc('NEWTABLE', reg, 0, 3)]
    for k, v in (('source', source), ('selected_portrait', portrait), ('pie_material', pie)):
        code.append(L.abc('SETTABLE', reg, _rk(f, 4, k), _rk(f, 4, v)))
    L.insert_code(f, sl, code)
    f['code'][sl + len(code)] = L.abc('SETLIST', a, n + 1, 1)
    f['ms'] = max(f['ms'], reg + 1)
    return ch.dump()


def add_costume_to(data, source, portrait, pie, region='default'):
    """Like add_costume, but into CD_CS_COSTUMES[region] (scripts with several region lists, e.g. Overlord)."""
    ch = L.load(data)
    f = ch.main
    g = _find(f, 'SETGLOBAL', k='CD_CS_COSTUMES')
    assert len(g) == 1
    start = _find(f, 'SETGLOBAL', k='CD_CS_CHARACTER')[0]
    st = [pc for pc in _find(f, 'SETTABLE', k=region) if start < pc < g[0]]
    assert len(st) == 1, st
    sl = st[0] - 1
    op, a, n, c, _ = L.decode(f['code'][sl])
    assert op == 'SETLIST' and c == 1, (op, a, n, c)
    prev = [pc for pc in _find(f, 'SETLIST') if pc < sl]
    lo = max(prev) if prev else start
    for pc in _find(f, 'SETTABLE', k='source'):        # already in this list: nothing to do
        if lo < pc < sl:
            _, _, _, cc, _ = L.decode(f['code'][pc])
            if cc >= 256 and f['consts'][cc - 256] == (4, source):
                return data
    reg = a + n + 1
    code = [L.abc('NEWTABLE', reg, 0, 3)]
    for k, v in (('source', source), ('selected_portrait', portrait), ('pie_material', pie)):
        code.append(L.abc('SETTABLE', reg, _rk(f, 4, k), _rk(f, 4, v)))
    L.insert_code(f, sl, code)
    f['code'][sl + len(code)] = L.abc('SETLIST', a, n + 1, 1)
    f['ms'] = max(f['ms'], reg + 1)
    return ch.dump()


def patch(read):
    out = {}
    out[S + 'character_46.clu'] = robot_script(read(S + 'character_34.clu'))
    out[S + 'characterlist.clu'] = add_to_roster(read(S + 'characterlist.clu'))
    out[S + 'quizsupportcode_contestants.clu'] = contestants(read(S + 'quizsupportcode_contestants.clu'), ['ROBOTSUIT'])
    out[S + 'quizsupportcode_contestants_edge.clu'] = gunge_exceptions(read(S + 'quizsupportcode_contestants_edge.clu'), ['ROBOTSUIT'])
    out[S + 'character_42.clu'] = add_costume(read(S + 'character_42.clu'), 'NURSE4', 'BZ9_GUI_COSTUME_SEL_Nurse_C',
                                              'BZ9_NURSE_ALT03_PIESPLAT_')
    return out
