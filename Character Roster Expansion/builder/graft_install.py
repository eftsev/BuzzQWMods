"""Install the soot overlay on imported characters. usage: graft_install.py <BuzzPrepare root> CHAR Cap [CHAR Cap ...]"""
import sys, os, zipfile, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import graft as G, soot, emo_convert as E, skins_build as SB, zipedit
ROOT = SB.ROOT
CENTRED = True
PUSH = {'ROBOTSUIT': 1.0}      # soot shell distance outside the surface (flat cardboard needs more)
NORMAL_PUSH = {'ROBOTSUIT'}    # push along surface normals instead of away from the bone
NO_SINK = {'ROBOTSUIT'}        # never pull shell pieces inside; the painted mask alone hides them
BODY_R = {'ROBOTSUIT': 2.6}    # soot area radius factor (box body: cover the whole box)
HEAD_DARK = {'ROBOTSUIT': (1.35, 0.45)}   # (head soot gain, head soot after bomb 1): Robbie's box head darker
SMOOTH_R = {'ROBOTSUIT': 2.5}  # blend push directions within this radius (closes cracks at bevelled box edges)
NO_SOOT = {'ROBOTSUIT': {0x6e61c1e5, 0xff8ba1ed, 0x6682f057}}   # costume 1, 2, 3
U32 = lambda d, o: struct.unpack('>I', d[o:o + 4])[0]
U16 = lambda d, o: struct.unpack('>H', d[o:o + 2])[0]


def gran_parts(q):
    ema = q.read(ROOT % ('GRAN', 'Gran', 1, 'ema'))
    esh = q.read(ROOT % ('GRAN', 'Gran', 1, 'esh'))
    ete = q.read(ROOT % ('GRAN', 'Gran', 1, 'ete'))
    mat = next(b for b in G.blocks(ema) if U32(b, 0xC) == G.OVERLAY_NAME)
    shaders = [b for b in G.blocks(esh) if U32(b, 4) in G.SHADERS]
    assert len(shaders) == 2
    tex = U32(mat, 0x134)                 # sampler record (0, texture, 0, sampler) at +0x130
    assert tex in SB.texture_refs(ema), hex(tex)
    rows = dict(SB.ete_rows(ete))
    return mat, shaders, (tex, rows[tex])


def cutout_pieces(m, ema, ete, names, share=0.15):
    """Pieces drawn with a cut-out texture (hair cards, lashes, lace): a solid soot copy would show the whole card.
    Face skin is exempt (its texture's empty atlas space is transparent)."""
    import dxt
    L = E.qw_layout(m)
    Ls, sb, recs, *_ = G._seg_info(m)
    rows = dict(SB.ete_rows(ete))
    mats = {U32(b, 4): b for b in G.blocks(ema)}
    cache, out = {}, set()
    for i in range(len(recs)):
        mi = U32(m, L['segmat'] + 4 * i)
        if names[mi] == G.FACE_SKIN:
            continue
        b = mats.get(U32(m, L['mats'] + 8 * mi + 4))
        if b is None:
            continue
        texs = [U32(b, o) for o in range(0, len(b) - 3, 4) if U32(b, o) in rows]
        if not texs:
            continue
        t = texs[0]
        if t not in cache:
            g = rows[t]
            w, h = struct.unpack('>HH', g[32:36])
            if g[24] & 0x9f != 0x88:
                cache[t] = 0.0
            else:
                a = [p[3] for row in dxt.decode5(g[0x80:], w, h) for p in row]
                cache[t] = sum(1 for x in a if x < 32) / len(a)
        if cache[t] >= share:
            out.add(i)
    return frozenset(out)


def template512(q):
    """A native QW 512x512 DXT1 texture with 10 mips (Gran's), used as the soot atlas container."""
    rows = dict(SB.ete_rows(q.read(ROOT % ('GRAN', 'Gran', 1, 'ete'))))
    g = rows[0x70794df8]
    assert struct.unpack('>HH', g[32:36]) == (512, 512) and g[24] & 0x9f == 0x86 and g[25] == 10
    return g


def cutout_alpha(m, ema, ete, names, share=0.15):
    """Material index -> alpha map (numpy, 0..1) for cut-out textured materials (hair, lids, lashes, lace)."""
    import numpy as np, dxt
    L = E.qw_layout(m)
    rows = dict(SB.ete_rows(ete))
    mats = {U32(b, 4): b for b in G.blocks(ema)}
    out = {}
    for mi in range(L['nmat']):
        if names[mi] == G.FACE_SKIN or names[mi] in G.PIE_LAYERS:
            continue
        b = mats.get(U32(m, L['mats'] + 8 * mi + 4))
        if b is None:
            continue
        texs = [U32(b, o) for o in range(0, len(b) - 3, 4) if U32(b, o) in rows]
        if not texs:
            continue
        g = rows[texs[0]]
        if g[24] & 0x9f != 0x88:
            continue
        w, h = struct.unpack('>HH', g[32:36])
        a = np.array([[p[3] for p in row] for row in dxt.decode5(g[0x80:], w, h)], np.float32) / 255.0
        if (a < 32 / 255).mean() >= share:
            out[mi] = a
    return out


def smooth_push(m0, m2, copied, radius, dist):
    """Shell vertices: replace each push by the average push direction of the shell vertices within `radius`
    (original positions), rescaled to `dist`. Hidden (sunk) vertices keep theirs."""
    import numpy as np
    from scipy.spatial import cKDTree
    L0, sb0, r0, *_ = G._seg_info(m0)
    L2, sb2, r2, *_ = G._seg_info(m2)
    n0 = len(r0)
    pos = []
    for c, i in enumerate(copied):
        a, b = r0[i], r2[n0 + c]
        nv = U16(a, 8)
        assert nv == U16(b, 8)
        pa, pb = sb0 + U32(a, 0x18), sb2 + U32(b, 0x18)
        for k in range(nv):
            pos.append((pb + 12 * k, struct.unpack('>3f', m0[pa + 12 * k:pa + 12 * k + 12]),
                        struct.unpack('>3f', m2[pb + 12 * k:pb + 12 * k + 12])))
    O = np.array([p[1] for p in pos]); S = np.array([p[2] for p in pos]); D = S - O
    out_ = np.einsum('ij,ij->i', D, D) > 0.25 * dist * dist        # pushed out (not sunk)
    t = cKDTree(O)
    out = bytearray(m2)
    for k, nb in enumerate(t.query_ball_point(O, radius)):
        if not out_[k]:
            continue
        nb = [j for j in nb if out_[j]]
        d = D[nb].mean(0)
        l = np.linalg.norm(d)
        if l < 1e-6:
            continue
        new = O[k] + d / l * dist
        struct.pack_into('>3f', out, pos[k][0], *new)
    return bytes(out)


def build(q, n, char, cap, src=None, previews=None):
    """Soot shell with a painted per-costume mask (UVs of the copies rewritten into an atlas)."""
    import es01, sootpaint
    src = src or n
    mat, shaders, (_, gran_gtf) = gran_parts(q)
    out, reps = [], []
    for v in (1, 2, 3):
        name = lambda ext: ROOT % (char, cap, v, ext)
        m, ema, esh, ete = (src.read(name(x)) for x in ('emo', 'ema', 'esh', 'ete'))
        if any(U32(b, 0xC) == G.OVERLAY_NAME for b in G.blocks(ema)):
            reps.append((v, 'already has overlay')); continue
        L = E.qw_layout(m)
        em = {x['id']: x['name'] for x in soot.ema_mats(ema)}
        names = [em[U32(m, L['mats'] + 8 * i + 4)] for i in range(L['nmat'])]
        mid = G.h('%s%d_SOOT_OVERLAY' % (char, v))
        tex = G.h('%s%d_SOOT_MASK' % (char, v))
        head = frozenset(soot.head_set(es01.parse(m)))
        # pieces never sooted, by material name: Robbie's eyes (green discs) + ears + mouth grille share one piece
        skip = frozenset(i for i in range(L['nseg']) if names[U32(m, L['segmat'] + 4 * i)] in NO_SOOT.get(char, ()))
        alpha = cutout_alpha(m, ema, ete, names)
        P = sootpaint.Painter(m, names, head, alpha)
        plan = {}
        plan['prepare'] = lambda dup: P.prepare(dup, plan['guard'])
        plan['useful'] = P.useful
        out_d = PUSH.get(char, 0.3)
        P.R *= BODY_R.get(char, 1.0)
        P.head_gain, P.head_s1 = HEAD_DARK.get(char, (1.0, sootpaint.HEAD_STAGE1))
        if char in NO_SINK:     # big flat panels: corners far from the chest must not drag the panel inside
            amt = lambda pos: out_d
        else:
            amt = lambda pos: out_d if P.body(pos) >= 0.005 else -1.5
        G.HEAD_AMT = PUSH.get(char, 0.35) if char in PUSH else 0.35
        G.BODY_NORMALS = char in NORMAL_PUSH
        m2, rep = G.add_overlay(m, mid, names, amt, head=head, uv_hook=P.hook, plan=plan, skip=skip)
        rep['cutout'] = sorted(alpha)
        rep['cells'] = (P.grid, len(P.cell_of))
        if char in SMOOTH_R:
            m2 = smooth_push(m, m2, rep['copied'], SMOOTH_R[char], PUSH.get(char, 0.3))
        G.check(m2)
        gtf, img = P.gtf(template512(q))
        if previews is not None:
            previews[(char, v)] = (img, P)
        mb = bytearray(mat)
        mb[4:8] = struct.pack('>I', mid)
        mb[0x134:0x138] = struct.pack('>I', tex)
        ema2 = G.add_blocks(ema, [bytes(mb)])
        esh2 = G.add_blocks(esh, shaders)
        ete2 = SB.ete(ete, [(tex, gtf)])[0]
        L2 = E.qw_layout(m2)
        need = {U32(m2, L2['mats'] + 8 * i + 4) for i in range(L2['nmat'])}
        assert need <= {U32(b, 4) for b in G.blocks(ema2)}
        assert set(G.SHADERS) <= {U32(b, 4) for b in G.blocks(esh2)}
        assert SB.texture_refs(ema2) <= {hh for hh, _ in SB.ete_rows(ete2)}, 'texture missing'
        out += [(name('emo'), m2), (name('ema'), ema2), (name('esh'), esh2), (name('ete'), ete2)]
        G.HEAD_AMT = 0.35
        G.BODY_NORMALS = False
        reps.append((v, rep))
    return out, reps


if __name__ == '__main__':
    root = sys.argv[1]
    pak = os.path.join(root, 'game/runtime/disc/PS3_GAME/USRDIR/GAME/GLOBAL.PAK')
    q = zipfile.ZipFile(os.path.join(root, 'Backups/before-skins-test-2026-12-08/disc/GLOBAL.PAK'))
    n = zipfile.ZipFile(pak)
    puts = []
    args = sys.argv[2:]
    for char, cap in zip(args[0::2], args[1::2]):
        files, reps = build(q, n, char, cap)
        puts += files
        for r in reps:
            print(cap, r)
    n.close()
    if puts:
        zipedit.put(pak, puts)
    print('files written:', len(puts), ' zip test:', zipfile.ZipFile(pak).testzip())
