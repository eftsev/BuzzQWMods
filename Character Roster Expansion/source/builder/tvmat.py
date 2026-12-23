import struct, zipfile
from tvcommon import *
import skins_build as SB

def tv_ete_rows(raw):
    d = SB.unsegs(raw)[0]; n = U16(d, 4); out = []
    for i in range(n):
        r = 8 + 16 * i; g = d[r + U32(d, r + 8):]
        out.append((U32(d, r + 4), g[:0x80 + U32(g, 4)]))
    return out

def tex_info(g):
    w, h = struct.unpack('>HH', g[32:36]); return (w, h, hex(g[24]))

def esh_names(d, table):
    n = U16(d, 4); return [U32(d, U32(d, table + 4 * i) + 4) for i in range(n)]

def tv_mats(d):
    n = U16(d, 4); offs = [U32(d, 0x8 + 4 * i) for i in range(n)]
    ends = offs[1:] + [len(d)]
    return [(o, d[o:e]) for o, e in zip(offs, ends)]

def qw_mats(d):
    n = U16(d, 4); offs = [U32(d, 0x18 + 4 * i) for i in range(n)]
    ends = offs[1:] + [len(d)]
    return [(o, d[o:e]) for o, e in zip(offs, ends)]

def refs(blk, hashes):
    out = []
    for k in range(0, len(blk) - 3, 4):
        v = U32(blk, k)
        if v in hashes: out.append((k, hashes[v]))
    return out
