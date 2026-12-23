"""Convert Music Quiz (UMQ) contestants to Quiz World (QW) format.

build(qw_pak, umq_pak, CHAR, Cap, umq_shared) -> [(zip name, bytes)] for variants 1..3:
  .emo  model      (emo_convert); pie-splat materials renamed MUM_ -> BZ9_
  .ete  textures   rebuilt QW style + the UMQ SharedTextures the materials use
  .ema  materials  header rewrite + QW sampler convention + pie-splat renames
  .esh  shaders    as is (same format)
  .ean  animations EA04->EA03, QW row table, MUM_->BZ9_ names, BOMB stand-ins,
                   prop clips (pie/bomb parents + soot) taken from QW Knight
  .esc  PIP camera QW template with the converted model's camera id
"""
import struct
import zlib

import emo_convert
import prop_clip
from segs import unsegs

U32 = lambda b, o: struct.unpack('>I', b[o:o + 4])[0]
U16 = lambda b, o: struct.unpack('>H', b[o:o + 2])[0]
ROOT = 'Global/GRAPHICS/BZ3_CONTESTANTS/BZ3_%s/%s%d.%s'
SHARED_ETE = 'Global/GRAPHICS/SHAREDTEXTURES/SharedTextures.ete'
Z = bytes(1)


def h(name):
    return (~zlib.crc32(name.upper().encode())) & 0xFFFFFFFF


def align(n, a):
    return (n + a - 1) & ~(a - 1)


# ---------------------------------------------------------------- segs container
def segs(data, ver=4):
    chunks = [data[i:i + 0x10000] for i in range(0, len(data), 0x10000)]
    table_end = 16 + 8 * len(chunks)
    body = bytearray()
    rows = []
    pos = table_end
    for c in chunks:
        co = zlib.compressobj(9, zlib.DEFLATED, -15)
        z = co.compress(c) + co.flush()
        packed, flag = (z, 1) if len(z) < len(c) else (c, 0)
        pad = align(pos, 16) - pos
        body += Z * pad
        pos += pad
        rows.append(struct.pack('>HHI', len(packed) & 0xFFFF, len(c) & 0xFFFF, pos | flag))
        body += packed
        pos += len(packed)
    hdr = b'segs' + struct.pack('>HHII', ver, len(chunks), len(data), table_end + len(body))
    out = hdr + b''.join(rows) + bytes(body)
    assert unsegs(out)[0] == data
    return out


# ---------------------------------------------------------------- textures
def ete_rows(raw):
    """UMQ or QW .ete (segs) -> list of (hash, gtf bytes)."""
    d = unsegs(raw)[0]
    out = []
    for i in range(U16(d, 4)):
        r = 0x10 + 0x20 * i
        g = r + 8 + U32(d, r + 0x10)
        out.append((U32(d, r + 0xC), d[g:g + 0x80 + U32(d, g + 4)]))
    return out


def ete(umq_raw, extra=()):
    """Rebuild as a QW .ete; extra = more (hash, gtf) rows appended (shared textures)."""
    rows = ete_rows(umq_raw) + list(extra)
    n = len(rows)
    hdr = 0x10 + 0x20 * n + 8
    out = bytearray(align(hdr, 0x80))
    struct.pack_into('>IHH', out, 0, 0x00010000, n, hdr)
    for i, (hh, g) in enumerate(rows):
        r = 0x10 + 0x20 * i
        at = align(len(out), 0x80)
        out += Z * (at - len(out))
        g = bytearray(g)
        if U32(g, 0) == 0x02010100:
            g[0:4] = struct.pack('>I', 0x01040100)
        assert U32(g, 0) in (0x01040100, 0x01080000), hex(U32(g, 0))
        assert U32(g, 8) == 1
        struct.pack_into('>II', out, r + 0xC, hh, at - r - 8)
        out += g
    out += Z * (align(len(out), 0x80) - len(out))
    return segs(bytes(out)), [hh for hh, _ in rows]


def texture_refs(ema_qw):
    """Texture hashes a (QW layout) .ema samples: records (0, tex, .., 0x0c000000 at +0x18)."""
    n = U16(ema_qw, 4)
    refs = set()
    for i in range(n):
        s = U32(ema_qw, 0x18 + 4 * i)
        e = U32(ema_qw, 0x18 + 4 * i + 4) if i + 1 < n else len(ema_qw)
        b = ema_qw[s:e]
        for o in range(0, len(b) - 0x1C, 4):
            if U32(b, o) == 0 and U32(b, o + 0x18) == 0x0C000000 and U32(b, o + 4):
                refs.add(U32(b, o + 4))
    return refs


def pie_renames(char):
    """MUM_<CHAR>[_ALTnn]_PIESPLAT_FACE/CHEST -> BZ9_... (QW hides/shows pie splats by these names)."""
    pre = 'BZ3_' if char == '80SGIRL' else 'BZ9_'
    m = {}
    for alt in ('', '_ALT01', '_ALT02'):
        for part in ('FACE', 'CHEST'):
            tail = char + alt + '_PIESPLAT_' + part
            m[h('MUM_' + tail)] = h(pre + tail)
    return m


# ---------------------------------------------------------------- materials
def ema(u, rename=None):
    assert u[0:4] == bytes.fromhex('00020200'), u[:4].hex()
    n = U16(u, 4)
    offs = [U32(u, 0x20 + 4 * i) for i in range(n)] + [len(u)]
    blocks = []
    for i in range(n):
        b = u[offs[i]:offs[i + 1]].rstrip(Z)
        b = b.replace(bytes.fromhex('0c00000000005878'), bytes.fromhex('0c00000000009400'))
        bb = bytearray(b)
        if rename and U32(bb, 4) in rename:
            bb[4:8] = struct.pack('>I', rename[U32(bb, 4)])
        # parameter words written by the tool: UMQ (0, xxxx5878) -> QW (0x0f000000, xxxx9400)
        for o in range(8, len(bb) - 4, 4):
            if U32(bb, o) == 0 and U32(bb, o + 4) & 0xFFFF == 0x5878 and U32(bb, o - 8) == 0:
                bb[o:o + 4] = bytes.fromhex('0f000000')
                bb[o + 6:o + 8] = bytes.fromhex('9400')
        blocks.append(bytes(bb))
    out = bytearray(u[0:0x18])
    out[0:4] = bytes.fromhex('00020100')
    out += Z * (4 * n)
    pos = align(len(out), 16)
    out += Z * (pos - len(out))
    for i, b in enumerate(blocks):
        out[0x18 + 4 * i:0x1C + 4 * i] = struct.pack('>I', len(out))
        out += b + Z * (align(len(b), 16) - len(b))
    return bytes(out), [U32(b, 4) for b in blocks]


def rename_model_materials(model, rename):
    m = bytearray(model)
    L = emo_convert.qw_layout(m)
    for i in range(L['nmat']):
        o = L['mats'] + 8 * i + 4
        if U32(m, o) in rename:
            m[o:o + 4] = struct.pack('>I', rename[U32(m, o)])
    return bytes(m)


# ---------------------------------------------------------------- animations
def ean_entries(d):
    """-> list of dict(hash, clip, sec_hash, sec_count, sec) from a QW or UMQ .ean."""
    qw = d[2] == 2
    base = 0x18 if qw else 0x10
    n = U16(d, 4)
    rows = [base + 0x30 * i for i in range(n)]
    starts = sorted({r + U32(d, r + 0x14) for r in rows} | {r + U32(d, r + 0x18) for r in rows if U32(d, r + 0xC)})
    starts.append(len(d))
    nxt = lambda o: starts[starts.index(o) + 1]
    out = []
    for r in rows:
        a = r + U32(d, r + 0x14)
        e = dict(hash=U32(d, r + 4), clip=d[a:nxt(a)], sec_hash=U32(d, r + 0xC), sec_count=U32(d, r + 0x10), sec=b'')
        if e['sec_hash']:
            b = r + U32(d, r + 0x18)
            e['sec'] = d[b:nxt(b)]
        assert e['clip'][:3] == b'EA0', e['clip'][:4]
        out.append(e)
    return out


def ean_write(entries):
    n = len(entries)
    hdr = bytearray(0x18 + 0x30 * n)
    hdr[0:4] = bytes.fromhex('00010200')
    hdr[4:8] = struct.pack('>HH', n, len(hdr))
    pos = align(len(hdr), 0x80)
    blobs = []
    for i, e in enumerate(entries):
        r = 0x18 + 0x30 * i
        struct.pack_into('>I', hdr, r + 4, e['hash'])
        sec_at = None
        if e['sec']:
            sec_at = align(pos, 0x10)
            blobs.append((sec_at, e['sec']))
            pos = sec_at + len(e['sec'])
        clip_at = align(pos, 0x80)
        blobs.append((clip_at, e['clip']))
        pos = clip_at + len(e['clip'])
        struct.pack_into('>I', hdr, r + 0x14, clip_at - r)
        struct.pack_into('>II', hdr, r + 0xC, e['sec_hash'], e['sec_count'])
        if sec_at is not None:
            struct.pack_into('>I', hdr, r + 0x18, sec_at - r)
    out = bytearray(align(pos, 0x80))
    out[0:len(hdr)] = hdr
    for at, b in blobs:
        out[at:at + len(b)] = b
    return bytes(out)


BOMB_STANDINS = {
    '_BOMB_INTRO.ANIM': '_IDLE_NEUTRAL.ANIM',
    '_BOMB_HOLD.ANIM': '_IDLE_NEUTRAL.ANIM',
    '_BOMB_HOLD_ALTER.ANIM': '_IDLE_NEUTRAL_ALTER_A.ANIM',
    '_BOMB_CATCH.ANIM': '_HIT_BUZZER.ANIM',
    '_BOMB_THROW.ANIM': '_TAUNT_A.ANIM',
    '_BOMB_EXPLODE.ANIM': '_PIE_HIT_FACE.ANIM',
    '_BOMB_OUTRO.ANIM': '_IDLE_NEUTRAL.ANIM',
    '_TAUNT_B.ANIM': '_TAUNT_A.ANIM',
}
PROPS = ['MO.PIEPARENT.PIE1CHEST%s.ANIM', 'MO.PIEPARENT.PIE1FACE%s.ANIM', 'MO.PIEPARENT.PIE3FACE%s.ANIM'] + \
        ['MO.BOMBPARENT.%%s%s.ANIM' % s for s in ('BOMBCATCH', 'BOMBHOLD', 'BOMBHOLDALTER', 'BOMBINTRO',
                                                  'BOMBOUTRO', 'BOMBTHROW')]
SHARED = ['AN.SOOT_CHEST_1.SHADERANIM', 'AN.SOOT_CHEST_2.SHADERANIM']


def ean(umq_raw, qw_knight, char, suffixes, report):
    """suffixes: clip suffixes QW asks every character for (e.g. '_HIT_BUZZER.ANIM')."""
    pre = 'BZ3_' if char == '80SGIRL' else 'BZ9_'
    src = {e['hash']: e for e in ean_entries(umq_raw)}
    known = {}
    for s in set(suffixes) | set(BOMB_STANDINS) | {x.replace('.ANIM', '_PAPERFACE.ANIM') for x in suffixes}:
        for p in ('MUM_', 'BZ9_', 'BZ3_', ''):
            known[h(p + char + s)] = s
    by_suffix = {}
    for hh, e in src.items():
        if hh in known:
            by_suffix.setdefault(known[hh], e)
    out = []
    used = set()
    for s, e in sorted(by_suffix.items()):
        out.append(dict(hash=h(pre + char + s), clip=b'EA03' + e['clip'][4:], sec_hash=0, sec_count=0, sec=b''))
        used.add(s)
    missing = [s for s in suffixes if s not in used]
    for s in missing:
        e = by_suffix[BOMB_STANDINS.get(s, '_IDLE_NEUTRAL.ANIM')]
        out.append(dict(hash=h(pre + char + s), clip=b'EA03' + e['clip'][4:], sec_hash=0, sec_count=0, sec=b''))
    report['stand-ins'] = missing
    # props + shader anims: QW Knight's, renamed; pie props use the character's own Music Quiz clips
    # (tuned to its body) converted to QW's 1-joint form, with the Knight's prop skeleton row data
    kn = {e['hash']: e for e in ean_entries(qw_knight)}
    own_props = []
    for p in PROPS:
        e = dict(kn[h(p % 'KNIGHT')])
        e['hash'] = h(p % char)
        if p.startswith('MO.PIEPARENT.') and e['hash'] in src:
            e['clip'] = prop_clip.umq_prop_to_qw(src[e['hash']]['clip'])
            own_props.append(p.split('.')[2][:-2])
        out.append(e)
    report['own_pie_clips'] = own_props
    for p in SHARED:
        out.append(dict(kn[h(p)]))
    hashes = [e['hash'] for e in out]
    assert len(hashes) == len(set(hashes)), 'duplicate clip names'
    report['clips'] = len(out)
    return ean_write(out)


def check_ean(d):
    es = ean_entries(d)
    assert all(e['clip'][:4] == b'EA03' for e in es)
    return len(es)


# ---------------------------------------------------------------- whole character
def qw_suffixes(q):
    """Suffixes QW's own Knight clip set uses (BZ9_KNIGHT_<suffix>)."""
    import ean_names
    d = q.read(ROOT % ('KNIGHT', 'Knight', 1, 'ean'))
    return sorted(n.split('KNIGHT', 1)[1] for _, n in ean_names.resolve(d, 'KNIGHT')
                  if n and n.startswith('BZ9_KNIGHT_'))


def build(q, u, char, cap, shared=None):
    rd = lambda z, n: z.read(n)
    knight_emo = rd(q, ROOT % ('KNIGHT', 'Knight', 1, 'emo'))
    knight_ean = rd(q, ROOT % ('KNIGHT', 'Knight', 1, 'ean'))
    esc_tmpl = rd(q, ROOT % ('YOGI', 'Yogi', 1, 'esc'))
    if shared is None:
        shared = dict(ete_rows(rd(u, SHARED_ETE)))
    sfx = qw_suffixes(q)
    ren = pie_renames(char)
    files, report = [], {}
    for v in (1, 2, 3):
        name = lambda ext: ROOT % (char, cap, v, ext)
        model, cam = emo_convert.convert(rd(u, name('emo')), knight_emo)
        emo_convert.check_qw(model)
        model = rename_model_materials(model, ren)
        mats, mat_hashes = ema(rd(u, name('ema')), ren)
        own = [hh for hh, _ in ete_rows(rd(u, name('ete')))]
        need = texture_refs(mats) - set(own)
        extra = [(hh, shared[hh]) for hh in sorted(need) if hh in shared]
        tex, tex_hashes = ete(rd(u, name('ete')), extra)
        anims = ean(rd(u, name('ean')), knight_ean, char, sfx, report)
        check_ean(anims)
        # links: model -> materials -> textures
        L = emo_convert.qw_layout(model)
        need_mats = {U32(model, L['mats'] + 8 * i + 4) for i in range(L['nmat'])}
        assert need_mats <= set(mat_hashes), ('materials missing', [hex(x) for x in need_mats - set(mat_hashes)])
        pies = [x for x in ren.values() if x in need_mats]
        files += [(name('emo'), model), (name('ete'), tex), (name('ema'), mats), (name('esh'), rd(u, name('esh'))),
                  (name('ean'), anims), (name('esc'), esc_tmpl[:0x24] + cam + esc_tmpl[0x28:])]
        report.setdefault('variants', []).append(dict(
            v=v, materials=len(mat_hashes), textures=len(tex_hashes), shared_added=len(extra),
            still_missing=len(need) - len(extra), pie_materials=len(pies), joints=L['nj'], cam=cam.hex(),
            pip_node=model[U32(model, 0x34) + 4:U32(model, 0x34) + 8].hex()))
    return files, report


# ---------------------------------------------------------------- extra costumes for characters both games have
def clip_lists(c):
    """[(kind, start_entry, count, padded_len)] for the 8 channel lists at 0x60:
    const R,T,S,User then anim R,T,S,User; const R padded to a multiple of 8, the rest to 4
    (fits all 1938 QW character clips)."""
    counts = [U16(c, 0x16 + 2 * i) for i in range(8)]
    out, at = [], 0
    for kind, n in zip(('cR', 'cT', 'cS', 'cU', 'aR', 'aT', 'aS', 'aU'), counts):
        m = 8 if kind == 'cR' else 4
        ln = (n + m - 1) // m * m
        out.append((kind, at, n, ln))
        at += ln
    return out


def shift_body_clip(c, nj):
    """QW clip for an nj-joint skeleton -> same clip for the Music Quiz skeleton (extra root joint at 0).
    Joint lists (R/T/S) shift by one, padding nj -> nj+1; user-channel lists are left alone."""
    assert U16(c, 0xE) == nj
    out = bytearray(c)
    out[0xE:0x10] = struct.pack('>H', nj + 1)
    ms, mo = U32(c, 0x28), U32(c, 0x30)
    if ms:   # weight bytes: one per joint, then one per user channel, padded to 16. New root weight = 0 (as UMQ)
        assert c[mo + ms - 1] == 0, 'weight table has no spare padding byte'
        out[mo:mo + ms] = b'\0' + c[mo:mo + ms - 1]
    for kind, at, n, ln in clip_lists(c):
        if kind[1] == 'U':
            continue
        for i in range(ln):
            o = 0x60 + 2 * (at + i)
            v = U16(c, o)
            assert v < nj if i < n else v == nj, (kind, i, v, nj)
            struct.pack_into('>H', out, o, v + 1)
    return bytes(out)


def build_umq_costume(q, u, char, cap, umq_v, qw_v, new_v, shared=None):
    """Music Quiz costume umq_v of a character QW also has, installed as costume new_v.
    Animations = QW's own costume qw_v clips (incl. bomb), shifted to the Music Quiz skeleton."""
    rd = lambda z, n: z.read(n)
    src = lambda ext: ROOT % (char, cap, umq_v, ext)
    dst = lambda ext: ROOT % (char, cap, new_v, ext)
    if shared is None:
        shared = dict(ete_rows(rd(u, SHARED_ETE)))
    pre = 'BZ3_' if char == '80SGIRL' else 'BZ9_'
    old_alt = '' if umq_v == 1 else '_ALT%02d' % (umq_v - 1)
    new_alt = '_ALT%02d' % (new_v - 1)
    ren = {h('MUM_%s%s_PIESPLAT_%s' % (char, old_alt, p)): h('%s%s%s_PIESPLAT_%s' % (pre, char, new_alt, p))
           for p in ('FACE', 'CHEST')}
    model, cam = emo_convert.convert(rd(u, src('emo')), rd(q, ROOT % ('KNIGHT', 'Knight', 1, 'emo')))
    emo_convert.check_qw(model)
    model = rename_model_materials(model, ren)
    mats, mat_hashes = ema(rd(u, src('ema')), ren)
    own = [hh for hh, _ in ete_rows(rd(u, src('ete')))]
    need = texture_refs(mats) - set(own)
    extra = [(hh, shared[hh]) for hh in sorted(need) if hh in shared]
    tex, tex_hashes = ete(rd(u, src('ete')), extra)
    # skeleton check: Music Quiz = QW skeleton with one extra root joint
    Lq = emo_convert.qw_layout(rd(q, ROOT % (char, cap, qw_v, 'emo')))
    Lu = emo_convert.qw_layout(model)
    qd = rd(q, ROOT % (char, cap, qw_v, 'emo'))
    names = lambda d, L_: [U32(d, L_['es'] + U32(d, L_['es'] + 4) + 4 * i) for i in range(L_['nj'])]
    qn, un = names(qd, Lq), names(model, Lu)
    assert un[1:] == qn, 'skeletons differ beyond the extra root joint'
    nj = Lq['nj']
    entries = ean_entries(rd(q, ROOT % (char, cap, qw_v, 'ean')))
    shifted = 0
    for e in entries:
        if U16(e['clip'], 0xE) == nj and not e['sec']:
            e['clip'] = shift_body_clip(e['clip'], nj)
            shifted += 1
    anims = ean_write(entries)
    check_ean(anims)
    L = emo_convert.qw_layout(model)
    need_mats = {U32(model, L['mats'] + 8 * i + 4) for i in range(L['nmat'])}
    assert need_mats <= set(mat_hashes)
    esc_tmpl = rd(q, ROOT % ('YOGI', 'Yogi', 1, 'esc'))
    assert cam == rd(q, ROOT % (char, cap, qw_v, 'esc'))[0x24:0x28], 'PIP camera differs from QW costume'
    files = [(dst('emo'), model), (dst('ete'), tex), (dst('ema'), mats), (dst('esh'), rd(u, src('esh'))),
             (dst('ean'), anims), (dst('esc'), esc_tmpl[:0x24] + cam + esc_tmpl[0x28:])]
    report = dict(textures=len(tex_hashes), shared_added=len(extra), still_missing=len(need) - len(extra),
                  clips=len(entries), shifted=shifted, pie_materials=sum(1 for x in ren.values() if x in need_mats))
    return files, report
