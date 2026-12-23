"""Face soot for imported characters: find each costume's face skin material."""
import struct
import emo_convert as E
import es01

FACE_NAME = 0xb85dbbf5          # QW AN.SOOT_FACE.SHADERANIM target (material name at +0xC)
FACE_PARAM = struct.pack('>I', 0x4e71c9d5)


def ema_mats(d):
    U16 = lambda o: struct.unpack('>H', d[o:o + 2])[0]
    U32 = lambda o: struct.unpack('>I', d[o:o + 4])[0]
    cnt = U16(4)
    offs = [U32(0x18 + 4 * i) for i in range(cnt)] + [len(d)]
    return [dict(at=offs[i], id=U32(offs[i] + 4), name=U32(offs[i] + 0xC),
                 face_param=FACE_PARAM in d[offs[i]:offs[i + 1]]) for i in range(cnt)]


def seg_joints(model):
    L = E.qw_layout(model)
    out = []
    for i in range(L['nseg']):
        r = L['seg'] + 0x10 + 0x80 * i
        offs = struct.unpack('>HH', model[r + 0x34:r + 0x38]); sz = struct.unpack('>HH', model[r + 0x38:r + 0x3c])
        js = set()
        for o, s in zip(offs, sz):
            js |= set(range(o // 0x30, (o + s) // 0x30))
        mat = struct.unpack('>I', model[L['segmat'] + 4 * i:L['segmat'] + 4 * i + 4])[0]
        out.append((mat, js))
    return out


def head_set(S):
    import fk
    W = fk.world(S['parent'], [fk.X(p[0:4], p[4:7]) for p in S['pose']])
    top = max(range(S['nj']), key=lambda j: W[j].t[2])
    hd = top
    desc = lambda j: [k for k, p in enumerate(S['parent']) if p == j]
    def all_desc(j):
        o = []
        for k in desc(j):
            o += [k] + all_desc(k)
        return o
    while len(all_desc(hd)) < 4:
        hd = S['parent'][hd]
    return {hd} | set(all_desc(hd))


COMMON = {0x707238a6, 0xfe3ee897}   # in every character with the face parameter (eyes/teeth), never QW's soot target


def face_material(model, ema):
    """-> (score, ema material dict) of the head's skin: has the soot face parameter, most of its vertices
    skinned to the head. None if no such material (e.g. the robot's box head)."""
    L = E.qw_layout(model)
    ids = [struct.unpack('>I', model[L['mats'] + 8 * i + 4:L['mats'] + 8 * i + 8])[0] for i in range(L['nmat'])]
    S = es01.parse(model)
    head = head_set(S)
    sj = seg_joints(model)
    best = None
    for m in ema_mats(ema):
        if not m['face_param'] or m['id'] not in ids or m['name'] in COMMON:
            continue
        mi = ids.index(m['id'])
        segs = [i for i, (mat, j) in enumerate(sj) if mat == mi]
        if not segs:
            continue
        js = set().union(*[sj[i][1] for i in segs])
        share = len(js & head) / len(js)
        nv = sum(struct.unpack('>H', model[L['seg'] + 0x10 + 0x80 * i + 8:L['seg'] + 0x10 + 0x80 * i + 10])[0] for i in segs)
        if share < 0.3:
            continue
        if best is None or nv * share > best[0]:
            best = (nv * share, m)
    return best
