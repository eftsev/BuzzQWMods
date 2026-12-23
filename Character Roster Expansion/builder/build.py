"""Builds the Character Roster Expansion from the player's own games and writes recipe.bmm for the Buzz Mod Manager.

No game data comes with the mod: everything in recipe.bmm is made here from the player's discs. Don't share the
recipe.bmm this makes, it contains data from those games.

  build.py [--umq DIR --qtv-eu DIR --qtv-us DIR] [--game BuzzPrepare/game/runtime] [--tools DIR] [--out FILE] [--keep]
"""
import argparse, json, os, shutil, struct, subprocess, sys, time, zipfile, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
MOD = os.path.dirname(HERE)
PREPARE = os.path.dirname(os.path.dirname(MOD))         # BuzzPrepare\addons\Character Roster Expansion
DISCS = [('umq', 'Buzz! The Ultimate Music Quiz (Europe)', 'BCES00831', ['GLOBAL.PAK', 'GLOBALSCRIPTS.PAK', 'CHRSND46.PAK']),
         ('qtv_eu', 'Buzz! Quiz TV (Europe)', 'BCES00303', ['GLOBAL.PAK', 'GBRSCRIPTS.PAK'] +
          ['CHRSND%02d.PAK' % n for n in (2, 3, 5, 8, 12, 13, 18, 25, 35)]),
         ('qtv_us', 'Buzz! Quiz TV (USA)', 'BCUS98145', ['GLOBAL.PAK'])]
GAME = 'PS3_GAME/USRDIR/GAME/'
TITLE = 'BCES00647'


class Stop(Exception):
    pass


def title_id(root):
    p = os.path.join(root, 'PS3_GAME', 'PARAM.SFO')
    if not os.path.isfile(p):
        return None
    d = open(p, 'rb').read()
    keys, data, n = struct.unpack_from('<III', d, 8)
    for i in range(n):
        k, _, size, _, off = struct.unpack_from('<HHIII', d, 20 + 16 * i)
        if d[keys + k:].split(b'\0', 1)[0] == b'TITLE_ID':
            return d[data + off:data + off + size].split(b'\0')[0].decode('ascii', 'replace').strip()


def ask(label):
    print('Choose the folder of %s (the one that contains PS3_GAME).' % label, flush=True)
    try:
        import tkinter
        from tkinter import filedialog
        t = tkinter.Tk()
        t.withdraw()
        t.attributes('-topmost', True)
        p = filedialog.askdirectory(title=label + ': the folder that contains PS3_GAME')
        t.destroy()
        return p
    except Exception:
        return input('Folder: ').strip().strip('"')


def disc_folder(given, label, tid, files):
    root = given or ask(label)
    if not root:
        raise Stop('No folder chosen for %s.' % label)
    root = os.path.abspath(root)
    if os.path.basename(root).upper() == 'PS3_GAME':
        root = os.path.dirname(root)
    have = title_id(root)
    if have != tid:
        raise Stop('%s\nis not %s: it needs title ID %s, this is %s.' % (root, label, tid, have or 'not a game folder'))
    for f in files:
        if not os.path.isfile(os.path.join(root, GAME, f)):
            raise Stop('%s has no %s.' % (label, f))
    return root


def stage(*args):
    log = os.path.join(MOD, 'build-recipe.log')
    with open(log, 'a', encoding='utf-8') as f:
        rc = subprocess.run([sys.executable, os.path.join(HERE, 'stage.py'), *args], cwd=HERE, stdout=f, stderr=f).returncode
    if rc:
        raise Stop('Converting the graphics failed (step %s). Details: %s' % (args[0], log))


def write_recipe(out, files, discs):
    """files: {(archive, entry): bytes}. Voices already on the discs are copied from there by the Mod Manager."""
    import hashlib
    sha = lambda d: hashlib.sha1(d).hexdigest()
    on_disc = {}
    for d, _, _, names in DISCS:
        for f in names:
            if f.startswith('CHRSND'):
                for i in zipfile.ZipFile(os.path.join(discs[d], GAME, f)).infolist():
                    on_disc.setdefault((i.CRC, i.file_size), (d, GAME + f, i.filename))
    sources, index, archives, entries, ops, blobs, place = [], {}, [], [], bytearray(), [], {}
    runtime = os.environ['ROSTER_BASE']
    at = 0
    for (a, n), data in sorted(files.items()):
        rel = a.replace(TITLE, '{title}')
        if rel not in place:
            place[rel] = len(archives)
            archives.append({'path': rel, 'create': not os.path.exists(os.path.join(runtime, a))})
        src = on_disc.get((zlib.crc32(data), len(data))) if 'CHRSND' in a and data else None
        lit = b''
        if src:
            if src not in index:
                index[src] = len(sources)
                sources.append({'source': src[0], 'archive': src[1], 'entry': src[2], 'size': len(data), 'sha1': sha(data)})
            ops += struct.pack('<B3xIII', 1, index[src], 0, len(data))
        else:
            ops += struct.pack('<B3xIII', 2, 0, 0, len(data))
            lit = struct.pack('>I', len(data)) + zlib.compress(data, 1)
        entries.append({'archive': place[rel], 'name': n, 'size': len(data), 'sha1': sha(data),
                        'ops': [len(entries), 1], 'lit': [at, len(lit)]})
        blobs.append(lit)
        at += len(lit)
    head = json.dumps({'format': 1, 'title': TITLE, 'sources': sources, 'archives': archives, 'entries': entries},
                      separators=(',', ':')).encode()
    with open(out + '.new', 'wb') as f:
        f.write(b'BZMODRC1' + struct.pack('<I', len(head)) + head + struct.pack('<I', len(entries)) + ops)
        for b in blobs:
            f.write(b)
    os.replace(out + '.new', out)


def main():
    p = argparse.ArgumentParser()
    for d, _, _, _ in DISCS:
        p.add_argument('--' + d.replace('_', '-'))
    p.add_argument('--game', default=os.path.join(PREPARE, 'game', 'runtime'))
    p.add_argument('--tools', default=os.path.join(PREPARE, 'build-files', 'tools', 'questions'))
    p.add_argument('--out', default=os.path.join(MOD, 'recipe.bmm'))
    p.add_argument('--work', default=os.path.join(MOD, 'work'))
    p.add_argument('--keep', action='store_true', help='keep the work folder')
    p.add_argument('--inner', action='store_true', help=argparse.SUPPRESS)
    o = p.parse_args()
    t0 = time.time()
    if title_id(os.path.join(o.game, 'disc')) != TITLE:
        raise Stop('No prepared Buzz! Quiz World (%s) in %s.\nThis folder belongs in BuzzPrepare\\addons\\.' % (TITLE, o.game))
    patched = os.path.join(o.game, 'dev_hdd0/game', TITLE, 'USRDIR/Patched/GLOBALSCRIPTS.SDAT.dec')
    if not os.path.isfile(patched):
        raise Stop('Start Buzz! Quiz World once and close it (it unpacks its update files), then try again.')
    if not os.path.isfile(os.path.join(o.tools, 'buzzpack.py')):
        raise Stop('buzzpack.py is missing from %s.' % o.tools)
    if os.path.isfile(os.path.join(MOD, 'applied.json')):
        raise Stop('Turn the mod off in the Mod Manager first.')
    discs = {d: disc_folder(getattr(o, d), label, tid, names) for d, label, tid, names in DISCS}
    if os.path.exists(o.work):
        if not os.path.isfile(os.path.join(o.work, 'roster-work.txt')):
            raise Stop('%s already exists and was not made by this tool.' % o.work)
        shutil.rmtree(o.work)
    size = os.path.getsize(os.path.join(o.game, 'disc', GAME, 'GLOBAL.PAK'))
    os.makedirs(o.work)
    open(os.path.join(o.work, 'roster-work.txt'), 'w').write('Temporary files of the Character Roster Expansion builder.\n')
    if shutil.disk_usage(o.work).free < size + 2_500_000_000:
        raise Stop('Not enough free disk space: %.1f GB needed.' % ((size + 2.5e9) / 1e9))
    os.environ.update(ROSTER_WORK=o.work, ROSTER_BASE=os.path.abspath(o.game), ROSTER_TOOLS=os.path.abspath(o.tools),
                      ROSTER_UMQ=discs['umq'], ROSTER_QTV_EU=discs['qtv_eu'], ROSTER_QTV_US=discs['qtv_us'])
    sys.path.insert(0, HERE)
    import verify
    want, tested = verify.load()
    other = [label + ' ' + f for d, label, _, names in DISCS for f in names
             if verify.listing(zipfile.ZipFile(os.path.join(discs[d], GAME, f))) != tested[d, f]]
    if other:
        print('Note: these files differ from the discs this was tested with:\n  ' + '\n  '.join(other), flush=True)
    import paths
    inst = paths.WORK + 'game/runtime/' + paths.G + 'GLOBAL.PAK'
    os.makedirs(os.path.dirname(inst))
    base = paths.BASE + paths.G + 'GLOBAL.PAK'
    shutil.copyfile(base, inst)
    open(os.path.join(MOD, 'build-recipe.log'), 'w').close()
    print('This takes a few minutes.')
    print('1/4 Music Quiz characters', flush=True); stage('umq')
    print('2/4 Quiz TV characters', flush=True); stage('tv')
    print('3/4 Round animations', flush=True); stage('late')
    print('4/4 Voices, names and scripts', flush=True)
    import text
    files = dict(text.res)
    a, b = zipfile.ZipFile(base), zipfile.ZipFile(inst)
    old = {i.filename: (i.CRC, i.file_size) for i in a.infolist()}
    for i in b.infolist():
        if old.get(i.filename) != (i.CRC, i.file_size):
            files[paths.G + 'GLOBAL.PAK', i.filename] = b.read(i.filename)
    print('Checking %d files against the tested version' % len(files), flush=True)
    bad = [k for k in set(files) | set(want) if k not in files or k not in want or verify.fingerprint(k[1], files[k]) != want[k]]
    if bad:
        for k in sorted(bad)[:20]:
            print('  different:', *k)
        raise Stop('%d of %d files are not the tested ones, so nothing was made. Usual reasons: another mod is on '
                   '(turn them all off), or a different edition of a disc.' % (len(bad), len(want)))
    write_recipe(o.out, files, discs)
    a.close(); b.close()
    print('All %d files are right. Wrote %s (%.0f s).' % (len(files), o.out, time.time() - t0))
    print('It contains data from your own games: do not share it.')


if __name__ == '__main__':
    if '--inner' not in sys.argv:           # the work is done in a second process, so no file is open when cleaning up
        rc = subprocess.run([sys.executable, os.path.abspath(__file__), *sys.argv[1:], '--inner']).returncode
        work = sys.argv[sys.argv.index('--work') + 1] if '--work' in sys.argv else os.path.join(MOD, 'work')
        if '--keep' not in sys.argv and os.path.isfile(os.path.join(work, 'roster-work.txt')):
            shutil.rmtree(work, ignore_errors=True)
        sys.exit(rc)
    try:
        main()
    except Stop as e:
        print('\nSTOPPED: %s' % e)
        sys.exit(1)
