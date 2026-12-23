"""Resolve .ean clip hashes to names. import-able: resolve(pak, char) -> {hash: name}"""
import re, struct, zipfile, zlib, os
S = os.path.dirname(os.path.abspath(__file__))
CHARS = ['80SGIRL','CHEERY','GRAN','KNIGHT','MIME','MONSTER','NURSE','OVERLORD','QUIZMAN','VILLAIN','WRESTLER','YOGI','VAMPIRE','BALLERINA','GENERAL','RAZOR','ROBOTSUIT']
def h(s): return (~zlib.crc32(s.upper().encode())) & 0xffffffff
_cache = None
def suffixes():
    """Clip name endings, read from the script files on the player's own discs (Quiz World + Music Quiz)."""
    global _cache
    if _cache is None:
        from an_common import UMQ, CLEAN
        out = set()
        for p in (CLEAN, UMQ):
            z = zipfile.ZipFile(p.replace('GLOBAL.PAK', 'GLOBALSCRIPTS.PAK'))
            n = [x for x in z.namelist() if x.lower().endswith('quizsupportcode_contestants_edge.clu')][0]
            for w in re.findall(rb'[A-Za-z0-9_.]{5,}', z.read(n)):
                w = w.decode()
                if re.fullmatch(r'_[A-Z0-9_]+\.ANIM', w):
                    out.add(w)
                for c in CHARS:
                    m = re.fullmatch(r'[A-Z0-9]+_%s(_[A-Z0-9_]+\.ANIM)' % c, w)
                    if m:
                        out.add(m.group(1))
        out |= {s.replace('.ANIM', '_PAPERFACE.ANIM') for s in out}
        _cache = sorted(out)
    return _cache
def rows(b):
    ver = struct.unpack('>H', b[0:2])[0]; ver = b[2]  # 0x02 QW, 0x04 UMQ
    n = struct.unpack('>H', b[4:6])[0]
    hoff = 0xC if b[2] == 2 else 0x4
    return [struct.unpack('>I', b[0x10 + i * 0x30 + hoff:0x14 + i * 0x30 + hoff])[0] for i in range(n)]
def resolve(b, char):
    sx = suffixes(); table = {}
    for pre in ('BZ3_', 'BZ9_', 'MUM_', ''):
        for s in sx: table.setdefault(h(pre + char + s), pre + char + s)
    return [(x, table.get(x)) for x in rows(b)]
