"""Compares built files with the fingerprints (checksums.txt) of the version that was tested in game.

A fingerprint covers what the game reads: for .ete (textures) and .ean (animations) the unpacked content, because
the packing depends on the zlib version; for every other file its exact bytes."""
import hashlib, os, struct, zlib
import skins_build as B

HERE = os.path.dirname(os.path.abspath(__file__))
sha = lambda d: hashlib.sha1(d).hexdigest()


def unpack(d):
    if d[:4] != b'segs':
        return d
    out, p = [], 0
    while p < len(d):
        if d[p:p + 4] != b'segs':
            if any(d[p:p + 16]):
                raise ValueError('bad segs data')
            p += 16
            continue
        n = struct.unpack_from('>H', d, p + 6)[0]
        full, packed = struct.unpack_from('>II', d, p + 8)
        o = []
        for k in range(n):
            z, r, off = struct.unpack_from('>HHI', d, p + 16 + 8 * k)
            z, r, q = z or 65536, r or 65536, p + (off & ~1)
            o.append(zlib.decompress(d[q:q + z], -15) if off & 1 else d[q:q + r])
        o = b''.join(o)
        if len(o) != full:
            raise ValueError('bad segs size')
        out.append(o)
        p += max(16, (packed + 15) & ~15)
    return b''.join(out)


def fingerprint(name, d):
    h = hashlib.sha1()
    if name.endswith('.ean'):
        for e in sorted(B.ean_entries(d), key=lambda e: e['hash']):
            for part in (e['clip'].rstrip(b'\0'), e['sec'].rstrip(b'\0')):
                h.update(struct.pack('>I', len(part)) + part)
            h.update(repr((e['hash'], e['sec_hash'], e['sec_count'])).encode())
        return h.hexdigest()
    if name.endswith('ContSel.ete'):
        for k, v in sorted(dict(B.ete_rows(d)).items()):
            h.update(struct.pack('>II', k, len(v)) + v)
        return h.hexdigest()
    if name.endswith('.ete'):
        return sha(unpack(d))
    return sha(d)


def load():
    want, discs = {}, {}
    for line in open(os.path.join(HERE, 'checksums.txt'), encoding='utf-8'):
        if line.startswith('#') or not line.strip():
            continue
        h, a, n = line.rstrip('\n').split('\t')
        if a.startswith('disc:'):
            discs[a[5:], n] = h
        else:
            want[a, n] = h
    return want, discs


def listing(z):
    """Fingerprint of an archive: names, sizes and CRCs of its files."""
    return sha('\n'.join(sorted('%s %d %08x' % (i.filename, i.file_size, i.CRC) for i in z.infolist())).encode())
