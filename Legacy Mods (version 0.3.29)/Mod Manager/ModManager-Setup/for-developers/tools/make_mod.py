"""Makes a Buzz Mod Manager recipe (recipe.bmm) from a finished, tested install.

A recipe rebuilds every file of the mod from the user's own game copies: each target entry is a list of
COPY ops (bytes taken from an entry of a source game or of the user's own Buzz! Quiz World files) and
ADD ops (bytes that exist in no game: the converted geometry/animation data). Every rebuilt entry is
checked against its SHA-1, so a build can only produce the exact files that were tested in game.

    python make_mod.py <config.json>

config.json:
  {"out": ".../Character Roster Expansion/recipe.bmm",
   "modded": ".../game/runtime"            (the runtime folder that has the mod installed),
   "base":   ".../game/runtime"            (a runtime folder with untouched files, same title),
   "title":  "BCES00647",
   "sources": {"umq": "<dump root>", "qtv_eu": "...", "qtv_us": "..."},
   "targets": [{"archive": "disc/PS3_GAME/USRDIR/GAME/GLOBAL.PAK", "only": ["prefix", ...]}, ...]}

File format (little endian):
  "BZMODRC1", u32 json length, JSON, u32 op count, ops (16 bytes: u8 kind 1=copy 2=add, 3 pad,
  u32 source index (copy), u32 offset (copy: in the source entry), u32 length), literal blobs.
  Each entry's literal data is one qCompress blob (u32 big-endian size + zlib stream); ADD ops read it
  in order. JSON "sources": [{"source": "qtv_eu" | "game", "archive": path, "entry": name, "size", "sha1"}].
  Archive paths under "game" are relative to game/runtime; "{title}" is the base game's title ID.
"""
import hashlib
import json
import os
import struct
import sys
import time
import zipfile
import zlib

import numpy as np

W = 32          # match window
STRIDE = 8      # anchor stride in source data -> every match of >= W+STRIDE-1 bytes is found
MIN_COPY = 48   # shorter matches are stored as literal data
RNG = np.random.default_rng(1234)
WEIGHTS = RNG.integers(1, 2**63, size=W, dtype=np.uint64) | np.uint64(1)


def window_hashes(data: bytes) -> np.ndarray:
    a = np.frombuffer(data, np.uint8).astype(np.uint64)
    n = len(a) - W + 1
    if n <= 0:
        return np.zeros(0, np.uint64)
    h = np.zeros(n, np.uint64)
    with np.errstate(over='ignore'):
        for j in range(W):
            h += a[j:j + n] * WEIGHTS[j]
    return h


class Pool:
    """Concatenated candidate source entries with a sorted anchor index."""

    def __init__(self, refs, reader):
        self.refs, parts, self.starts = refs, [], []
        pos = 0
        for r in refs:
            d = reader(r)
            self.starts.append(pos)
            parts.append(d)
            pos += len(d)
        self.ends = np.array(self.starts[1:] + [pos], np.int64)
        self.starts = np.array(self.starts, np.int64)
        self.buf = b''.join(parts)
        self.arr = np.frombuffer(self.buf, np.uint8)
        h = window_hashes(self.buf)
        pos_ = np.arange(0, len(h), STRIDE, dtype=np.int64)
        hs = h[pos_]
        order = np.argsort(hs, kind='stable')
        self.hash, self.pos = hs[order], pos_[order]


def first_mismatch(a, b):
    n = min(len(a), len(b))
    a, b = a[:n], b[:n]
    step = 4096
    for s in range(0, n, step):
        d = np.flatnonzero(a[s:s + step] != b[s:s + step])
        if len(d):
            return s + int(d[0])
    return n


def delta(target: bytes, pool: Pool):
    """-> list of ('C', ref_index, offset, length) / ('A', bytes)."""
    ops, lit = [], bytearray()
    t_arr = np.frombuffer(target, np.uint8)
    if pool is None or len(pool.buf) < W or len(target) < W:
        return [('A', bytes(target))]
    th = window_hashes(target)
    idx = np.searchsorted(pool.hash, th)
    idx[idx >= len(pool.hash)] = len(pool.hash) - 1
    hit = pool.hash[idx] == th
    tpos = np.flatnonzero(hit)
    spos = pool.pos[idx[tpos]]
    t, k, n = 0, 0, len(target)

    def flush():
        if lit:
            ops.append(('A', bytes(lit)))
            lit.clear()
    while k < len(tpos):
        tp, sp = int(tpos[k]), int(spos[k])
        if tp < t:
            k = int(np.searchsorted(tpos, t))
            continue
        if not np.array_equal(t_arr[tp:tp + W], pool.arr[sp:sp + W]):
            k += 1
            continue
        e = int(np.searchsorted(pool.starts, sp, side='right')) - 1     # source entry
        e_start, e_end = int(pool.starts[e]), int(pool.ends[e])
        if sp + W > e_end:
            k += 1
            continue
        # extend backwards into the pending literal, then forwards
        b = 0
        while tp - b > t and sp - b > e_start and target[tp - b - 1] == pool.buf[sp - b - 1]:
            b += 1
        fwd = W + first_mismatch(t_arr[tp + W:n], pool.arr[sp + W:e_end])
        length = b + fwd
        if length < MIN_COPY:
            k += 1
            continue
        lit += target[t:tp - b]
        flush()
        ops.append(('C', e, sp - b - e_start, length))
        t = tp - b + length
        k = int(np.searchsorted(tpos, t))
    lit += target[t:]
    flush()
    return ops


def zip_entries(path):
    z = zipfile.ZipFile(path)
    return z, {i.filename: i for i in z.infolist()}


def main(cfg_path):
    cfg = json.load(open(cfg_path, encoding='utf-8'))
    title = cfg['title']
    t0 = time.time()
    # --- archives that can be read: sources (dumps) and the base game
    readers = {}

    def open_archive(source, archive):
        key = (source, archive)
        if key not in readers:
            if source == 'game':
                root = cfg['base']
                path = os.path.join(root, archive.replace('{title}', title))
            else:
                path = os.path.join(cfg['sources'][source], archive)
            readers[key] = zip_entries(path) if os.path.exists(path) else (None, {})
        return readers[key]

    def read_ref(r):
        z, _ = open_archive(r['source'], r['archive'])
        return z.read(r['entry'])

    game_dir = 'PS3_GAME/USRDIR/GAME/'
    src_archives = {}  # source -> list of archive paths
    for s, root in cfg['sources'].items():
        names = sorted(os.listdir(os.path.join(root, game_dir)))
        src_archives[s] = [game_dir + n for n in names if n.upper().endswith('.PAK')
                           and (n.upper().startswith('GLOBAL') or n.upper().startswith('CHRSND'))]
    base_archives = ['disc/' + game_dir + n for n in sorted(os.listdir(os.path.join(cfg['base'], 'disc', game_dir)))
                     if n.upper().endswith('.PAK') and (n.upper().startswith('GLOBAL') or n.upper().startswith('CHRSND'))]
    base_archives.append('dev_hdd0/game/{title}/USRDIR/Patched/GLOBALSCRIPTS.SDAT.dec')
    for t in cfg['targets']:               # every archive the mod changes is also a source of original bytes
        if t['archive'] not in base_archives and os.path.exists(os.path.join(cfg['base'], t['archive'].replace('{title}', title))):
            base_archives.append(t['archive'])
    all_refs = []
    for s, archives in src_archives.items():
        for a in archives:
            _, infos = open_archive(s, a)
            all_refs += [{'source': s, 'archive': a, 'entry': n, 'size': i.file_size, 'crc': i.CRC}
                         for n, i in infos.items() if i.file_size]
    for a in base_archives:
        _, infos = open_archive('game', a)
        all_refs += [{'source': 'game', 'archive': a, 'entry': n, 'size': i.file_size, 'crc': i.CRC}
                     for n, i in infos.items() if i.file_size]
    by_crc, by_folder, by_base = {}, {}, {}
    for r in all_refs:
        by_crc.setdefault((r['crc'], r['size']), []).append(r)
        by_folder.setdefault(r['entry'].rsplit('/', 1)[0].lower(), []).append(r)
        by_base.setdefault(r['entry'].rsplit('/', 1)[-1].lower(), []).append(r)
    print('source entries indexed: %d (%.0fs)' % (len(all_refs), time.time() - t0), flush=True)

    sources, source_index = [], {}

    def ref_id(r):
        key = (r['source'], r['archive'], r['entry'])
        if key not in source_index:
            data = read_ref(r)
            source_index[key] = len(sources)
            sources.append({'source': r['source'], 'archive': r['archive'], 'entry': r['entry'],
                            'size': len(data), 'sha1': hashlib.sha1(data).hexdigest()})
        return source_index[key]

    pools = {}

    def pool_for(name, archive_is_scripts):
        base = name.rsplit('/', 1)[-1].lower()
        folder = name.rsplit('/', 1)[0].lower()
        if archive_is_scripts or name.lower().endswith('.clu'):
            key = ('clu', base)
            refs = by_base.get(base, []) or by_base.get('character_34.clu', [])
        elif '/bz3_contestants/' in folder:
            key = ('folder', folder)
            refs = by_folder.get(folder, [])
        else:
            key = ('base', base)
            refs = by_base.get(base, [])
        if key not in pools:
            refs = sorted(refs, key=lambda r: (r['source'], r['archive'], r['entry']))
            pools.clear() if len(pools) > 6 else None
            pools[key] = Pool(refs, read_ref) if refs else None
        return pools[key]

    archives, entries, ops_bin, blobs = [], [], bytearray(), bytearray()
    op_count = 0
    stats = {'copy': 0, 'add': 0}
    for ti, tgt in enumerate(cfg['targets']):
        rel = tgt['archive']
        modded = os.path.join(cfg['modded'], rel.replace('{title}', title))
        basefile = os.path.join(cfg['base'], rel.replace('{title}', title))
        zm, im = zip_entries(modded)
        ib = zip_entries(basefile)[1] if os.path.exists(basefile) else {}
        archives.append({'path': rel, 'create': not os.path.exists(basefile)})
        changed = [n for n, i in im.items()
                   if (n not in ib or ib[n].CRC != i.CRC or ib[n].file_size != i.file_size)
                   and (not tgt.get('only') or any(n.startswith(p) for p in tgt['only']))]
        print('%s: %d entries to rebuild' % (rel, len(changed)), flush=True)
        scripts = 'SCRIPTS' in rel.upper()
        for n in sorted(changed, key=lambda n: n.rsplit('/', 1)[0]):
            data = zm.read(n)
            info = im[n]
            same = by_crc.get((info.CRC, info.file_size), [])
            same = [r for r in same if read_ref(r) == data][:1]
            if same:
                ops = [('C', None, 0, len(data))]
                ops[0] = ('C', ref_id(same[0]), 0, len(data))
            else:
                pool = pool_for(n, scripts)
                raw = delta(data, pool)
                ops = [(o[0], ref_id(pool.refs[o[1]]), o[2], o[3]) if o[0] == 'C' else o for o in raw]
            lit = bytearray()
            start = op_count
            for o in ops:
                if o[0] == 'C':
                    ops_bin += struct.pack('<B3xIII', 1, o[1], o[2], o[3])
                    stats['copy'] += o[3]
                else:
                    ops_bin += struct.pack('<B3xIII', 2, 0, 0, len(o[1]))
                    lit += o[1]
                    stats['add'] += len(o[1])
                op_count += 1
            blob_off = len(blobs)
            if lit:
                blobs += struct.pack('>I', len(lit)) + zlib.compress(bytes(lit), 9)
            # self-check: rebuild from the ops
            out, lp = bytearray(), 0
            for o in ops:
                if o[0] == 'C':
                    s = sources[o[1]]
                    out += read_ref(s)[o[2]:o[2] + o[3]]
                else:
                    out += lit[lp:lp + len(o[1])]
                    lp += len(o[1])
            assert out == data, n
            entries.append({'archive': ti, 'name': n, 'size': len(data), 'sha1': hashlib.sha1(data).hexdigest(),
                            'ops': [start, op_count - start], 'lit': [blob_off, len(blobs) - blob_off]})
        print('   copied %.1f MB, literal %.1f MB, packed literal %.1f MB (%.0fs)' % (
            stats['copy'] / 1e6, stats['add'] / 1e6, len(blobs) / 1e6, time.time() - t0), flush=True)
    header = {'format': 1, 'title': title, 'sources': sources, 'archives': archives, 'entries': entries}
    js = json.dumps(header, separators=(',', ':')).encode()
    os.makedirs(os.path.dirname(cfg['out']), exist_ok=True)
    with open(cfg['out'], 'wb') as f:
        f.write(b'BZMODRC1' + struct.pack('<I', len(js)) + js + struct.pack('<I', op_count) + ops_bin + blobs)
    print('wrote %s: %d entries, %d ops, %.1f MB' % (cfg['out'], len(entries), op_count, os.path.getsize(cfg['out']) / 1e6))


if __name__ == '__main__':
    main(sys.argv[1])
