"""Quiz TV clips -> Quiz World clips (EA01 -> EA03, rotated 180 deg about z like the models)."""
import struct
import zlib

import edgeclip as EC
import fk
import tvclip as T
from tvcommon import U32, U16

ROT = (0.0, 0.0, 1.0, 0.0)


def h(s):
    return (~zlib.crc32(s.upper().encode())) & 0xFFFFFFFF


def rotate_roots(d, roots):
    """Pre-multiply the given joints' rotation/translation channels (const and animated) by ROT."""
    roots = set(roots)

    def rq(raw):
        return EC.enc48(fk.qnorm(fk.qmul(ROT, EC.quat48(raw))))

    def rt(raw):
        x, y, z = struct.unpack('>3f', raw)
        return struct.pack('>3f', -x, -y, z)

    for kind, f in (('cR', rq), ('cT', rt)):
        d['const'][kind] = [f(raw) if j in roots else raw for j, raw in zip(d['lists'][kind], d['const'][kind])]
    for kind, f in (('aR', rq), ('aT', rt)):
        for j, ks in zip(d['lists'][kind], d['anim'][kind]):
            if j in roots:
                for k in ks:
                    k.raw = f(k.raw)
    return d


def convert_clip(c, roots=(0,)):
    """TV EA01 clip bytes -> QW EA03 clip bytes (rotated, frame sets re-cut to QW's limits)."""
    d = T.decode_ea01(c)
    rotate_roots(d, roots)
    d = EC.resplit(d)
    return EC.write(d)


def tv_clips(b):
    """TV .ean bytes -> {hash: (clip bytes, second block or None)}."""
    out = {}
    for r in T.ean_rows(b):
        c = b[r['clip']:r['clip'] + T.clip_size(b, r['clip'])]
        sec = None
        if r['second']:
            sz = U32(b, r['second'] + 8) if b[r['second']:r['second'] + 3] == b'ES0' else 0
            sec = b[r['second']:r['second'] + sz]
        out[r['hash']] = (c, sec, r['hash2'])
    return out


def prop_sec(tv_sec, template_sec):
    """1-joint prop skeleton ES00 -> ES01 (QW template layout); bind pose rotated."""
    out = bytearray(template_sec)
    q = struct.unpack('>4f', tv_sec[0x40:0x50])
    t = struct.unpack('>3f', tv_sec[0x50:0x5C])
    X = fk.X(ROT) * fk.X(q, t)
    out[0x40:0x50] = struct.pack('>4f', *X.q)
    out[0x50:0x5C] = struct.pack('>3f', *X.t)
    return bytes(out)


def user_list(qw_clip):
    d = EC.decode(qw_clip)
    return set(d['lists']['cU']) | set(d['lists']['aU'])


def user_values(qw_clip, nu):
    """QW clip's user-channel values at frame 0 (raw f32 each); zeros where absent."""
    d = EC.decode(qw_clip)
    vals = [struct.pack('>f', 0.0)] * nu
    for j, raw in zip(d['lists']['cU'], d['const']['cU']):
        if j < nu:
            vals[j] = raw
    for j, ks in zip(d['lists']['aU'], d['anim']['aU']):
        if j < nu and ks:
            vals[j] = ks[0].raw
    return vals


def convert_clip_user(c, roots, uvals, new=None, poses=None, ulist=None):
    """TV clip -> QW clip for a converted skeleton: rotated, reduced to the kept joints (new = {old: new}),
    bind-pose constants pruned (poses), constant user channels added (uvals; only ulist's channels if given),
    header kept inside QW's size range."""
    d = T.decode_ea01(c)
    rotate_roots(d, roots)
    if new is not None:
        import tvreduce
        tvreduce.reduce_clip(d, new)
    if poses is not None:
        prune_const(d, poses)
    nu = len(uvals)
    chans = list(range(nu)) if ulist is None else sorted(ulist)
    d['lists']['cU'] = chans
    d['const']['cU'] = [uvals[j] for j in chans]
    d['upad'] = nu if nu else d['nj']
    return fit_header(d)


def prune_const(d, poses, rtol=2e-3, ttol=2e-3):
    """Drop constant rotation/translation channels equal to the skeleton's bind pose (QW does this: a joint
    missing from the lists uses its bind pose). poses: per joint 12 floats (q 0:4, t 4:7). Keeps the clip
    header inside QW's size range."""
    keep = []
    for j, raw in zip(d['lists']['cR'], d['const']['cR']):
        q = EC.quat48(raw)
        b = poses[j][0:4]
        dot = abs(sum(x * y for x, y in zip(q, b)))
        keep.append(dot < 1 - rtol * rtol)
    d['lists']['cR'] = [j for j, k in zip(d['lists']['cR'], keep) if k]
    d['const']['cR'] = [r for r, k in zip(d['const']['cR'], keep) if k]
    keep = []
    for j, raw in zip(d['lists']['cT'], d['const']['cT']):
        t = struct.unpack('>3f', raw)
        b = poses[j][4:7]
        keep.append(max(abs(x - y) for x, y in zip(t, b)) > ttol * max(1.0, max(abs(x) for x in b)))
    d['lists']['cT'] = [j for j, k in zip(d['lists']['cT'], keep) if k]
    d['const']['cT'] = [r for r, k in zip(d['const']['cT'], keep) if k]
    return d


HEADER_LIMIT = 0x3C0        # QW's largest vanilla clip header is 0x3d0 (2265 clips)


def fit_header(d, limit=HEADER_LIMIT):
    """Resplit + write; while the header is over QW's range, turn constant rotations into (constant) animated
    channels: same pose, the bytes move from the header into the frame sets. Returns clip bytes."""
    while True:
        c = EC.write(EC.resplit(d))
        if U16(c, 0xC) <= limit or not d['lists']['cR']:
            return c
        for _ in range(min(4, len(d['lists']['cR']))):
            j = d['lists']['cR'].pop()
            raw = d['const']['cR'].pop()
            k = sum(1 for x in d['lists']['aR'] if x < j)
            d['lists']['aR'].insert(k, j)
            d['anim']['aR'].insert(k, [EC.Key(0, raw)])
