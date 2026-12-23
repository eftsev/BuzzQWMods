"""Cut a Quiz TV skeleton down to QW's joint budget: remove leaf joints (unskinned first, then lightest),
hand their skin weights to the nearest kept ancestor, drop their clip channels, rebuild ES01 + palettes."""
import struct

import numpy as np

from tvcommon import U16, U32

MAX_JOINTS = 88                     # QW's largest vanilla skeleton (Knight)
A16 = lambda x: (x + 15) & ~15


# ------------------------------------------------------------------ skin
def palette(mat_offs, mat_sizes):
    """Segment matrix palette -> list of global joint indices (local index order)."""
    js = []
    for k in range(2):
        o, s = U16(mat_offs, 2 * k), U16(mat_sizes, 2 * k)
        js += list(range(o // 0x30, o // 0x30 + s // 0x30))
    return js


def skin_global(seg):
    """-> (weights (nv,4) u8, global joint (nv,4))."""
    nv = seg['nv']
    a = np.frombuffer(seg['skin'][:8 * nv], np.uint8).reshape(nv, 4, 2)
    pal = np.array(palette(seg['mat_offs'], seg['mat_sizes']))
    w, li = a[:, :, 0].astype(int), a[:, :, 1].astype(int)
    li = np.where(w > 0, li, 0)
    return w, pal[li]


def usage(segs, nj):
    tot = np.zeros(nj)
    for s in segs:
        w, g = skin_global(s)
        np.add.at(tot, g.ravel(), w.ravel())
    return tot


def choose_removals(parents, weight, keep_names, names, limit=MAX_JOINTS):
    """Remove leaves (never the root or joints whose name is in keep_names): unskinned first, then lightest."""
    nj = len(parents)
    alive = set(range(nj))
    removed = []
    eff = weight.astype(float).copy()
    while len(alive) > limit:
        kids = {j: 0 for j in alive}
        for j in alive:
            if parents[j] is not None:
                kids[parents[j]] += 1
        leaves = [j for j in alive if kids[j] == 0 and parents[j] is not None and names[j] not in keep_names]
        if not leaves:
            raise ValueError('cannot reduce further')
        j = min(leaves, key=lambda x: (eff[x] > 0, eff[x], -x))
        eff[parents[j]] += eff[j]
        alive.discard(j)
        removed.append(j)
    return sorted(removed)


def target_map(parents, removed):
    """old joint -> old joint it maps to (itself, or nearest kept ancestor); old -> new index for kept."""
    rem = set(removed)
    to = []
    for j in range(len(parents)):
        k = j
        while k in rem:
            k = parents[k]
        to.append(k)
    kept = [j for j in range(len(parents)) if j not in rem]
    new = {j: i for i, j in enumerate(kept)}
    return to, new, kept


def remap_skin(seg, to, new):
    """New skin blob + palette (two contiguous ranges) for the reduced skeleton."""
    w, g = skin_global(seg)
    nv = seg['nv']
    g2 = np.vectorize(lambda j: new[to[j]])(g)
    used = sorted({int(x) for x, ww in zip(g2.ravel(), w.ravel()) if ww > 0} or {0})
    # two ranges: split at the largest gap
    if len(used) > 1:
        gaps = [(used[i + 1] - used[i], i) for i in range(len(used) - 1)]
        gap, i = max(gaps)
        ranges = [(used[0], used[i]), (used[i + 1], used[-1])] if gap > 1 else [(used[0], used[-1])]
    else:
        ranges = [(used[0], used[0])]
    pal = []
    for a, b in ranges:
        pal += list(range(a, b + 1))
    assert len(pal) <= 255
    loc = {j: i for i, j in enumerate(pal)}
    out = np.zeros((nv, 4, 2), np.uint8)
    for v in range(nv):
        acc = {}
        for k in range(4):
            if w[v, k]:
                acc[int(g2[v, k])] = acc.get(int(g2[v, k]), 0) + int(w[v, k])
        items = sorted(acc.items(), key=lambda x: -x[1])
        for k, (j, ww) in enumerate(items):
            out[v, k] = (ww, loc[j])
    blob = out.tobytes() + b'\0' * (A16(nv * 8) - nv * 8)
    offs, sizes = [], []
    for a, b in ranges + [(None, None)] * (2 - len(ranges)):
        if a is None:
            offs.append(0)
            sizes.append(0)
        else:
            offs.append(a * 0x30)
            sizes.append((b - a + 1) * 0x30)
    s = dict(seg)
    s['skin'] = blob
    s['mat_offs'] = struct.pack('>HH', *offs)
    s['mat_sizes'] = struct.pack('>HH', *sizes)
    s['skin_sizes'] = struct.pack('>HH', len(blob), 0)
    return s


# ------------------------------------------------------------------ skeleton
def linkage(parents):
    """Edge joint linkage rows (QW rule, byte-exact on all vanilla skeletons): root row, then each row takes the
    four lowest joints whose parent was placed in an earlier row; short rows repeat their last pair."""
    nj = len(parents)
    rows = [[(0, 0xFFFF)] * 4]
    done = {0}
    left = set(range(1, nj))
    while left:
        ready = sorted(j for j in left if parents[j] in done)[:4]
        assert ready, 'linkage stuck'
        row = [(j, parents[j]) for j in ready]
        rows.append(row + [row[-1]] * (4 - len(row)))
        done |= set(ready)
        left -= set(ready)
    return rows


def build_es01(names, parents, poses, user, rows=None):
    """names [u32], parents [int|None], poses [48 raw bytes], user=(nu, flags, unames, uinfo)."""
    nj = len(names)
    nu, flags, unames, uinfo = user
    rows = rows or linkage(parents)
    out = bytearray(0x30)
    out[0:4] = b'ES01'
    for r in rows:
        for c, p in r:
            out += struct.pack('>HH', c, p)
    pose_at = len(out)
    for p in poses:
        out += p
    par_at = len(out)
    out += struct.pack('>%dH' % nj, *[0xFFFF if p is None else p for p in parents])
    f_at = len(out)
    out += flags
    out += b'\0' * (A16(len(out)) - len(out))
    n_at = len(out)
    out += struct.pack('>%dI' % nj, *names)
    u_at = len(out)
    out += unames
    i_at = len(out)
    out += uinfo
    out += b'\0' * (A16(len(out)) - len(out))
    struct.pack_into('>IIHHHH', out, 4, n_at, len(out), nj, nu, len(rows), 0)
    for o, v in ((0x14, pose_at), (0x18, par_at), (0x1C, n_at), (0x20, u_at), (0x24, i_at), (0x28, f_at)):
        struct.pack_into('>I', out, o, v - o)
    return bytes(out)


def parse_es(blk):
    nj, nu, nrows = U16(blk, 0xC), U16(blk, 0xE), U16(blk, 0x10)
    at = lambda o: o + U32(blk, o)
    names = [U32(blk, at(0x1C) + 4 * j) for j in range(nj)]
    poses = [blk[at(0x14) + 48 * j:at(0x14) + 48 * j + 48] for j in range(nj)]
    par = [U16(blk, at(0x18) + 2 * j) for j in range(nj)]
    par = [None if p == 0xFFFF else p for p in par]
    rows = [[(U16(blk, 0x30 + 16 * r + 4 * k), U16(blk, 0x30 + 16 * r + 4 * k + 2)) for k in range(4)]
            for r in range(nrows)]
    user = (nu, blk[at(0x28):at(0x28) + nu], blk[at(0x20):at(0x20) + 4 * nu], blk[at(0x24):at(0x24) + 4 * nu])
    return dict(nj=nj, names=names, poses=poses, parents=par, rows=rows, user=user)


# ------------------------------------------------------------------ clips
def reduce_clip(d, new):
    """Decoded clip dict: drop channels of removed joints, renumber the rest (user channels untouched)."""
    for k in ('cR', 'cT', 'cS', 'aR', 'aT', 'aS'):
        keep = [i for i, j in enumerate(d['lists'][k]) if j in new]
        d['lists'][k] = [new[d['lists'][k][i]] for i in keep]
        if k[0] == 'c':
            d['const'][k] = [d['const'][k][i] for i in keep]
        else:
            d['anim'][k] = [d['anim'][k][i] for i in keep]
    d['nj'] = len(new)
    return d
