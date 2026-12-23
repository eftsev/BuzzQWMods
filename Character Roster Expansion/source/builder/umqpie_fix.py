"""Music Quiz characters' cream-pie materials -> Quiz World's (80sGirl1) pie material: no white diffuse/spec
textures, QW cream params. Kept per model: +4 material id, +0x264 normal map (own UV layout), param record tags."""
import os, sys, struct, zipfile, shutil
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tvmat, tvmat2, zipedit
from tvcommon import U32
import paths
ROOT = paths.WORK.rstrip('/')
pak = os.path.join(ROOT, 'game/runtime/disc/PS3_GAME/USRDIR/GAME/GLOBAL.PAK')
PIE = (0xfe3ee897, 0x707238a6)
KEEP = (0x4, 0x264)
UMQ = {c + str(v) for c in ('vampire', 'ballerina', 'general', 'razor', 'robotsuit') for v in (1, 2, 3)} | {'nurse4'}                       # id, normal map

def entries(z):
    tmpl_path = [n for n in z.namelist() if n.lower().endswith('bz3_80sgirl/80sgirl1.ema')][0]
    tmpl = {U32(b, 0xC): b for _, b in tvmat.qw_mats(tvmat2.unz(z.read(tmpl_path)))}
    out = []
    for nm in z.namelist():
        if not (nm.endswith('.ema') and 'CONTESTANTS' in nm):
            continue
        base = nm.split('/')[-1][:-4].lower()
        if base not in UMQ:
            continue
        raw = z.read(nm)
        d, n = bytearray(raw), 0
        for off, b in tvmat.qw_mats(raw):
            name = U32(b, 0xC)
            if name not in PIE or b == tmpl[name]:
                continue
            assert bytes(d[off:off + len(b)]) == bytes(b) and len(b) == len(tmpl[name]), nm
            new = bytearray(tmpl[name])
            for k in KEEP:
                new[k:k + 4] = b[k:k + 4]
            for o in range(0, len(new) - 3, 4):              # param record tags xxxx9400 stay the model's own
                if U32(tmpl[name], o) & 0xFFFF == 0x9400 and U32(b, o) & 0xFFFF == 0x9400:
                    new[o:o + 4] = b[o:o + 4]
            d[off:off + len(b)] = new
            n += 1
        if n:
            out.append((nm, bytes(d), n))
    return out

if __name__ == '__main__':
    z = zipfile.ZipFile(pak); ents = entries(z); z.close()
    for nm, _, n in ents:
        print(nm.split('/')[-1], n)
    if sys.argv[1:] == ['install']:
        bk = os.path.join(ROOT, 'Backups', 'before-umqpie-2026-12-11')
        if not os.path.isdir(bk):
            os.makedirs(bk); shutil.copy2(pak, bk)
        zipedit.put(pak, [(nm, b) for nm, b, _ in ents])
        z = zipfile.ZipFile(pak)
        assert all(z.read(nm) == b for nm, b, _ in ents)
        print('installed', len(ents), 'files; zip test', z.testzip())
