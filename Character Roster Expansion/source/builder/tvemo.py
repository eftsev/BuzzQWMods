"""Buzz! Quiz TV (emo v0x0d, old Edge geometry) -> Quiz World (emo 0x0102) character model.

Everything is rotated 180 degrees about z (QW characters face the other way; verified: QW 80sGirl = TV 80sGirl
mesh rotated). Geometry is rebuilt QW-native:
  stream 0 (+0x18)  = positions F32x3 (input format 0)
  stream 1 (+0x1c)  = custom description (+0x6c): normal F16x3, uv F16x2, tangent F16x3 (stride 16)
  output (+0x70)    = QW's standard [pos F32x3, normal X11Y11Z10N, uv F16x2, tangent S16N x3] (stride 26)
Index and skinning blobs are copied (same flavours, 0x31). Skeleton ES00 (model-space bind poses, 4x4 inverse
binds) -> ES01 (parent-relative poses, 3x4 inverse binds).
"""
import math
import struct
import numpy as np

import fk
from tvcommon import U32, U16

ROT = (0.0, 0.0, 1.0, 0.0)              # 180 deg about z, quat (x, y, z, w)
A16 = lambda x: (x + 15) & ~15
A128 = lambda x: (x + 0x7F) & ~0x7F
PTRS = (0x10, 0x18, 0x1C, 0x40, 0x50, 0x54, 0x6C, 0x70)


def put32(b, o, v):
    b[o:o + 4] = struct.pack('>I', v)


def rotv(v):
    return (-v[0], -v[1], v[2])


# ------------------------------------------------------------------ TV layout
def tv_layout(t):
    mesh = U32(t, 0x20)
    S = mesh + 0x28
    L = dict(mesh=mesh, S=S, hash=U32(t, mesh + 4), nmat=U32(t, mesh + 8) & 0xFFFFFF,
             mats=mesh + U32(t, mesh + 0xC), matrix=mesh + U32(t, mesh + 0x10),
             seg=S + U32(t, S + 0xC), es=S + U32(t, S + 0x10), inv=S + U32(t, S + 0x14), segmat=S + U32(t, S + 0x18),
             nseg=U32(t, S + 8))
    L['nj'] = U16(t, L['es'] + 0xC)
    L['nodes'] = [U32(t, 0x20 + 4 * i) for i in range(1, U32(t, 8) + 1)]
    return L


def _sx(v, bits):
    m = 1 << (bits - 1)
    return np.where(v >= m, v - (1 << bits), v)


def tv_segments(t, L):
    """-> list of dicts: real vertex count, arrays pos/nrm/uv/tan (rotated), raw blobs and TV record fields."""
    sb = L['seg']
    out = []
    for i in range(L['nseg']):
        r = sb + 0x10 + 0x80 * i
        rec = t[r:r + 0x80]
        cfg = rec[:8]
        nv_field, ni = U16(rec, 8), U16(rec, 10)
        sizes = (U16(rec, 0x20), U16(rec, 0x22))
        ssz = sizes[0] + sizes[1]
        s = sb + U32(rec, 0x18)
        if cfg[2] != 4:
            out.append(dict(kind='custom', rec=rec, index=i))
            continue
        k = [n for n in range(nv_field, max(0, nv_field - 8), -1) if A16(n * 28) == ssz]
        assert k, ('vertex count', i, nv_field, ssz)
        nv = k[0]
        skin_sz = U16(rec, 0x34) + U16(rec, 0x36)
        assert skin_sz == A16(nv * 8), ('skin size', i, skin_sz, nv)
        A = np.frombuffer(t[s:s + 28 * nv], np.uint8).reshape(nv, 28)
        pos = A[:, 0:12].copy().view('>f4').astype(np.float64)
        n = A[:, 12:16].copy().view('>u4')[:, 0].astype(np.int64)
        nrm = np.stack([_sx(n & 0x7FF, 11) / 1023., _sx((n >> 11) & 0x7FF, 11) / 1023., _sx((n >> 22) & 0x3FF, 10) / 511.], 1)
        tan = A[:, 16:24].copy().view('>f2').astype(np.float64)
        uv = A[:, 24:28].copy().view('>f2').astype(np.float64)
        flip = np.array([-1.0, -1.0, 1.0])
        idx_at, idx_sz = sb + U32(rec, 0x10), U16(rec, 0x14) + U16(rec, 0x16)
        skin_at = sb + U32(rec, 0x3C)
        out.append(dict(kind='f4', index=i, rec=rec, nv=nv, ni=ni, cfg=cfg,
                        pos=pos * flip, nrm=nrm * flip, tan=tan[:, :3] * flip, uv=uv,
                        idx=t[idx_at:idx_at + idx_sz], idx_sizes=rec[0x14:0x18],
                        skin=t[skin_at:skin_at + skin_sz], skin_sizes=rec[0x34:0x38],
                        mat_offs=rec[0x2C:0x30], mat_sizes=rec[0x30:0x34]))
    return out


# ------------------------------------------------------------------ QW records
IN_DESC = bytes([3, 16, 3, 0, 0, 0, 0, 0,
                 0, 3, 3, 2, 6, 2, 0, 0,          # normal  F16 x3 -> slot 2
                 6, 3, 2, 5, 4, 8, 0, 0,          # uv      F16 x2 -> slot 8
                 10, 3, 3, 3, 6, 14, 0, 0])       # tangent F16 x3 -> slot 14
IN_STRIDE = 16


def io_size(nv, ni, idx_sz, msz):
    """Upper envelope of QW's +0x44 (no closed formula; QW max 49152)."""
    v = A16(int(33 * nv + 1.1 * msz + 0.7 * idx_sz + 3000))
    fit = A16(int(29.52 * nv + 0.69 * ni + 1.09 * msz + 2314 + 2700))     # least squares on all QW segments + max residual
    return min(max(v, fit), 49152)


def build_segment_table(segs, out_desc, tail_words):
    """segs: tv_segments() 'f4' entries in order. Returns segment-table bytes (records, payloads, reloc list)."""
    N = len(segs)
    P0 = A128(0x10 + 0x80 * N)
    pay = bytearray()
    recs = []

    def at(n_align=0x10):
        while (P0 + len(pay)) % n_align:
            pay.append(0)
        return P0 + len(pay)

    for sg in segs:
        nv, ni = sg['nv'], sg['ni']
        r = bytearray(0x80)
        start = at(0x80)
        # indexes
        idx_at = at()
        pay.extend(sg['idx'])
        # positions
        s0 = at()
        pay.extend(sg['pos'].astype('>f4').tobytes())
        s0_sz = A16(nv * 12)
        pay.extend(b'\0' * (s0 + s0_sz - (P0 + len(pay))))
        # stream 1 (raw QW stream for transplanted QW pieces, else our F16 layout)
        s1 = at()
        if 'raw_s1' in sg:
            pay.extend(sg['raw_s1'])
            s1_sz = sg['s1_sz']
        else:
            st = np.zeros((nv, IN_STRIDE), np.uint8)
            st[:, 0:6] = np.frombuffer(sg['nrm'].astype('>f2').tobytes(), np.uint8).reshape(nv, 6)
            st[:, 6:10] = np.frombuffer(sg['uv'].astype('>f2').tobytes(), np.uint8).reshape(nv, 4)
            st[:, 10:16] = np.frombuffer(sg['tan'].astype('>f2').tobytes(), np.uint8).reshape(nv, 6)
            pay.extend(st.tobytes())
            s1_sz = A16(nv * IN_STRIDE)
        pay.extend(b'\0' * (s1 + s1_sz - (P0 + len(pay))))
        # skinning
        sk = at()
        pay.extend(sg['skin'])
        # stream descriptions
        d_in = at()
        pay.extend(sg.get('in_desc', IN_DESC))
        d_out = at()
        pay.extend(out_desc)
        at(0x10)
        # record
        r[0:8] = sg['rec8'] if 'rec8' in sg else bytes([0x84, 11 + (ni - 1) // 1024, 0x00, 0xFF, 0xFF, 0xFF,
                                                         sg['cfg'][5], sg['cfg'][6]])
        struct.pack_into('>HH', r, 8, nv, ni)
        put32(r, 0xC, 0xFFFFFFFF)
        put32(r, 0x10, idx_at)
        r[0x14:0x18] = sg['idx_sizes']
        put32(r, 0x18, s0)
        put32(r, 0x1C, s1)
        struct.pack_into('>HH', r, 0x20, s0_sz, 0)
        put32(r, 0x24, s1_sz)
        r[0x34:0x38] = sg['mat_offs']
        r[0x38:0x3C] = sg['mat_sizes']
        r[0x3C:0x40] = sg['skin_sizes']
        put32(r, 0x40, sk)
        msz = U16(sg['mat_sizes'], 0) + U16(sg['mat_sizes'], 2)
        put32(r, 0x44, max(io_size(nv, ni, len(sg['idx']), msz), sg.get('io44', 0)))
        put32(r, 0x48, max(A16(nv * 5) + 32, sg.get('f48', 0)))
        put32(r, 0x6C, d_in)
        put32(r, 0x70, d_out)
        r[0x74:0x80] = tail_words
        recs.append(r)
        assert start <= idx_at
    at(0x80)
    seg = bytearray(struct.pack('>IIII', N, 0x10, 0, 0))
    for r in recs:
        seg += r
    seg += b'\0' * (P0 - len(seg))
    seg += pay
    list_at = len(seg)
    rel = [0x4, 0xC]
    for i in range(N):
        ro = 0x10 + 0x80 * i
        for f in PTRS:
            if U32(seg, ro + f):
                rel.append(ro + f)
    put32(seg, 8, len(rel))
    put32(seg, 0xC, list_at)
    seg += b''.join(struct.pack('>I', x) for x in rel)
    return bytes(seg)


# ------------------------------------------------------------------ skeleton
def skeleton(t, L):
    """-> (ES01 bytes, inverse-bind bytes 3x4 per joint, world transforms (rotated))."""
    es = L['es']
    total = U32(t, es + 8)
    blk = bytearray(t[es:es + total])
    assert blk[:4] == b'ES00', blk[:4]
    blk[:4] = b'ES01'
    nj = U16(blk, 0xC)
    pose_at = 0x14 + U32(blk, 0x14)
    par_at = 0x18 + U32(blk, 0x18)
    parents = [U16(blk, par_at + 2 * j) for j in range(nj)]
    parents = [p if p != 0xFFFF and p < nj else None for p in parents]
    raw = [fk.X(*(lambda f: (f[0:4], f[4:7]))(struct.unpack('>12f', blk[pose_at + 48 * j:pose_at + 48 * j + 48])))
           for j in range(nj)]
    # TV costumes 1-3 store model-space bind poses, costume 4 parent-relative ones: take the reading whose
    # joints lie inside the mesh
    pts = np.vstack([s['pos'] for s in tv_segments(t, L) if s['kind'] == 'f4'])
    ctr = pts.mean(0)
    cand = {'world': [fk.X(ROT) * X for X in raw],
            'local': [fk.X(ROT) * X for X in fk.world(parents, raw)]}
    score = {k: float(np.median([np.linalg.norm(np.array(X.t) - ctr) for X in w])) for k, w in cand.items()}
    world = cand[min(score, key=score.get)]
    for j in range(nj):
        p = parents[j]
        assert p is None or p < j, 'parent after child'
        loc = world[j] if p is None else world[p].inv() * world[j]
        f = list(struct.unpack('>12f', blk[pose_at + 48 * j:pose_at + 48 * j + 48]))
        f[0:4] = loc.q
        f[4:7] = loc.t
        struct.pack_into('>12f', blk, pose_at + 48 * j, *f)
    inv = bytearray()
    for Wj in world:
        I = Wj.inv()
        x, y, z, w = I.q
        R = [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
             [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
             [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]
        inv += struct.pack('>12f', *(R[0] + [I.t[0]] + R[1] + [I.t[1]] + R[2] + [I.t[2]]))
    return bytes(blk), bytes(inv), world, parents


# ------------------------------------------------------------------ camera
def pip_node(t, L):
    """TV camera node (CA.PIP<CHAR>PARENT) -> (node bytes, camera name hash, TV camera translation)."""
    for o in L['nodes'][::-1]:
        size = U32(t, o + 0xC)
        if size == 0x280:
            return o, U32(t, o + 0x44)
    raise ValueError('no PIP node')


def node_block(t, L, template_block):
    o, cam = pip_node(t, L)
    node = t[o:o + 0x280]
    blk = bytearray(node[:0x10]) + bytearray(16) + bytearray(node[0x10:])
    put32(blk, 0xC, 0x290)
    for k in range(6):
        put32(blk, 0x20 + 4 * k, U32(node, 0x10 + 4 * k) + 0x10)
    tm = struct.unpack('>16f', node[0x1F0:0x230])
    M = list(struct.unpack('>16f', template_block[0x200:0x240]))
    M[3], M[7], M[11] = -tm[3], 150.0, tm[11]
    blk[0x200:0x240] = struct.pack('>16f', *M)
    blk[0x240:0x290] = template_block[0x240:0x290]
    return bytes(blk), cam, (tm[3], tm[7], tm[11])


def esc_file(tv_esc, cam_id, tv_cam_t, template_esc):
    """QW .esc = the PIP camera: id + (vertical fov, horizontal fov) at the QW distance of 150."""
    i = tv_esc.find(b'\x45\xfa\x00\x00\x41\x20\x00\x00')
    if not (i > 0 and U32(tv_esc, i - 4) == cam_id):    # other near/far planes (Napoleon): find the record by id
        i = tv_esc.find(struct.pack('>I', cam_id), 0x20) + 4
    assert i > 4 and U32(tv_esc, i - 4) == cam_id, 'camera record'
    vf_tv = struct.unpack('>f', tv_esc[i + 0x48:i + 0x4C])[0]
    if not (0.05 < vf_tv < 1.5):
        vf_tv = 0.2481
    d = math.hypot(tv_cam_t[1], 0) or 100.0
    vf = 2 * math.atan(math.tan(vf_tv / 2) * abs(d) / 150.0)
    hf = 2 * math.atan(math.tan(vf / 2) * 16 / 9)
    out = bytearray(template_esc)
    put32(out, 0x24, cam_id)
    struct.pack_into('>f', out, 0x70, vf)
    struct.pack_into('>f', out, 0x78, hf)
    return bytes(out)


# ------------------------------------------------------------------ whole model
def convert(t, template_qw, user=None, names=None, removed=None, qw_skel=None, seg_edit=None, normalize_skin=True):
    """t: TV .emo bytes; template_qw: a QW character .emo (header, output description, node block).
    Returns (qw_emo bytes, info dict)."""
    import emo_convert as E
    L = tv_layout(t)
    T = E.qw_layout(template_qw)
    tr = T['seg'] + 0x10
    out_desc = template_qw[T['seg'] + U32(template_qw, tr + 0x70):T['seg'] + U32(template_qw, tr + 0x70) + 40]
    assert out_desc[:2] == b'\x04\x1a', out_desc[:8].hex()
    tail = template_qw[tr + 0x74:tr + 0x80]
    segs = tv_segments(t, L)
    custom = [s['index'] for s in segs if s['kind'] != 'f4']
    keep = [s for s in segs if s['kind'] == 'f4']
    tv_segmat = [U32(t, L['segmat'] + 4 * i) for i in range(L['nseg'])]
    segmat = [tv_segmat[s['index']] for s in keep]
    mat_list = None
    if seg_edit is not None:
        # seg_edit(segments, material ids) -> (segments, material ids); the material list is rebuilt from them
        tv_ids = [U32(t, L['mats'] + 8 * m + 4) for m in segmat]
        keep, ids = seg_edit(keep, tv_ids)
        mat_list = sorted(set(ids))
        segmat = [mat_list.index(x) for x in ids]
    es, inv, world, parents = skeleton(t, L)
    if qw_skel is not None:
        # bind the mesh to the template's own skeleton: qw_skel = {tv joint: qw joint} (unmatched -> ancestor)
        import tvreduce as R
        import emo_convert as E2
        to = [j for j in range(len(parents))]
        for j in range(len(parents)):
            k = j
            while k not in qw_skel:
                k = parents[k]
            to[j] = k
        keep = [R.remap_skin(s, to, qw_skel) for s in keep]
        TQ = E2.qw_layout(template_qw)
        es = template_qw[TQ['es']:TQ['es'] + U32(template_qw, TQ['es'] + 8)]
        nqj = U16(es, 0xC)
        inv = template_qw[TQ['inv']:TQ['inv'] + 48 * nqj]
        P = R.parse_es(es)
        parents = P['parents']
        world = fk.world(parents, [fk.X(struct.unpack('>4f', p[0:16]), struct.unpack('>3f', p[16:28])) for p in P['poses']])
    elif removed:
        import tvreduce as R
        to, new, kept = R.target_map(parents, removed)
        keep = [R.remap_skin(s, to, new) for s in keep]
        P = R.parse_es(es)
        nm = names if names is not None else P['names']
        parents = [None if parents[j] is None else new[parents[j]] for j in kept]
        es = R.build_es01([nm[j] for j in kept], parents, [P['poses'][j] for j in kept],
                          user or (0, b'', b'', b''))
        inv = b''.join(inv[48 * j:48 * j + 48] for j in kept)
        world = [world[j] for j in kept]
    elif user is not None or names is not None:
        es = add_user(es, user or (0, b'', b'', b''), names)
    if normalize_skin and not removed and qw_skel is None:
        # same skin layout as the in-game-proven reduced path (sorted weights, rebuilt 2-range palette)
        import tvreduce as R
        ident = list(range(len(parents)))
        keep = [R.remap_skin(s, ident, {j: j for j in ident}) for s in keep]
    seg = build_segment_table(keep, out_desc, tail)
    allpos = np.vstack([s['pos'] for s in keep])
    lo, hi = allpos.min(0), allpos.max(0)
    c, hx = (lo + hi) / 2, (hi - lo) / 2
    # mesh header
    mesh = 0x40
    mats_off = 0x90
    nmat = L['nmat'] if mat_list is None else len(mat_list)
    matrix_rel = max(0x140, A16(mats_off + 8 * nmat))
    segmat_rel = matrix_rel + 0x30
    seg_rel = A16(segmat_rel + 4 * len(keep))
    while (mesh + seg_rel) % 0x80:
        seg_rel += 0x10
    hdr = bytearray(seg_rel)
    put32(hdr, 4, L['hash'])
    put32(hdr, 8, 0x01000000 | nmat)
    put32(hdr, 0xC, 0x01000000)
    hdr[0x20:0x40] = struct.pack('>8f', c[0], c[1], c[2], 1.0, hx[0], hx[1], hx[2], 0.0)
    put32(hdr, 0x40, mats_off)
    put32(hdr, 0x44, matrix_rel)
    hdr[0x54:0x58] = struct.pack('>f', float(c[2] + hx[2]))
    S = 0x58
    put32(hdr, S + 4, U32(t, L['S'] + 4))
    put32(hdr, S + 8, len(keep))
    if mat_list is None:
        hdr[mats_off:mats_off + 8 * nmat] = t[L['mats']:L['mats'] + 8 * nmat]
    else:
        for k, x in enumerate(mat_list):
            struct.pack_into('>II', hdr, mats_off + 8 * k, 0, x)
    hdr[matrix_rel:matrix_rel + 0x30] = t[L['matrix']:L['matrix'] + 0x30]
    for k, v in enumerate(segmat):
        put32(hdr, segmat_rel + 4 * k, v)
    body = bytearray(hdr) + bytearray(seg)
    es_rel = A16(len(body))
    body += b'\0' * (es_rel - len(body))
    body += es
    body += b'\0' * (A16(len(body)) - len(body))
    inv_rel = len(body)
    body += inv
    for f, v in ((0xC, seg_rel), (0x10, es_rel), (0x14, inv_rel), (0x18, segmat_rel)):
        put32(body, S + f, v - S)
    node_at = A128(mesh + len(body))
    out = bytearray(node_at)
    out[0:0x30] = template_qw[0:0x30]
    put32(out, 0x30, mesh)
    put32(out, 0x34, node_at)
    out[mesh:mesh + len(body)] = body
    nb, cam, cam_t = node_block(t, L, template_qw[T['node']:T['node'] + 0x290])
    out += nb
    return bytes(out), dict(segments=len(keep), dropped_custom=custom, joints=L['nj'], materials=nmat,
                            cam=cam, cam_t=cam_t, world=world, parents=parents, size=len(out), joints_out=len(parents),
                            materials_out=mat_list)


# ------------------------------------------------------------------ user channels / joint names
def template_user(qw_emo):
    """QW skeleton's user-channel data: (nu, flags bytes, name hashes bytes, node-name hashes bytes)."""
    import emo_convert as E
    es = E.qw_layout(qw_emo)['es']
    nu = U16(qw_emo, es + 0xE)
    at = lambda o: es + o + U32(qw_emo, es + o)
    return nu, qw_emo[at(0x28):at(0x28) + nu], qw_emo[at(0x20):at(0x20) + 4 * nu], qw_emo[at(0x24):at(0x24) + 4 * nu]


def add_user(es_blk, user, names=None):
    """ES01 without user channels -> same skeleton with QW's user channels (and optional new joint names)."""
    nu, flags, unames, uinfo = user
    b = bytearray(es_blk)
    nj = U16(b, 0xC)
    assert U16(b, 0xE) == 0
    par = 0x18 + U32(b, 0x18)
    old_names = 0x1C + U32(b, 0x1C)
    jn = names if names is not None else [U32(b, old_names + 4 * j) for j in range(nj)]
    out = bytearray(b[:par + 2 * nj])
    f_at = len(out)
    out += flags
    out += b'\0' * (A16(len(out)) - len(out))
    n_at = len(out)
    out += struct.pack('>%dI' % nj, *jn)
    u_at = len(out)
    out += unames
    i_at = len(out)
    out += uinfo
    out += b'\0' * (A16(len(out)) - len(out))
    put32(out, 4, n_at)
    put32(out, 8, len(out))
    struct.pack_into('>H', out, 0xE, nu)
    for o, v in ((0x1C, n_at), (0x20, u_at), (0x24, i_at), (0x28, f_at)):
        put32(out, o, v - o)
    return bytes(out)
