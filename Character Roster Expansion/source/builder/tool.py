"""Builds the characters from the player's own games and puts them in / takes them out of the prepared game.
Run by Question Studio (Mods > Configure). No game data comes with the mod.

  tool.py build --runtime DIR --data DIR --tools DIR --source umq=PATH --source qtv_eu=PATH --source qtv_us=PATH
  tool.py on|off --runtime DIR --data DIR

Prints JSON lines: {"progress", "text"} ... then {"done": true, "message"} or {"error"}.
In --data: files.pak (the built files, made from the player's games), state.json and originals/ (what was changed in
the game and how to put it back), build.log."""
import argparse, hashlib, json, os, shutil, struct, subprocess, sys, time, zipfile, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
DISCS = [('umq', 'Buzz! The Ultimate Music Quiz (Europe)', 'BCES00831', ['GLOBAL.PAK', 'GLOBALSCRIPTS.PAK', 'CHRSND46.PAK']),
         ('qtv_eu', 'Buzz! Quiz TV (Europe)', 'BCES00303', ['GLOBAL.PAK', 'GBRSCRIPTS.PAK'] +
          ['CHRSND%02d.PAK' % n for n in (2, 3, 5, 8, 12, 13, 18, 25, 35)]),
         ('qtv_us', 'Buzz! Quiz TV (USA)', 'BCUS98145', ['GLOBAL.PAK'])]
GAME = 'PS3_GAME/USRDIR/GAME/'
TITLE = 'BCES00647'
GLOBAL = 'disc/' + GAME + 'GLOBAL.PAK'
PATCHED = 'dev_hdd0/game/%s/USRDIR/Patched/GLOBALSCRIPTS.SDAT.dec' % TITLE
QUIET = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


class Stop(Exception):
    pass


def say(**o):
    print(json.dumps(o), flush=True)


def progress(n, text):
    say(progress=n, text=text)


# ---------------------------------------------------------------- checks
def sfo_title(d):
    if not d or d[:4] != b'\0PSF':
        return None
    keys, data, n = struct.unpack_from('<III', d, 8)
    for i in range(n):
        k, _, size, _, off = struct.unpack_from('<HHIII', d, 20 + 16 * i)
        if d[keys + k:].split(b'\0', 1)[0] == b'TITLE_ID':
            return d[data + off:data + off + size].split(b'\0')[0].decode('ascii', 'replace').strip()


def folder_title(root):
    p = os.path.join(root, 'PS3_GAME', 'PARAM.SFO')
    return sfo_title(open(p, 'rb').read()) if os.path.isfile(p) else None


def source(path, label, tid, names, temp):
    """-> a folder with the game's files; an .iso's needed files are copied to temp first."""
    if not path:
        raise Stop('Choose the folder of %s.' % label)
    wrong = '%s is not %s: it needs title ID %s, this is %s.'
    if os.path.isfile(path):
        import iso
        try:
            i = iso.Iso(path)
            have = sfo_title(i.read('PS3_GAME/PARAM.SFO'))
            if have != tid:
                raise Stop(wrong % (path, label, tid, have or 'not a PS3 game image'))
            for f in names:
                if not i.copy(GAME + f, os.path.join(temp, GAME, f)):
                    raise Stop('%s has no %s.' % (path, f))
        except (ValueError, struct.error) as e:
            raise Stop('%s cannot be read: %s.' % (path, e))
        return temp
    if os.path.basename(os.path.normpath(path)).upper() == 'PS3_GAME':
        path = os.path.dirname(os.path.normpath(path))
    have = folder_title(path)
    if have != tid:
        raise Stop(wrong % (path, label, tid, have or 'not a folder that contains PS3_GAME'))
    for f in names:
        if not os.path.isfile(os.path.join(path, GAME, f)):
            raise Stop('%s has no %s.' % (path, f))
    return path


def game_ready(runtime):
    if folder_title(os.path.join(runtime, 'disc')) != TITLE:
        raise Stop('This runtime folder has no prepared Buzz! Quiz World (%s).' % TITLE)
    if not os.path.isfile(os.path.join(runtime, PATCHED)):
        raise Stop('Start Buzz! Quiz World once and close it (it unpacks its update files), then try again.')
    if os.name == 'nt':
        out = subprocess.run(['tasklist', '/fi', 'IMAGENAME eq BuzzQuizWorldRecomp.exe', '/nh'], capture_output=True,
                             creationflags=QUIET).stdout
        if b'BuzzQuizWorldRecomp' in out:
            raise Stop('Close Buzz! Quiz World first.')


# ---------------------------------------------------------------- in and out of the game's archives
# New files are only ever added after the last byte of an archive's content, so putting back its saved ending
# (its list of files) gives the exact original.
def load_state(data):
    p = os.path.join(data, 'state.json')
    return json.load(open(p, encoding='utf-8')) if os.path.isfile(p) else {}


def save_state(data, s):
    p = os.path.join(data, 'state.json')
    with open(p + '.new', 'w', encoding='utf-8') as f:
        json.dump(s, f, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(p + '.new', p)


def ending(path):
    """(where the archive's list of files starts, those last bytes)"""
    with zipfile.ZipFile(path) as z:
        at = z.start_dir
    with open(path, 'rb') as f:
        f.seek(at)
        return at, f.read()


sha = lambda b: hashlib.sha1(b).hexdigest()


def take_out(runtime, data):
    s = load_state(data)
    if not s.get('archives'):
        return False
    game_ready(runtime)
    plan = []
    for rel, a in s['archives'].items():
        p = os.path.join(runtime, rel)
        if not os.path.isfile(p):
            continue
        if a.get('created'):
            if s['status'] == 'on' and sha(ending(p)[1]) != a['after']:
                continue                                # not ours any more
            plan.append((p, None, None))
            continue
        tail = open(os.path.join(data, 'originals', a['tail']), 'rb').read()
        if s['status'] == 'on':                         # finished install: is it still what we made?
            at, now = ending(p)
            if at == a['at'] and now == tail:
                continue                                # already the original (the game was prepared again)
            if sha(now) != a['after']:
                raise Stop('%s was changed by something else after this mod, so it was left alone. Take that change '
                           'out first, or prepare the game again with BuzzSetup.' % rel)
        elif os.path.getsize(p) < a['at']:
            continue                                    # replaced by a newly prepared game
        plan.append((p, a['at'], tail))
    s['status'] = 'changing'
    save_state(data, s)
    for i, (p, at, tail) in enumerate(plan):
        progress(100 * i // len(plan), 'Putting back the original files...')
        if tail is None:
            os.remove(p)
            continue
        with open(p, 'r+b') as f:
            f.seek(at)
            f.write(tail)
            f.truncate()
    save_state(data, {})
    shutil.rmtree(os.path.join(data, 'originals'), ignore_errors=True)
    return True


def put_in(runtime, data, first=0):
    pak = os.path.join(data, 'files.pak')
    if not os.path.isfile(pak):
        raise Stop('Press Configure and build the characters first.')
    if load_state(data).get('status') == 'on':
        return
    take_out(runtime, data)
    game_ready(runtime)
    import zipedit
    with zipfile.ZipFile(pak) as z:
        index = json.loads(z.read('index.json'))
        groups = {}
        for n, (a, e) in enumerate(index['files']):
            groups.setdefault(a, []).append((n, e))
        need = 2 * sum(i.file_size for i in z.infolist())
        if shutil.disk_usage(runtime).free < need // 2 + 200_000_000:
            raise Stop('Not enough free disk space.')
        for rel, was in index['base'].items():
            p = os.path.join(runtime, rel)
            if was is None:
                if os.path.exists(p):
                    raise Stop('%s already exists: another character mod is installed. Take it out first.' % rel)
            elif not os.path.isfile(p) or sha(ending(p)[1]) != was:
                raise Stop('%s has changed since the characters were built. Turn other mods that change it off, then '
                           'build again.' % rel)
        os.makedirs(os.path.join(data, 'originals'), exist_ok=True)
        s = {'status': 'changing', 'archives': {}}
        for i, (rel, was) in enumerate(index['base'].items()):
            if was is None:
                s['archives'][rel] = {'created': True}
                continue
            at, tail = ending(os.path.join(runtime, rel))
            with open(os.path.join(data, 'originals', '%d.bin' % i), 'wb') as f:
                f.write(tail)
                f.flush()
                os.fsync(f.fileno())
            s['archives'][rel] = {'at': at, 'tail': '%d.bin' % i}
        save_state(data, s)
        for i, (rel, was) in enumerate(index['base'].items()):
            progress(first + (99 - first) * i // len(index['base']), 'Installing in the game...')
            p = os.path.join(runtime, rel)
            if was is None:
                zipfile.ZipFile(p, 'w').close()
            zipedit.put(p, [(e, z.read(str(n))) for n, e in groups[rel]])
            s['archives'][rel]['after'] = sha(ending(p)[1])
        s['status'] = 'on'
        save_state(data, s)


# ---------------------------------------------------------------- build
def stage(name, log):
    with open(log, 'a', encoding='utf-8') as f:
        if subprocess.run([sys.executable, os.path.join(HERE, 'stage.py'), name], cwd=HERE, stdout=f, stderr=f,
                          creationflags=QUIET).returncode:
            raise Stop('Converting the characters failed (step %s). Details are in %s' % (name, log))


def convert(o):
    """Runs in its own process, so that no work file is still open when the work folder is removed."""
    import contextlib
    import verify, paths
    log = os.path.join(o.data, 'build.log')
    want, tested = verify.load()
    with open(log, 'a', encoding='utf-8') as f:
        for d, label, _, names in DISCS:
            for n in names:
                root = os.environ['ROSTER_' + d.upper()]
                if verify.listing(zipfile.ZipFile(os.path.join(root, GAME, n))) != tested[d, n]:
                    f.write('Not the edition this was tested with: %s %s\n' % (label, n))
    inst = os.path.join(paths.WORK, 'game/runtime', GLOBAL)
    os.makedirs(os.path.dirname(inst))
    shutil.copyfile(paths.BASE + GLOBAL, inst)
    progress(12, 'Building the Music Quiz characters...'); stage('umq', log)
    progress(28, 'Building the Quiz TV characters...'); stage('tv', log)
    progress(62, 'Building the round animations...'); stage('late', log)
    progress(80, 'Building voices, names and scripts...')
    with open(log, 'a', encoding='utf-8') as f, contextlib.redirect_stdout(f):
        import text
    files = dict(text.res)
    a, b = zipfile.ZipFile(paths.BASE + GLOBAL), zipfile.ZipFile(inst)
    old = {i.filename: (i.CRC, i.file_size) for i in a.infolist()}
    for i in b.infolist():
        if old.get(i.filename) != (i.CRC, i.file_size):
            files[GLOBAL, i.filename] = b.read(i.filename)
    progress(88, 'Checking every file...')
    bad = sorted(k for k in set(files) | set(want)
                 if k not in files or k not in want or verify.fingerprint(k[1], files[k]) != want[k])
    if bad:
        with open(log, 'a', encoding='utf-8') as f:
            f.writelines('different: %s %s\n' % k for k in bad)
        raise Stop('%d of %d files did not come out right, so nothing was installed. Usual reasons: another mod changed '
                   'the game files, or a different edition of a disc. Details are in %s' % (len(bad), len(want), log))
    progress(91, 'Saving...')
    keys = sorted(files)
    base = {}
    for rel in dict.fromkeys(k[0] for k in keys):
        p = os.path.join(paths.BASE, rel)
        base[rel] = sha(ending(p)[1]) if os.path.isfile(p) else None
    pak = os.path.join(o.data, 'files.pak')
    with zipfile.ZipFile(pak + '.new', 'w', zipfile.ZIP_STORED) as z:
        z.writestr('index.json', json.dumps({'files': keys, 'base': base}))
        for n, k in enumerate(keys):
            z.writestr(str(n), files[k])
    os.replace(pak + '.new', pak)
    say(built=len(keys))


def build(o):
    t0 = time.time()
    game_ready(o.runtime)
    if not os.path.isfile(os.path.join(o.tools, 'buzzpack.py')):
        raise Stop('%s is missing. Use the Question Studio of a complete BuzzPrepare folder.' % os.path.join(o.tools, 'buzzpack.py'))
    work = os.path.join(o.data, 'work')
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    open(os.path.join(o.data, 'build.log'), 'w').close()
    try:
        if shutil.disk_usage(work).free < os.path.getsize(os.path.join(o.runtime, GLOBAL)) + 2_500_000_000:
            raise Stop('Not enough free disk space: about 4 GB are needed.')
        progress(8, 'Checking your games...')
        given = dict(s.split('=', 1) for s in o.source)
        found = {d: source(given.get(d), label, tid, names, os.path.join(work, 'iso', d)) for d, label, tid, names in DISCS}
        take_out(o.runtime, o.data)
        env = dict(os.environ, ROSTER_WORK=os.path.join(work, 'build'), ROSTER_BASE=os.path.abspath(o.runtime),
                   ROSTER_TOOLS=os.path.abspath(o.tools), **{'ROSTER_' + d.upper(): os.path.abspath(p) for d, p in found.items()})
        count = 0
        p = subprocess.Popen([sys.executable, os.path.abspath(__file__), 'convert', '--runtime', o.runtime, '--data', o.data],
                             env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=QUIET, text=True, encoding='utf-8')
        for line in p.stdout:
            m = json.loads(line)
            if 'error' in m:
                raise Stop(m['error'])
            count = m.get('built', count)
            if 'progress' in m:
                say(**m)
        err = p.stderr.read()
        if p.wait() or not count:
            open(os.path.join(o.data, 'build.log'), 'a', encoding='utf-8').write(err)
            raise Stop('The build stopped. Details are in %s' % os.path.join(o.data, 'build.log'))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if not o.keep_off:
        put_in(o.runtime, o.data, 93)
    return '%d files built from your games and checked (%d seconds). %s' % (
        count, time.time() - t0, 'Turn the mod on to play with them.' if o.keep_off else 'Start the game to play with the new characters.')


def main():
    p = argparse.ArgumentParser()
    p.add_argument('action', choices=['build', 'on', 'off', 'convert'])
    p.add_argument('--runtime', required=True)
    p.add_argument('--data', required=True)
    p.add_argument('--tools', default='')
    p.add_argument('--source', action='append', default=[])
    p.add_argument('--keep-off', action='store_true', help='build without installing')
    o = p.parse_args()
    try:
        if o.action == 'convert':
            return convert(o)
        if o.action == 'build':
            message = build(o)
        elif o.action == 'on':
            put_in(o.runtime, o.data)
            message = 'The characters are in the game.'
        else:
            take_out(o.runtime, o.data)
            message = 'The original game files are back.'
        say(done=True, message=message)
    except Stop as e:
        say(error=str(e))
        sys.exit(1)
    except OSError as e:
        say(error='%s (is the game open, or the disk full?)' % e)
        sys.exit(1)


if __name__ == '__main__':
    main()
