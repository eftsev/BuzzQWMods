"""Music Quiz (emo v1.6) -> Quiz World (emo v1.1) character model conversion.

Layout learned from the 12 characters both games ship:
  QW file : header 0x30 | u32 mesh table @0x30 | u32 node table @0x34 | mesh @0x40 | node block (0x290)
  UMQ file: header 0x20 | tables @0x30 (mesh) / 0x34.. (4 camera nodes) | nodes | mesh | camera records
  mesh    : +0x00 hdr, +0x08 u8 1 | u24 materials, +0x20 bounds, +0x40 u32 off(materials) u32 off(matrix)
            QW  +0x50 (0, f32 top height), S @ +0x58
            UMQ +0x50 zeros,               S @ +0x60
            S = (0, hash, nseg, off segtable, off skeleton, off invbind, off seg->material); offsets from S
  segtable + Edge segment records + payloads + fixups are position independent (record-relative) and copied as is.
  skeleton: Edge ES02 -> ES01 header rewrite (data identical in format, see skins-formats memory).
  invbind : one 3x4 matrix (0x30) per joint, same in both.
"""
import struct

U32 = lambda b, o: struct.unpack('>I', b[o:o + 4])[0]
U16 = lambda b, o: struct.unpack('>H', b[o:o + 2])[0]
F32 = lambda b, o: struct.unpack('>f', b[o:o + 4])[0]


def put32(buf, o, v):
    buf[o:o + 4] = struct.pack('>I', v)


def es02_to_es01(es):
    """Edge Animation skeleton ES02 -> ES01. Returns bytes of the same length (padded)."""
    assert es[:4] == b'ES02', es[:4]
    total, custom, names_size = U32(es, 4), U32(es, 8), U32(es, 12)
    assert custom == 0, 'custom data not supported'
    assert es[0x30:0x40].strip(b'\0') == b'', 'unexpected ES02 header bytes'
    out = bytearray(b'ES01')
    out += struct.pack('>II', total - 0x10 - names_size, total - 0x10)
    out += es[0x10:0x18]                                  # numJoints, numUserChannels, two u16 fields
    for f in range(0x18, 0x30, 4):                        # six self-relative offsets
        out += struct.pack('>I', U32(es, f) - 0xC)
    out += b'\0' * 4                                      # 0x2c
    out += es[0x40:total]
    assert len(out) == total - 0x10
    # sanity: the joint name table starts where the size field says
    nj = U16(es, 0x10)
    names_at = 0x1C + U32(out, 0x1C)
    assert names_at == U32(out, 4), (hex(names_at), hex(U32(out, 4)))
    assert names_at + 4 * nj <= len(out)
    return bytes(out) + b'\0' * 0x10


def umq_layout(d):
    mesh = U32(d, U32(d, 0x10))
    S = mesh + 0x60
    nseg = U32(d, S + 8)
    seg = S + U32(d, S + 0xC)
    es = S + U32(d, S + 0x10)
    inv = S + U32(d, S + 0x14)
    segmat = S + U32(d, S + 0x18)
    nj = U16(d, es + 0x10)
    end = inv + 0x30 * nj
    return dict(mesh=mesh, S=S, nseg=nseg, seg=seg, es=es, inv=inv, segmat=segmat, nj=nj, end=end,
                mats=mesh + U32(d, mesh + 0x40), matrix=mesh + U32(d, mesh + 0x44),
                nmat=U32(d, mesh + 8) & 0xFFFFFF)


def qw_layout(d):
    mesh = U32(d, 0x30)
    S = mesh + 0x58
    es = S + U32(d, S + 0x10)
    inv = S + U32(d, S + 0x14)
    nj = U16(d, es + 0xC)
    return dict(mesh=mesh, S=S, nseg=U32(d, S + 8), seg=S + U32(d, S + 0xC), es=es, inv=inv,
                segmat=S + U32(d, S + 0x18), nj=nj, end=inv + 0x30 * nj,
                mats=mesh + U32(d, mesh + 0x40), matrix=mesh + U32(d, mesh + 0x44),
                nmat=U32(d, mesh + 8) & 0xFFFFFF, node=U32(d, 0x34))


def camera_records(d, start):
    """UMQ camera records after the mesh: (offset, id, 4x4 matrix bytes)."""
    recs = []
    at = d.find(b'\x45\xfa\x00\x00\x41\x20\x00\x00', start)
    while at > 0:
        recs.append((at - 8, d[at - 4:at], d[at + 8:at + 0x48]))
        at = d.find(b'\x45\xfa\x00\x00\x41\x20\x00\x00', at + 1)
    return recs


def umq_camera_nodes(d):
    """The 4 UMQ camera nodes: list of (names[4], parents)."""
    n = U32(d, 8)
    out = []
    for i in range(n):
        o = U32(d, U32(d, 0x14) + 4 * i)
        # node = 0x200 bytes; parents (u16 x4) at +0x1f0, names (u32 x4) at +0x200
        names = [d[o + 0x200 + 4 * k:o + 0x204 + 4 * k] for k in range(4)]
        out.append((o, names))
    return out


def node_block(d, L, template):
    """Build the QW camera node block from a QW template, with the UMQ model's PIP camera."""
    cams = camera_records(d, L['end'])
    nodes = umq_camera_nodes(d)
    for o, names in nodes:
        hit = [c for c in cams if c[1] == names[3]]
        if hit:
            break
    else:
        raise ValueError('no camera node matches a camera record')
    rec_at, cam_id, mat = hit[0]
    blk = bytearray(template)
    blk[0x4:0x8] = names[1]            # the block's own name = CA.PIP<CHAR>PARENT (CAMERA_<CHAR>_PIP maps to it)
    blk[0x3C:0x40] = names[0]
    for k in range(3):
        blk[0x44 + 8 * k:0x48 + 8 * k] = names[k + 1]
    blk[0x200:0x240] = mat
    return bytes(blk), cam_id


def convert(umq, template_qw):
    """umq: UMQ .emo bytes; template_qw: any QW character .emo (for the node block). Returns QW .emo bytes."""
    assert umq[:4] == b'\x00\x01\x06\x02', umq[:4]
    L = umq_layout(umq)
    T = qw_layout(template_qw)
    # 1) the position-independent chunk: seg->material table .. end of inverse bind matrices
    chunk_start = L['segmat']
    assert chunk_start < L['seg'] < L['es'] < L['inv'], L
    chunk = bytearray(umq[chunk_start:L['end']])
    es_rel = L['es'] - chunk_start
    es_len = U32(umq, L['es'] + 4)
    chunk[es_rel:es_rel + es_len] = es02_to_es01(umq[L['es']:L['es'] + es_len])
    # 2) mesh header, QW style; keep chunk at the same address mod 0x800 as in UMQ
    mesh = 0x40
    mats_off = 0x90
    matrix_rel = max(0x140, (mats_off + 8 * L['nmat'] + 0xF) & ~0xF)
    segmat_rel = matrix_rel + 0x30
    while (mesh + segmat_rel) % 0x800 != chunk_start % 0x800:
        segmat_rel += 0x10
    hdr = bytearray(segmat_rel)
    src = umq[L['mesh']:L['mesh'] + 0x40]
    hdr[0:0x40] = src
    put32(hdr, 0x40, mats_off)
    put32(hdr, 0x44, matrix_rel)
    top = F32(umq, L['mesh'] + 0x28) + F32(umq, L['mesh'] + 0x38)   # centre z + half extent z
    hdr[0x54:0x58] = struct.pack('>f', top)
    S = 0x58
    hdr[S:S + 0xC] = umq[L['S']:L['S'] + 0xC]
    seg_abs = segmat_rel + (L['seg'] - chunk_start)
    es_abs = segmat_rel + es_rel
    inv_abs = segmat_rel + (L['inv'] - chunk_start)
    for f, v in ((0xC, seg_abs), (0x10, es_abs), (0x14, inv_abs), (0x18, segmat_rel)):
        put32(hdr, S + f, v - S)
    hdr[mats_off:mats_off + 8 * L['nmat']] = umq[L['mats']:L['mats'] + 8 * L['nmat']]
    hdr[matrix_rel:matrix_rel + 0x30] = umq[L['matrix']:L['matrix'] + 0x30]
    mesh_blk = bytes(hdr) + bytes(chunk)
    # 3) file: header + tables + mesh + node block (aligned 0x80)
    node_at = (mesh + len(mesh_blk) + 0x7F) & ~0x7F
    out = bytearray(node_at)
    out[0:0x30] = template_qw[0:0x30]
    put32(out, 0x30, mesh)
    put32(out, 0x34, node_at)
    out[mesh:mesh + len(mesh_blk)] = mesh_blk
    nb, cam_id = node_block(umq, L, template_qw[T['node']:])
    out += nb
    return bytes(out), cam_id


def check_qw(d):
    """Structural check of a QW-format model; returns a short report dict."""
    L = qw_layout(d)
    es = d[L['es']:L['es'] + U32(d, L['es'] + 8)]
    assert es[:4] == b'ES01'
    for i in range(L['nseg']):
        r = L['seg'] + 0x10 + 0x80 * i
        assert d[r] & 0xF0 == 0x80 and d[r + 4:r + 6] == b'\xff\xff' and d[r + 6] in (0x30, 0x31), \
            (i, hex(r), d[r:r + 8].hex())
    assert L['end'] <= L['node'], (hex(L['end']), hex(L['node']))
    return dict(segments=L['nseg'], joints=L['nj'], materials=L['nmat'], size=len(d),
                align={k: hex(L[k] % 0x80) for k in ('seg', 'es', 'inv')})
