"""Quiz TV (BZ3) animation files -> QW. EA01 clip = EA03 with the channel lists at +0x50 instead of +0x60."""
import struct
from tvcommon import U32, U16


def ean_rows(b):
    """TV .ean: u32 version 6, u16 count, u16 header size; rows of 0x20 from 8:
    +4 clip hash, +0xC 2nd hash, +0x14 clip offset, +0x18 2nd-block offset (row relative, 0 = none)."""
    n = U16(b, 4)
    out = []
    for i in range(n):
        r = 8 + 0x20 * i
        c, s = U32(b, r + 0x14), U32(b, r + 0x18)
        out.append(dict(hash=U32(b, r + 4), hash2=U32(b, r + 0xC), clip=r + c, second=(r + s) if s else None))
    return out


def clip_size(b, at):
    """Bytes spanned by the clip at `at` (to the end of its last referenced data)."""
    end = U16(b, at + 0xC)
    for i in range(6):
        p = at + 0x34 + 4 * i + U32(b, at + 0x34 + 4 * i)
        end = max(end, p - at)
    nsets = U16(b, at + 0x12)
    dma = at + 0x34 + U32(b, at + 0x34)
    for k in range(nsets):
        sz, off = U32(b, dma + 8 * k), U32(b, dma + 8 * k + 4)
        end = max(end, off + sz)
    return end


def ea01_to_ea03(c):
    assert c[:4] == b'EA01', c[:4]
    out = bytearray(c[:0x50]) + bytearray(16) + bytearray(c[0x50:])
    out[:4] = b'EA03'
    struct.pack_into('>H', out, 0xC, U16(c, 0xC) + 16)
    for i in range(6):
        v = U32(c, 0x34 + 4 * i)
        if v:
            struct.pack_into('>I', out, 0x34 + 4 * i, v + 16)
    # DMA list: (size, offset from clip start)
    dma = 0x34 + U32(out, 0x34)
    for k in range(U16(out, 0x12)):
        o = dma + 8 * k + 4
        struct.pack_into('>I', out, o, U32(out, o) + 16)
    if U32(c, 0x30):
        struct.pack_into('>I', out, 0x30, U32(c, 0x30) + 16)
    return bytes(out)


import edgeclip as EC


def _a4(x):
    return (x + 3) & ~3


def decode_ea01(c):
    """EA01 clip -> the dict edgeclip.write() takes (an EA03 clip).
    EA01 = EA03 header with 4 (not 20) reserved bytes after the pointers, so lists start at 0x50.
    Frame set block (no size header): base R (6 each), base T/S (12), U (4) (no padding), pad4,
    u16 key counts R,T,S,U, key bitmask (channel-major, MSB first), intra keys R,T,S,U (unpadded).
    The last set holds base keys only."""
    assert c[:4] == b'EA01', c[:4]
    cnt = [U16(c, 0x16 + 2 * i) for i in range(8)]
    ptr = [0x34 + 4 * i + U32(c, 0x34 + 4 * i) for i in range(6)]
    lists, at, upad = {}, 0, None
    for kind, n in zip(EC.KINDS, cnt):
        m = 8 if kind == 'cR' else 4
        lists[kind] = [U16(c, 0x50 + 2 * (at + i)) for i in range(n)]
        if kind[1] == 'U' and n % m:
            upad = U16(c, 0x50 + 2 * (at + n))
        at += (n + m - 1) // m * m
    if upad is None:
        upad = U16(c, 0xE)
    const = {}
    for kind, p in (('cR', ptr[2]), ('cT', ptr[3]), ('cS', ptr[4]), ('cU', ptr[5])):
        sz = EC.SIZE[kind[1]]
        const[kind] = [c[p + sz * i:p + sz * i + sz] for i in range(len(lists[kind]))]
    nsets = U16(c, 0x12)
    sets = [(U16(c, ptr[1] + 4 * i), U16(c, ptr[1] + 4 * i + 2)) for i in range(nsets)]
    offs = [U32(c, ptr[0] + 8 * i + 4) for i in range(nsets)]
    na = [len(lists[k]) for k in ('aR', 'aT', 'aS', 'aU')]
    nch = sum(na)
    anim = {k: [[] for _ in lists[k]] for k in ('aR', 'aT', 'aS', 'aU')}
    flat = [(k[1], anim[k][j]) for k in ('aR', 'aT', 'aS', 'aU') for j in range(len(lists[k]))]
    for (start, n), o in zip(sets, offs):
        p = o
        seq = []
        for kind, ks in flat:
            sz = EC.SIZE[kind]
            ks.append(EC.Key(start, c[p:p + sz]))
            p += sz
            seq.append(kind)
        if n == 0:
            continue
        p = _a4(p)
        kc = [U16(c, p + 2 * i) for i in range(4)]
        p += 8
        mb = (nch * n + 7) // 8
        bits = int.from_bytes(c[p:p + mb], 'big')
        tot = mb * 8
        p += mb
        for ch, (kind, ks) in enumerate(flat):
            sz = EC.SIZE[kind]
            for f in range(n):
                if (bits >> (tot - 1 - (ch * n + f))) & 1:
                    ks.append(EC.Key(start + 1 + f, c[p:p + sz]))
                    p += sz
    ms, mo = U32(c, 0x28), U32(c, 0x30)
    hdr = bytearray(c[:0x4c]) + bytearray(20)
    hdr[:4] = b'EA03'
    return dict(hdr=bytes(hdr), upad=upad, nj=U16(c, 0xE), frames=U16(c, 0x10), lists=lists, const=const,
                weights=c[mo:mo + ms] if ms else None, sets=sets, anim=anim)
