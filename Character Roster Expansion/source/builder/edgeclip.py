"""Edge Animation clips (EA03) as used by Buzz! Quiz World: decode, write, sample.

Clip header: 0 tag, 4 f32 duration, 8 f32 sample rate, 0xC u16 header size, 0xE joints, 0x10 frames,
0x12 frame sets, 0x14 eval buffer size, 0x16 counts (const R,T,S,U, anim R,T,S,U), 0x28 weight-table size,
0x30 weight-table offset, 0x34.. six self-relative ptrs (DMA list, set info, const R, T, S, U data),
0x60 channel lists (const R padded to 8 entries, others to 4; pad value = joint count).
Frame set k: base frame at frame start_k, intra frames start_k+1 .. start_k+n_k; DMA size also covers
the next set's base block. Block: u16 x8 sizes (baseR, baseT, baseS+pad4, baseU, intraR, intraT,
intraS+pad4, intraU+pad16), base keys, key bitmask (channel-major, bit per intra frame, MSB first),
intra keys channel by channel. R = 48-bit smallest-three quats (x,y,z,w); T/S = 3 floats; U = float.
"""
import math
import struct

U16 = lambda d, o: struct.unpack_from('>H', d, o)[0]
U32 = lambda d, o: struct.unpack_from('>I', d, o)[0]
S2 = 1 / math.sqrt(2)
KINDS = ('cR', 'cT', 'cS', 'cU', 'aR', 'aT', 'aS', 'aU')
SIZE = {'R': 6, 'T': 12, 'S': 12, 'U': 4}


def quat48(b):
    v = int.from_bytes(b, 'big')
    idx = v & 3
    comps = [(((v >> s) & 0x7FFF) / 32767 * 2 - 1) * S2 for s in (32, 17, 2)]
    w = math.sqrt(max(0.0, 1 - sum(x * x for x in comps)))
    comps.insert(idx, w)
    return tuple(comps)


def enc48(q):
    n = math.sqrt(sum(x * x for x in q)) or 1
    q = [x / n for x in q]
    idx = max(range(4), key=lambda i: abs(q[i]))
    if q[idx] < 0:
        q = [-x for x in q]
    v = idx
    for x, s in zip([q[i] for i in range(4) if i != idx], (32, 17, 2)):
        v |= max(0, min(32767, int(round((x / S2 + 1) / 2 * 32767)))) << s
    return v.to_bytes(6, 'big')


def val(kind, raw):
    if kind == 'R':
        return quat48(raw)
    if kind == 'U':
        return struct.unpack('>f', raw)[0]
    return struct.unpack('>3f', raw)


def raw_of(kind, v):
    if kind == 'R':
        return enc48(v)
    if kind == 'U':
        return struct.pack('>f', v)
    return struct.pack('>3f', *v)


class Key:
    __slots__ = ('frame', 'raw')

    def __init__(self, frame, raw):
        self.frame, self.raw = frame, raw


def decode(c):
    """-> dict: hdr (raw 0x60 bytes), nj, frames, rate, lists{kind: joints}, const{kind: [raw]},
    weights (bytes or None), sets [(start, n)], anim{kind: [[Key...] per channel]} (absolute frames,
    one base key per set plus intra keys), tail_pads (to check layout)."""
    cnt = [U16(c, 0x16 + 2 * i) for i in range(8)]
    ptr = [0x34 + 4 * i + U32(c, 0x34 + 4 * i) for i in range(6)]
    lists, at, upad = {}, 0, None
    for kind, n in zip(KINDS, cnt):
        m = 8 if kind == 'cR' else 4
        lists[kind] = [U16(c, 0x60 + 2 * (at + i)) for i in range(n)]
        if kind[1] == 'U' and n % m:
            upad = U16(c, 0x60 + 2 * (at + n))
        at += (n + m - 1) // m * m
    const = {}
    for kind, p in (('cR', ptr[2]), ('cT', ptr[3]), ('cS', ptr[4]), ('cU', ptr[5])):
        sz = SIZE[kind[1]]
        const[kind] = [c[p + sz * i:p + sz * i + sz] for i in range(len(lists[kind]))]
    nsets = U16(c, 0x12)
    sets = [(U16(c, ptr[1] + 4 * i), U16(c, ptr[1] + 4 * i + 2)) for i in range(nsets)]
    offs = [U32(c, ptr[0] + 8 * i + 4) for i in range(nsets)]
    ms, mo = U32(c, 0x28), U32(c, 0x30)
    chans = [(k[1], j) for k in ('aR', 'aT', 'aS', 'aU') for j in range(len(lists[k]))]
    anim = {k: [[] for _ in lists[k]] for k in ('aR', 'aT', 'aS', 'aU')}
    flat = [anim[k][j] for k in ('aR', 'aT', 'aS', 'aU') for j in range(len(lists[k]))]
    for (start, n), o in zip(sets, offs):
        h = [U16(c, o + 2 * k) for k in range(8)]
        p = o + 16
        sec = {'R': p, 'T': p + h[0], 'S': p + h[0] + h[1], 'U': p + h[0] + h[1] + h[2]}
        for (kind, j), ks in zip(chans, flat):
            sz = SIZE[kind]
            ks.append(Key(start, c[sec[kind]:sec[kind] + sz]))
            sec[kind] += sz
        p += h[0] + h[1] + h[2] + h[3]
        mbytes = (len(chans) * n + 7) // 8
        bits = int.from_bytes(c[p:p + mbytes], 'big')
        tot = mbytes * 8
        p += mbytes
        sec = {'R': p, 'T': p + h[4], 'S': p + h[4] + h[5], 'U': p + h[4] + h[5] + h[6]}
        for ch, ((kind, j), ks) in enumerate(zip(chans, flat)):
            sz = SIZE[kind]
            for f in range(n):
                if (bits >> (tot - 1 - (ch * n + f))) & 1:
                    ks.append(Key(start + 1 + f, c[sec[kind]:sec[kind] + sz]))
                    sec[kind] += sz
    return dict(hdr=c[:0x60], upad=upad, nj=U16(c, 0xE), frames=U16(c, 0x10), lists=lists, const=const,
                weights=c[mo:mo + ms] if ms else None, sets=sets, anim=anim)


def _pad(n, m):
    return (-n) % m


def write(d):
    """Inverse of decode (reproduces QW's layout)."""
    lists, const, anim, sets = d['lists'], d['const'], d['anim'], d['sets']
    nj = d['nj']
    out = bytearray(d['hdr'])
    struct.pack_into('>H', out, 0xE, nj)
    struct.pack_into('>H', out, 0x10, d['frames'])
    struct.pack_into('>H', out, 0x12, len(sets))
    for i, k in enumerate(KINDS):
        struct.pack_into('>H', out, 0x16 + 2 * i, len(lists[k]))
    for k in KINDS:
        m = 8 if k == 'cR' else 4
        L = list(lists[k]) + [d['upad'] if k[1] == 'U' else nj] * _pad(len(lists[k]), m)
        out += struct.pack('>%dH' % len(L), *L)
    ptrs = {}
    for k, sz, al in (('cR', 6, 16), ('cT', 12, 16), ('cS', 12, 16), ('cU', 4, 4)):
        out += b'\0' * _pad(len(out), al)
        ptrs[k] = len(out)
        out += b''.join(const[k])
    out += b'\0' * _pad(len(out), 16)
    p_dma = len(out)
    out += b'\0' * (8 * len(sets))
    p_info = len(out)
    for s, n in sets:
        out += struct.pack('>HH', s, n)
    out += b'\0' * _pad(len(out), 16)
    hdr_size = len(out)
    struct.pack_into('>H', out, 0xC, hdr_size)
    if d['weights']:
        struct.pack_into('>I', out, 0x28, len(d['weights']))
        struct.pack_into('>I', out, 0x30, len(out))
        out += d['weights']
    else:
        struct.pack_into('>I', out, 0x28, 0)
        struct.pack_into('>I', out, 0x30, 0)
    for i, (k, p) in enumerate((('dma', p_dma), ('info', p_info), ('cR', ptrs['cR']), ('cT', ptrs['cT']),
                                ('cS', ptrs['cS']), ('cU', ptrs['cU']))):
        struct.pack_into('>I', out, 0x34 + 4 * i, p - (0x34 + 4 * i))
    chans = [(k[1], ks) for k in ('aR', 'aT', 'aS', 'aU') for ks in anim[k]]
    blocks, bases = [], []
    for start, n in sets:
        sel = [(kind, [x for x in ks if start <= x.frame <= start + n]) for kind, ks in chans]
        base = {t: b'' for t in 'RTSU'}
        intra = {t: b'' for t in 'RTSU'}
        bits = 0
        nb = len(chans) * n
        for ch, (kind, ks) in enumerate(sel):
            assert ks and ks[0].frame == start, ('no base key', kind, ch, start)
            base[kind] += ks[0].raw
            for x in ks[1:]:
                bits |= 1 << (nb - 1 - (ch * n + x.frame - start - 1))
                intra[kind] += x.raw
        mb = (nb + 7) // 8
        bits <<= mb * 8 - nb
        b0 = len(base['R']) + len(base['T'])
        padA = _pad(b0 + len(base['S']), 4)
        h = [len(base['R']), len(base['T']), len(base['S']) + padA, len(base['U'])]
        body = base['R'] + base['T'] + base['S'] + b'\0' * padA + base['U']
        body += bits.to_bytes(mb, 'big') if mb else b''
        pos = 16 + len(body) + len(intra['R']) + len(intra['T']) + len(intra['S'])
        padB = _pad(pos, 4)
        pos += padB + len(intra['U'])
        padC = _pad(pos, 16)
        h += [len(intra['R']), len(intra['T']), len(intra['S']) + padB, len(intra['U']) + padC]
        blk = struct.pack('>8H', *h) + body + intra['R'] + intra['T'] + intra['S'] + b'\0' * padB + \
            intra['U'] + b'\0' * padC
        blocks.append(blk)
        bases.append(16 + sum(h[:4]) + _pad(16 + sum(h[:4]), 16))
    out += b'\0' * _pad(len(out), 16)
    for i, blk in enumerate(blocks):
        off = len(out)
        size = 0 if i == len(blocks) - 1 else len(blk) + bases[i + 1]
        struct.pack_into('>II', out, p_dma + 8 * i, size, off)
        out += blk
    return bytes(out)


# ---------------------------------------------------------------- sampling
def _lerp(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def _nlerp(a, b, t):
    if sum(x * y for x, y in zip(a, b)) < 0:
        b = tuple(-x for x in b)
    q = _lerp(a, b, t)
    n = math.sqrt(sum(x * x for x in q)) or 1
    return tuple(x / n for x in q)


def sample_channel(kind, keys, f):
    """keys sorted by frame (all sets concatenated). Linear (R: normalized lerp) between keys."""
    lo = hi = None
    for x in keys:
        if x.frame <= f:
            lo = x
        if x.frame >= f:
            hi = x
            break
    lo = lo or hi
    hi = hi or lo
    a, b = val(kind, lo.raw), val(kind, hi.raw)
    if hi.frame == lo.frame:
        return a
    t = (f - lo.frame) / (hi.frame - lo.frame)
    if kind == 'R':
        return _nlerp(a, b, t)
    if kind == 'U':
        return a + (b - a) * t
    return _lerp(a, b, t)


def pose(d, f, bind):
    """Local pose per joint at frame f: dict j -> (q, t, s); joints not in the clip use bind[j]."""
    P = {j: [bind[j][0], bind[j][1], bind[j][2]] for j in range(len(bind))}
    for kind, slot in (('cR', 0), ('cT', 1), ('cS', 2)):
        for j, raw in zip(d['lists'][kind], d['const'][kind]):
            if j < len(bind):
                P[j][slot] = val(kind[1], raw)
    for kind, slot in (('aR', 0), ('aT', 1), ('aS', 2)):
        for j, ks in zip(d['lists'][kind], d['anim'][kind]):
            if j < len(bind):
                P[j][slot] = sample_channel(kind[1], ks, f)
    return P


# ---------------------------------------------------------------- frame-set layout
LIMIT = 7680          # QW's own clips never exceed 7776 of the 8192-byte evaluation buffer


def _chans(d):
    return [(k[1], ks) for k in ('aR', 'aT', 'aS', 'aU') for ks in d['anim'][k]]


def _base_bytes(ch):
    b = sum(SIZE[k] for k, _ in ch)
    return 16 + b + _pad(b, 4)


def _set_bytes(ch, start, n):
    keys = sum(SIZE[k] * sum(1 for x in ks if start < x.frame <= start + n) for k, ks in ch)
    return _base_bytes(ch) + (len(ch) * n + 7) // 8 + keys + 3 + 15


MAX_INTRA = 128   # no vanilla clip has more intra frames in one set (2813 checked)


def resplit(d, limit=LIMIT):
    """Re-cut frame sets so each set's DMA (set + next base) stays under `limit`.
    Inserts interpolated keys at new set starts (no visible change)."""
    F = d['frames']
    ch = _chans(d)
    nb = _base_bytes(ch) + 16
    bounds, s = [0], 0
    while s < F - 1:
        e = s + 1
        while e < F - 1 and e - s < MAX_INTRA + 1 and _set_bytes(ch, s, e + 1 - s - 1) + nb <= limit:
            e += 1
        assert _set_bytes(ch, s, e - s - 1) + nb <= limit or e == s + 1, 'frame set too large'
        bounds.append(e)
        s = e
    sets = [(bounds[i], bounds[i + 1] - bounds[i] - 1) for i in range(len(bounds) - 1)] + [(F - 1, 0)]
    if F == 1:
        sets = [(0, 0)]
    anim = {}
    for k in ('aR', 'aT', 'aS', 'aU'):
        anim[k] = []
        for ks in d['anim'][k]:
            have = {x.frame for x in ks}
            add = [Key(b, raw_of(k[1], sample_channel(k[1], ks, b))) for b, _ in sets if b not in have]
            anim[k].append(sorted(ks + add, key=lambda x: x.frame))
    out = dict(d)
    out.update(sets=sets, anim=anim)
    return out
