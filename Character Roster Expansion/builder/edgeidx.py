"""Edge compressed triangle indices (index flavor 3). Format per buzz-quizworld-recomp
docs/native-geometry-data.md, triangle-code meaning found here by decoding (100% normal-consistent winding on
Stevie's TV segments):
header (8 bytes): u16 D explicit-delta count, u16 Q bias, u16 M flag-byte count, u8 W delta width, u8 0
then M flag bytes (MSB first; 1 = next explicit value, 0 = next sequential index 0,1,2,...),
ceil(T*2/8) triangle-code bytes (2 bits per triangle, MSB first),
ceil(D*W/8) packed deltas (W bits each, MSB first). Explicit values: v[i] = v[i-8] + raw[i] - Q (mod 65536).
Triangle codes: 3 = three indices from the stream; with previous triangle (a, b, c) and one index n from the
stream: 0 = (a, c, n), 1 = (c, b, n), 2 = (b, a, n).
"""
import struct
import numpy as np

REUSE = {0: (0, 2), 1: (2, 1), 2: (1, 0)}


def _bits(b):
    return np.unpackbits(np.frombuffer(bytes(b), np.uint8), bitorder='big')


def _read_fields(bits, width, count):
    out = np.zeros(count, np.int64)
    for k in range(width):
        out = (out << 1) | bits[k:k + count * width:width][:count].astype(np.int64)
    return out


def decode(buf, ni):
    """-> (T, 3) int array of triangles."""
    D, Q, M = struct.unpack('>HHH', bytes(buf[0:6]))
    W = buf[6]
    T = ni // 3
    C = (T * 2 + 7) // 8
    p = 8
    flags = _bits(buf[p:p + M]); p += M
    cb = _bits(buf[p:p + C]); p += C
    codes = cb[0:2 * T:2] * 2 + cb[1:2 * T:2]
    raw = _read_fields(_bits(buf[p:p + (D * W + 7) // 8]), W, D) if W else np.zeros(D, np.int64)
    ex = np.zeros(D, np.int64)
    for i in range(D):
        ex[i] = ((ex[i - 8] if i >= 8 else 0) + raw[i] - Q) & 0xFFFF
    stream, e, s = [], 0, 0
    for f in flags:
        if f:
            if e >= D:
                break
            stream.append(int(ex[e])); e += 1
        else:
            stream.append(s); s += 1
    tris, k, prev = [], 0, None
    for c in codes:
        if c == 3 or prev is None:
            t = (stream[k], stream[k + 1], stream[k + 2]); k += 3
        else:
            i, j = REUSE[int(c)]
            t = (prev[i], prev[j], stream[k]); k += 1
        tris.append(t)
        prev = t
    return np.array(tris, np.int64)


def encode(tris):
    """triangles -> compressed index bytes (16-aligned) and the record's idx_sizes (u16 size, u16 0).
    Uses edge reuse whenever a triangle shares the right edge with the previous one."""
    tris = [tuple(int(x) for x in t) for t in tris]
    codes, stream, prev = [], [], None
    for t in tris:
        code = 3
        if prev is not None:
            for c, (i, j) in REUSE.items():
                # same triangle up to rotation, with (prev[i], prev[j]) as its first edge
                for r in range(3):
                    tr = t[r:] + t[:r]
                    if tr[0] == prev[i] and tr[1] == prev[j]:
                        code, t = c, tr
                        break
                if code != 3:
                    break
        codes.append(code)
        stream += list(t) if code == 3 else [t[2]]
        prev = t
    flags, ex, seq = [], [], 0
    for v in stream:
        if v == seq:
            flags.append(0); seq += 1
        else:
            flags.append(1); ex.append(v)
    D = len(ex)
    ex = np.array(ex, np.int64)
    dl = np.array([(ex[i] - (ex[i - 8] if i >= 8 else 0)) for i in range(D)], np.int64)
    Q = int(-dl.min()) if D and dl.min() < 0 else 0
    raw = dl + Q
    W = max(1, int(raw.max()).bit_length()) if D else 0
    assert Q < 65536 and W <= 16
    fb = np.packbits(np.array(flags, np.uint8), bitorder='big').tobytes()
    cbits = np.zeros(2 * len(codes), np.uint8)
    cbits[0::2] = np.array(codes) >> 1
    cbits[1::2] = np.array(codes) & 1
    cb = np.packbits(cbits, bitorder='big').tobytes()
    if D:
        bits = np.zeros(D * W, np.uint8)
        for k in range(W):
            bits[k::W] = (raw >> (W - 1 - k)) & 1
        db = np.packbits(bits, bitorder='big').tobytes()
    else:
        db = b''
    out = struct.pack('>HHHBB', D, Q, len(fb), W, 0) + fb + cb + db
    out += b'\0' * ((-len(out)) % 16)
    return out, struct.pack('>HH', len(out), 0)


def optimize(tris):
    """Reorder triangles into edge-sharing runs (so most use a 1-index reuse code) and renumber vertices in
    order of first use (so new vertices are 'sequential' and cost no explicit index).
    -> (renumbered triangles, perm) with perm[new_index] = old_index."""
    tris = [tuple(int(x) for x in t) for t in tris]
    nt = len(tris)
    edge = {}
    for k, (a, b, c) in enumerate(tris):
        for u, v in ((a, b), (b, c), (c, a)):
            edge.setdefault((u, v), []).append(k)
    vt = {}
    for k, t in enumerate(tris):
        for v in t:
            vt.setdefault(v, []).append(k)
    used = np.zeros(nt, bool)
    order = []
    start = 0
    while True:
        while start < nt and used[start]:
            start += 1
        if start >= nt:
            break
        k = start
        # prefer starting next to the previous run (keeps indices local)
        if order:
            pa = order[-1]
            for v in pa:
                cand = [j for j in vt[v] if not used[j]]
                if cand:
                    k = cand[0]
                    break
        t = tris[k]
        used[k] = True
        order.append(t)
        flip = 0
        while True:
            nxt = None
            # alternate preferred codes like a strip: 0 then 1
            pref = (0, 1, 2) if flip == 0 else (1, 0, 2)
            for c in pref:
                i, j = REUSE[c]
                u, v = t[i], t[j]
                for kk in edge.get((u, v), []):
                    if not used[kk]:
                        tt = tris[kk]
                        r = tt.index(u)
                        tt = tt[r:] + tt[:r]
                        if tt[1] == v:
                            nxt = (kk, tt)
                            break
                if nxt:
                    break
            if not nxt:
                break
            used[nxt[0]] = True
            t = nxt[1]
            order.append(t)
            flip ^= 1
    # renumber by first use in the emitted index stream (encode keeps triangle rotation for reuse triangles)
    new = {}
    for t in order:
        for v in t:
            if v not in new:
                new[v] = len(new)
    perm = np.empty(len(new), np.int64)
    for o, n in new.items():
        perm[n] = o
    return np.array([[new[v] for v in t] for t in order], np.int64), perm
