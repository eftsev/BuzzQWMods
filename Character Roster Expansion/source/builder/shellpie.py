"""3D cream from Quiz TV's own pie shell (the user's "3D-fy the TV pie map" method).

The TV pie is a body-hugging shell, skinned like the body, painted by a mask texture (magenta = face splat,
white = chest splat, blue = none). Here each region becomes real 3D cream on that same shell:
  * signed distance to the mask edge is taken in texture space (pixels), turned into world units per vertex
  * height above the shell = smooth function of that distance: rises from 0 exactly at the mask edge, levels off at
    the cream thickness inside; outside the edge the shell sinks under the skin with the same slope, so every
    triangle crosses the skin precisely on the TV outline (sub-vertex accurate)
  * the cream thickness varies with the TV cream texture (lighter = thicker) for lumps that match the texture
  * normals follow the new surface (height gradient), so it lights as 3D
Vertex count, index list, UVs and the TV skin weights are kept: the cream moves exactly like TV's shell.
"""
import numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree

H_MAX = {'face': 2.2, 'chest': 1.8}     # cream thickness inside the splat
SLOPE = 1.6                             # rise per unit distance at the edge
SINK = 2.0                              # depth outside the splat
LUMP = 0.30                             # +- share of thickness from the cream texture
LUMP_BLUR = 6                           # px blur of the cream texture before use as height
EDGE_PAD = 0.0                          # world units added to the splat (+ = grow)
LAST = {}


def region_mask(mask, kind):
    m = mask
    return ((m[..., 0] > .5) & (m[..., 1] < .5)) if kind == 'face' else (m[..., 1] > .5)


def signed_px(M):
    """signed distance to the region edge in pixels (+ inside)."""
    return ndimage.distance_transform_edt(M) - ndimage.distance_transform_edt(~M)


def sample(img, uv):
    """bilinear sample of a 2D array at uv (0..1, v down = row)."""
    hh, w = img.shape[:2]
    x = np.clip((uv[:, 0] % 1.0) * w - 0.5, 0, w - 1.001)
    y = np.clip((uv[:, 1] % 1.0) * hh - 0.5, 0, hh - 1.001)
    x0, y0 = x.astype(int), y.astype(int)
    fx, fy = x - x0, y - y0
    a = img[y0, x0] * (1 - fx) + img[y0, x0 + 1] * fx
    b = img[y0 + 1, x0] * (1 - fx) + img[y0 + 1, x0 + 1] * fx
    return a * (1 - fy) + b * fy


def px_scale(pos, uv, res, k=8):
    """world units per texture pixel at each vertex (neighbours across UV seams ignored)."""
    d, i = cKDTree(pos).query(pos, k=k)
    duv = np.linalg.norm((uv[i] - uv[:, None]) * res, axis=2)
    r = d / np.maximum(duv, 1e-6)
    ok = (duv > 0.3) & (duv < 40) & (d > 1e-4)
    r = np.where(ok, r, np.nan)
    s = np.nanmedian(r[:, 1:], axis=1)
    return np.where(np.isfinite(s), s, np.nanmedian(s))


def build(shell, mask, cream_lum, kind, allow=None):
    """-> new shell dict (pos, nrm moved) carrying the 3D cream for one region. allow: optional bool per vertex
    (False = never cream there, e.g. arm skin)."""
    pos, uv = shell['pos'], shell['uv']
    n = shell['nrm'] / np.maximum(np.linalg.norm(shell['nrm'], axis=1), 1e-6)[:, None]
    M = region_mask(mask, kind)
    res = M.shape[0]
    sd = sample(signed_px(M), uv) * px_scale(pos, uv, res) + EDGE_PAD
    if allow is not None:
        sd = np.where(allow, sd, np.minimum(sd, -2.0))
    lum = ndimage.gaussian_filter(cream_lum, LUMP_BLUR, mode='wrap')
    lum = (lum - lum.mean()) / max(lum.std(), 1e-6)
    hc = H_MAX[kind] * (1 + LUMP * np.clip(sample(lum, uv), -2, 2) / 2)
    h = np.where(sd > 0, hc * np.tanh(sd * SLOPE / hc), SINK * np.tanh(sd * SLOPE / SINK))
    new = pos + n * h[:, None]
    # normals of the raised surface: n - grad(h) (least squares over neighbours in the tangent plane)
    d, i = cKDTree(pos).query(pos, k=9)
    duv = np.linalg.norm(uv[i] - uv[:, None], axis=2)
    g = np.zeros_like(pos)
    for v in range(len(pos)):
        js = i[v, 1:][(duv[v, 1:] < 0.05) & (d[v, 1:] > 1e-4)]
        if len(js) < 3:
            continue
        D = pos[js] - pos[v]
        D = D - np.outer(D @ n[v], n[v])
        dh = h[js] - h[v]
        gv, *_ = np.linalg.lstsq(D, dh, rcond=None)
        g[v] = gv - (gv @ n[v]) * n[v]
    nn = n - g
    nn /= np.maximum(np.linalg.norm(nn, axis=1), 1e-6)[:, None]
    out = dict(shell)
    out['pos'] = new
    out['nrm'] = nn.astype(shell['nrm'].dtype)
    LAST.setdefault('runs', []).append(dict(kind=kind, sd=sd, h=h, pos=new, vis=sd > 0, nv=len(pos), n0=n, p0=pos))
    return out
