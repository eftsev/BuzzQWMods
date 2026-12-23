"""Painted soot mask for the grafted soot shell.
Each copied piece's UVs are rewritten into its own cell of one 256x256 atlas (pieces sharing a material share a
cell); the atlas is painted from a smooth function of the vertex's 3D bind position, so the soot fades softly:
strongest on the chest, fading over shoulders / hips, lighter on the head, zero at the eyes and mouth.
R = first explosion, G = second (wider), B = 255 (as Gran's mask)."""
import math, struct
import numpy as np
from scipy.interpolate import LinearNDInterpolator, NearestNDInterpolator
import graft as G, sootmask, es01, fk

U32, U16 = G.U32, G.U16
SIZE = 512


def _desc_uv(buf, base, r):
    d = base + U32(r, 0x6c)
    n, stride = buf[d], buf[d + 1]
    for k in range(n):
        off, fmt, cnt, attr, size, slot = buf[d + 8 + 8 * k:d + 8 + 8 * k + 6]
        if slot == 8:
            assert fmt == 3 and cnt == 2 and size == 4, (fmt, cnt, size)
            return stride, off
    raise ValueError('no uv')


def read_uvs(buf, base, r):
    stride, off = _desc_uv(buf, base, r)
    p = base + U32(r, 0x1c)
    return [struct.unpack('>ee', bytes(buf[p + stride * k + off:p + stride * k + off + 4])) for k in range(U16(r, 8))]


def write_uvs(buf, base, r, uvs):
    stride, off = _desc_uv(buf, base, r)
    p = base + U32(r, 0x1c)
    for k, (u, v) in enumerate(uvs):
        buf[p + stride * k + off:p + stride * k + off + 4] = struct.pack('>ee', u, v)


HEAD_STAGE1 = 0.0     # face soot after the first bomb (fraction of full black)
HEAD_STAGE2 = 0.98     # ... after the second


def _ramp01(s, a, b):
    t = min(1.0, max(0.0, (s - a) / (b - a)))
    return t * t * (3 - 2 * t)


def _smooth(a, b, x):
    t = min(1.0, max(0.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


class Painter:
    def __init__(self, m, mat_names, head, alpha_maps=None):
        import clear
        self.m, self.head = m, head
        self.L, self.sb, self.recs, *_ = G._seg_info(m)
        self.segmat = [U32(m, self.L['segmat'] + 4 * i) for i in range(len(self.recs))]
        S = es01.parse(m)
        BW = fk.world(S['parent'], [fk.X(p[0:4], p[4:7]) for p in S['pose']])
        pel, chest = clear.spine(S)
        self.a, b = BW[pel].t, BW[chest].t
        self.Lax = math.dist(self.a, b)
        self.ax = [(b[i] - self.a[i]) / self.Lax for i in range(3)]
        self.R = 0.6 * self.Lax
        hroot = min(head, key=lambda j: sum(1 for _ in G._ancestors(S, j)))
        self.neck_z = BW[hroot].t[2]
        self.samples = {}            # cell -> list of (u, v, R, G)
        self.alpha = alpha_maps or {}  # material index -> cut-out alpha (numpy HxW, 0..1)
        self.hidden_body = 0

    # ---- soot amount from 3D bind position
    def body(self, p):
        t = sum((p[i] - self.a[i]) * self.ax[i] for i in range(3))
        lo, hi = -0.25 * self.Lax, 1.3 * self.Lax
        tc = max(lo, min(hi, t))
        c = [self.a[i] + self.ax[i] * tc for i in range(3)]
        d = math.dist(p, c) + max(0.0, t - hi, lo - t) * 1.5
        return 1.0 - _smooth(0.45 * self.R, 1.35 * self.R, d)

    def streak(self, p):
        q = (abs(p[0]), p[1], p[2])
        n1 = G._noise((q[0] * 1.3, q[1] * 1.3, q[2] * 0.45), cell=6.0)
        n2 = G._noise((q[0] * 2.5, q[1] * 2.5, q[2] * 1.0 + 50), cell=4.0)
        return 0.62 * n1 + 0.38 * n2           # [-1, 1]

    def lines(self, p):
        """Fine soot runs: thin, mostly vertical streaks (in [-1, 1])."""
        q = (abs(p[0]), p[1], p[2])
        return G._noise((q[0] * 4.0, q[1] * 4.0, q[2] * 0.35 + 7.0), cell=2.2)

    def hair_levels(self, p):
        """Hair: dark patches, second bomb only."""
        n = 0.65 * G._noise((abs(p[0]), p[1], p[2]), cell=4.0) + 0.35 * G._noise((abs(p[0]) * 2, p[1] * 2, p[2] * 2 + 3), cell=3.0)
        return (0.0, HEAD_STAGE2 * _ramp01(n, -0.15, 0.35))

    def amount(self, p, j, protect_d):
        hl = self._head_levels(p, protect_d)
        bl = self._body_levels(p, protect_d)
        t = _smooth(self.neck_z - 6.0, self.neck_z + 3.0, p[2])     # blend over the neck: no step at the jaw
        if j in self.head:
            t = max(t, 0.6)
        return (bl[0] + (hl[0] - bl[0]) * t, bl[1] + (hl[1] - bl[1]) * t)

    def _head_levels(self, p, protect_d):
        if True:                             # face: an even shade, returned as (stage 1, stage 2) levels
            f = (0.92 + 0.15 * self.streak(p)) * (0.86 + 0.14 * self.lines(p))
            if protect_d is not None:        # eyeballs only: soot right up to them
                f *= _smooth(0.1, 0.8, protect_d)
            if self._mouth_d is not None:
                f *= _smooth(0.2, 2.0, self._mouth_d)
            f = max(0.0, min(1.0, f * getattr(self, 'head_gain', 1.0)))
            return (getattr(self, 'head_s1', HEAD_STAGE1) * f, HEAD_STAGE2 * f)

    def _body_levels(self, p, protect_d):
        if True:
            s = self.body(p) * (0.75 + 0.55 * self.streak(p))
            if protect_d is not None:
                s *= _smooth(0.6, 2.5, protect_d)
        s = max(0.0, min(1.0, s))
        return (_ramp01(s, 0.55, 1.05), _ramp01(s, 0.15, 0.75))

    # ---- plan the atlas from the pieces that will be copied
    def prepare(self, dup, guard):
        self.guard = guard
        groups = sorted({self.segmat[i] for i in dup})
        g = max(1, math.ceil(math.sqrt(len(groups))))
        self.grid = g
        self.cell_of = {mat: k for k, mat in enumerate(groups)}
        self.mat_of_cell = {k: mat for mat, k in self.cell_of.items()}
        # UV bbox per material group (over all its pieces)
        self.bbox = {}
        for i in dup:
            uvs = read_uvs(self.m, self.sb, self.recs[i])
            mat = self.segmat[i]
            lo = self.bbox.get(mat, [1e9, 1e9, -1e9, -1e9])
            for u, v in uvs:
                if math.isfinite(u) and math.isfinite(v):
                    lo = [min(lo[0], u), min(lo[1], v), max(lo[2], u), max(lo[3], v)]
            self.bbox[mat] = lo
        # protected points: eye pieces + face vertices tucked inside (mouth / sockets)
        self.prot = []
        self.mouth = []                          # recessed face points (inside of the mouth, teeth)
        if guard is not None:
            for i in dup:
                r = self.recs[i]
                q0 = self.sb + U32(r, 0x18)
                for k in range(U16(r, 8)):
                    pt = struct.unpack('>3f', self.m[q0 + 12 * k:q0 + 12 * k + 12])
                    if math.dist(pt, guard.c) < guard.reach and guard.recessed(pt):
                        self.mouth.append(pt)
        if guard is not None and getattr(guard, 'eyes', None) is not None:
            for cellpts in guard.eyes.g.values():
                self.prot += cellpts

    def _cell_map(self, mat, u, v):
        k = self.cell_of[mat]
        g = self.grid
        cx, cy = k % g, k // g
        lo = self.bbox[mat]
        su = (u - lo[0]) / max(1e-6, lo[2] - lo[0])
        sv = (v - lo[1]) / max(1e-6, lo[3] - lo[1])
        cell = 1.0 / g
        pad = 3.0 / SIZE
        return (cx * cell + pad + su * (cell - 2 * pad), cy * cell + pad + sv * (cell - 2 * pad))

    def _protect_d(self, p):
        """Distance to the eye pieces; also sets self._mouth_d (distance to tucked-in mouth geometry)."""
        gd = self.guard
        self._mouth_d = None
        if gd is not None and math.dist(p, gd.c) < gd.reach:
            if gd.recessed(p):
                self._mouth_d = 0.0
            else:
                near = [q for q in self.mouth if abs(q[0] - p[0]) < 4 and abs(q[1] - p[1]) < 4 and abs(q[2] - p[2]) < 4]
                if near:
                    self._mouth_d = min(math.dist(p, q) for q in near)
        if not self.prot:
            return None
        return min(math.dist(p, q) for q in self.prot_near(p))

    def prot_near(self, p):
        best = [q for q in self.prot if abs(q[2] - p[2]) < 6 and abs(q[0] - p[0]) < 6 and abs(q[1] - p[1]) < 6]
        return best or [(1e9, 1e9, 1e9)]

    def _near_eyes(self, r0):
        """Lids / lashes / brows: cut-out pieces right around the eyeballs (sooted like the face, not as hair)."""
        if not self.prot:
            return False
        p0 = self.sb + U32(r0, 0x18)
        n = U16(r0, 8)
        P = [struct.unpack('>3f', self.m[p0 + 12 * k:p0 + 12 * k + 12]) for k in range(0, n, max(1, n // 40))]
        cx = sum(q[0] for q in self.prot) / len(self.prot)
        cz = sum(q[2] for q in self.prot) / len(self.prot)
        near = sum(1 for q in P if abs(q[2] - cz) < 8 and min(math.dist(q, e) for e in self.prot[::7]) < 5)
        return near > 0.6 * len(P)

    def useful(self, i):
        """Share of piece i's vertices that can show soot (head, or near enough to the torso)."""
        r = self.recs[i]
        p0 = self.sb + U32(r, 0x18)
        mj = G._main_joints(self.m, self.sb, r)
        n = len(mj)
        ok = 0
        for k in range(n):
            pt = struct.unpack('>3f', self.m[p0 + 12 * k:p0 + 12 * k + 12])
            ok += not self.hidden(pt, mj[k])
        return ok / max(1, n)

    def hidden(self, p, j):
        """Geometry: tuck under the skin only where the mask is already ~0 (legs, lower arms)."""
        return j not in self.head and self.body(p) < 0.005

    def hook(self, pay, base, r, i):
        """Called by graft.add_overlay for each copy: rewrite UVs into the atlas cell, record paint samples."""
        uvs = read_uvs(pay, base, r)
        r0 = self.recs[i]
        p0 = self.sb + U32(r0, 0x18)
        mj = G._main_joints(self.m, self.sb, r0)
        mat = self.segmat[i]
        new = []
        cell = self.cell_of[mat]
        hair = mat in self.alpha and sum(1 for j in mj if j in self.head) > 0.5 * len(mj) and not self._near_eyes(r0)
        for k, (u, v) in enumerate(uvs):
            p = struct.unpack('>3f', self.m[p0 + 12 * k:p0 + 12 * k + 12])
            nu, nv = self._cell_map(mat, u, v)
            new.append((nu, nv))
            if hair:
                r1, g2 = self.hair_levels(p)
            else:
                r1, g2 = self.amount(p, mj[k], self._protect_d(p))
            self.samples.setdefault(cell, []).append((nu, nv, r1, g2))
        write_uvs(pay, base, r, new)

    # ---- raster
    def image(self):
        img = np.zeros((SIZE, SIZE, 3), np.float32)
        img[:, :, 2] = 255
        g = self.grid
        c = SIZE // g
        for cell, smp in self.samples.items():
            cx, cy = cell % g, cell // g
            a = np.array(smp, np.float64)
            pts = a[:, :2] * SIZE
            ys, xs = np.mgrid[cy * c:(cy + 1) * c, cx * c:(cx + 1) * c]
            q = np.stack([xs.ravel() + 0.5, ys.ravel() + 0.5], 1)
            for ch, col in ((0, 2), (1, 3)):
                vals = a[:, col]
                lin = LinearNDInterpolator(pts, vals)(q)
                near = NearestNDInterpolator(pts, vals)(q)
                s = np.where(np.isnan(lin), near, lin).reshape(c, c)
                img[cy * c:(cy + 1) * c, cx * c:(cx + 1) * c, ch] = np.clip(s, 0, 1) * 255
            mat = self.mat_of_cell.get(cell)
            if mat in self.alpha:                # cut-out texture: soot only where the card is solid
                A = self.alpha[mat]
                lo = self.bbox[mat]
                pad = 3.0
                fx = (xs + 0.5 - cx * c - pad) / (c - 2 * pad)
                fy = (ys + 0.5 - cy * c - pad) / (c - 2 * pad)
                u = lo[0] + fx * (lo[2] - lo[0])
                v = lo[1] + fy * (lo[3] - lo[1])
                H, W = A.shape
                ai = A[(np.floor(v * H).astype(int)) % H, (np.floor(u * W).astype(int)) % W]
                img[cy * c:(cy + 1) * c, cx * c:(cx + 1) * c, 0] *= ai
                img[cy * c:(cy + 1) * c, cx * c:(cx + 1) * c, 1] *= ai
        return img

    def gtf(self, gran_gtf):
        img = self.image()
        g = bytearray(gran_gtf)
        mips = g[25]
        data = bytearray()
        cur = img
        for _ in range(mips):
            lst = [[tuple(int(x) for x in px) for px in row] for row in cur]
            data += sootmask._encode(lst)
            if cur.shape[0] > 1:
                cur = cur.reshape(cur.shape[0] // 2, 2, cur.shape[1] // 2, 2, 3).mean(axis=(1, 3))
        assert len(data) <= len(g) - 0x80
        g[0x80:0x80 + len(data)] = data
        return bytes(g), img
