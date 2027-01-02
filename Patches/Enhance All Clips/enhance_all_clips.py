"""Enhance All Clips (Studio Patches Manager patch "enhance-all-clips").

Question Studio runs this script (patch.json "studioTool"):
    enhance_all_clips.py --list --root <BuzzPrepare folder>
        prints {"items": [...]}: Studio's recent packs, with how many generated clips each has to enhance
    enhance_all_clips.py --run --root <BuzzPrepare folder> --items id,id,...
        prints JSON lines {"progress": 0-100, "text": ...}, then {"done": true, ...} or {"error": ...}

For every question of the chosen packs whose speech is a generated clip (any audio that is not a
game .rsf), it makes the enhanced clip and points the question at it:
    1. Resemble Enhance (AI speech enhancer: rebuilds the treble above 12 kHz that the TTS can't make)
    2. match EQ toward the retail host's average tone (cuts the 4-10 kHz fizz)
    3. +3 dB high shelf from 6 kHz
    4. same loudness as the original clip, peaks limited to the retail ceiling (-1.9 dBFS)
    5. encoded to ATRAC3 with HandyLemons' VLC encoder (buzz_atrac3.py, much cleaner than the
       pack builder's encoder), saved as <clip>.enhanced.rsf next to the original
Studio copies .rsf speech into the pack unchanged, so the game plays exactly this encode.
Native clips (.rsf, .wem) and clips already enhanced (.rsf) are not enhanced.

"Even out loudness" (first row of the list, on by default): the game's own host clips decode at
about -19 LUFS, generated clips at about -13.5, and the game's clips sound quieter still than the
numbers say (relaxed, roomy recording vs a bright, dry TTS voice). With it ticked:
    - clips we made (enhanced in this run or before) go to TARGET_LUFS (--target): new ones are
      made at it, older .enhanced.rsf are changed losslessly by shifting the ATRAC3 scale factors in
      whole 2 dB steps (atrac3_level.py) into <clip>.enhanced.lvl.rsf
    - the game's own host clips get the "closer" treatment picked by ear (2026-12-21): less boom
      (-3 dB under 220 Hz), presence (+4 dB at 3 kHz), firmer compression, then GAME_TARGET_LUFS
      (--game-target), re-encoded with buzz_atrac3 into <clip>.closer.rsf. An existing .closer.rsf
      newer than its source is reused (delete it to remake it).
    Every result is made from the untouched source clip, so running again never stacks changes.
    - imported music (Studio's pack builder keeps a file's own loudness, up to 7 dB over the game's
      music) that is louder than the game's music is turned down to MUSIC_LUFS: .rsf losslessly into
      <clip>.music.rsf, other files into <clip>.music.wav. The game's own music and quiet clips stay.
.wem clips are left alone. The original files stay on disk; each pack's JSON is backed up once as
<pack>.buzz.json.before-enhance.bak.

The AI part runs in its own Python environment (PyTorch CPU + Resemble Enhance, about 2.5 GB) in
%LOCALAPPDATA%\\BuzzEnhanceClips. The first run creates it (needs internet, takes a while).
This script uses the standard library only.
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
WORKER = os.path.join(HERE, "enhance_worker.py")
NATIVE = (".rsf", ".wem")
ENHANCED_SUFFIX = ".enhanced.rsf"
LEVEL_SUFFIX = ".lvl.rsf"
CLOSER_SUFFIX = ".closer.rsf"
MUSIC_SUFFIX = ".music.rsf"
MUSIC_WAV_SUFFIX = ".music.wav"
LEVEL_ID = "even-out-loudness"   # option rows of the list
REDO_ID = "enhance-again"
SOURCE_EXTS = (".wav", ".flac", ".ogg", ".mp3", ".m4a", ".aac")
TARGET_LUFS = -18.0              # clips we made (generated ones come out of the TTS at about -13.5)
GAME_TARGET_LUFS = -12.5         # the game's own clips, after "closer": matched by ear to clips of ours at -16.5
MUSIC_LUFS = -12.8               # imported music clips: the median of the game's own 85 music clips
SECONDS_PER_CLIP = 16          # Resemble Enhance on CPU + encoder, roughly

TORCH = ["torch==2.5.1", "torchaudio==2.5.1"]
TORCH_INDEX = "https://download.pytorch.org/whl/cpu"
DEPS = ["numpy<2", "scipy", "av", "librosa", "soundfile", "omegaconf", "rich", "tqdm", "matplotlib", "pandas",
        "celluloid", "resampy", "tabulate", "huggingface_hub"]
PACKAGE = "resemble-enhance==0.0.1"
MODEL_REPO = "ResembleAI/resemble-enhance"


class Fail(Exception):
    pass


def emit(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def progress(pct, text):
    emit({"progress": int(max(0, min(100, pct))), "text": text})


# ------------------------------------------------------------------ packs
def recent_packs(project=""):
    """Question Studio's recent files (QSettings BuzzRecomp/QuestionStudio, recentFiles), the open pack first."""
    files = []
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\BuzzRecomp\QuestionStudio") as key:
            value, kind = winreg.QueryValueEx(key, "recentFiles")
            files = list(value) if isinstance(value, (list, tuple)) else str(value).split("\0")
    except (ImportError, OSError):
        pass
    out, seen = [], set()
    for f in [project] + files:
        f = os.path.normpath(f) if f else ""
        if f.lower().endswith(".buzz.json") and os.path.isfile(f) and f.lower() not in seen:
            seen.add(f.lower())
            out.append(f)
    return out


def pack_id(path):
    return hashlib.sha1(os.path.normcase(path).encode("utf-8")).hexdigest()[:12]


def load_pack(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def speech_slots(doc):
    """Yield (holder dict, key) for every speech reference of every question (all languages)."""
    for q in doc.get("questions", []):
        if isinstance(q, dict):
            if q.get("speech"):
                yield q, "speech"
            for t in (q.get("translations") or {}).values():
                if isinstance(t, dict) and t.get("speech"):
                    yield t, "speech"


def resolve(pack_path, ref):
    return os.path.normpath(ref if os.path.isabs(ref) else os.path.join(os.path.dirname(pack_path), ref))


def enhanced_ref(ref):
    stem, _ = os.path.splitext(ref)
    return stem + ENHANCED_SUFFIX


def level_source(ref):
    """The clip a (possibly already leveled) .rsf reference was made from."""
    for suffix in (LEVEL_SUFFIX, CLOSER_SUFFIX):
        if ref.lower().endswith(suffix):
            return ref[:-len(suffix)] + ".rsf"
    return ref


def is_game_clip(ref):
    return ".enhanced" not in level_source(ref).lower()


def level_ref(ref):
    return os.path.splitext(level_source(ref))[0] + (CLOSER_SUFFIX if is_game_clip(ref) else LEVEL_SUFFIX)


def level_jobs(pack_path, doc):
    """-> {source .rsf: {"dst", "mode"}} for every .rsf speech clip whose source exists."""
    jobs = {}
    for holder, key in speech_slots(doc):
        ref = str(holder[key])
        if ref.lower().endswith(".rsf"):
            src = resolve(pack_path, level_source(ref))
            if os.path.isfile(src):
                jobs[src] = {"dst": resolve(pack_path, level_ref(ref)),
                             "mode": "closer" if is_game_clip(ref) else "level"}
    return jobs


def music_slots(doc):
    for q in doc.get("questions", []):
        if isinstance(q, dict) and q.get("music"):
            yield q


def music_ref(ref):
    stem, ext = os.path.splitext(ref)
    return stem + (MUSIC_SUFFIX if ext.lower() == ".rsf" else MUSIC_WAV_SUFFIX)


def imported_music(path):
    """True for a music clip to even out: any audio file that isn't .rsf, or an .rsf the pack builder encoded
    (its header names the speakers; the game's own music has 0 there, and so do evened out clips)."""
    if not path.lower().endswith(".rsf"):
        return os.path.isfile(path) and not path.lower().endswith(MUSIC_WAV_SUFFIX)
    try:
        with open(path, "rb") as f:
            head = f.read(32)
    except OSError:
        return False
    return len(head) == 32 and head[:4] == bytes([6, 0, 2, 0]) and head[24:28] != bytes(4)


def music_jobs(pack_path, doc):
    """-> {source .rsf: {"dst", "mode"}} for every imported music clip that was not evened out yet."""
    jobs = {}
    for q in music_slots(doc):
        src = resolve(pack_path, str(q["music"]))
        if imported_music(src):
            jobs[src] = {"dst": music_ref(src), "mode": "music"}
    return jobs


def apply_music(pack_path, steps):
    """Point every question whose music clip was evened out at the new clip. Returns references changed."""
    doc = load_pack(pack_path)
    changed = 0
    for q in music_slots(doc):
        ref = str(q["music"])
        if steps.get(resolve(pack_path, ref)):
            q["music"] = music_ref(ref)
            changed += 1
    if changed:
        save_pack(pack_path, doc)
    return changed


def is_enhanced(ref):
    low = ref.lower()
    return ".enhanced." in low and low.endswith(".rsf")


def generated_source(pack_path, ref):
    """For an enhanced clip reference: (abs path, reference) of the generated clip it was made from, or None."""
    stem = ref[:ref.lower().rindex(".enhanced.")]
    for ext in SOURCE_EXTS:
        if os.path.isfile(resolve(pack_path, stem + ext)):
            return resolve(pack_path, stem + ext), stem + ext
    return None


def scan(pack_path, doc, redo=False):
    """-> (jobs {src: {"dst", "force"}}, already enhanced count, missing files count)
    redo: clips already enhanced are made again from their generated clip (new settings)."""
    jobs, done, missing = {}, set(), set()
    for holder, key in speech_slots(doc):
        ref = str(holder[key])
        low = ref.lower()
        if is_enhanced(ref):
            done.add(low)
            source = generated_source(pack_path, ref) if redo else None
            if source:
                jobs[source[0]] = {"dst": resolve(pack_path, enhanced_ref(source[1])), "force": True}
            continue
        if low.endswith(NATIVE):
            continue
        src = resolve(pack_path, ref)
        if not os.path.isfile(src):
            missing.add(src)
            continue
        jobs.setdefault(src, {"dst": resolve(pack_path, enhanced_ref(ref)), "force": False})
    return jobs, len(done), len(missing)


def save_pack(path, doc):
    backup = path + ".before-enhance.bak"
    if not os.path.exists(backup):
        shutil.copy2(path, backup)
    tmp = path + ".partial"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(doc, f, ensure_ascii=False, indent=4)
        f.write("\n")
    os.replace(tmp, path)


def apply_levels(pack_path, steps):
    """steps {source .rsf path: use}: true -> point at its .lvl.rsf / .closer.rsf, false -> at the source."""
    doc = load_pack(pack_path)
    changed = 0
    for holder, key in speech_slots(doc):
        ref = str(holder[key])
        if not ref.lower().endswith(".rsf"):
            continue
        k = steps.get(resolve(pack_path, level_source(ref)))
        if k is None:
            continue
        new = level_ref(ref) if k else level_source(ref)
        if new != ref:
            holder[key] = new
            changed += 1
    if changed:
        save_pack(pack_path, doc)
    return changed


def apply_results(pack_path, finished):
    """Point every speech reference whose enhanced clip now exists at it. Returns references changed."""
    doc = load_pack(pack_path)
    changed = 0
    for holder, key in speech_slots(doc):
        ref = str(holder[key])
        low = ref.lower()
        if is_enhanced(ref):
            source = generated_source(pack_path, ref)
            if source and source[0] in finished and ref != enhanced_ref(source[1]):
                holder[key] = enhanced_ref(source[1])      # was .enhanced.lvl.rsf: the new clip is at the level
                changed += 1
            continue
        if low.endswith(NATIVE):
            continue
        if resolve(pack_path, ref) in finished:
            holder[key] = enhanced_ref(ref)
            changed += 1
    if changed:
        save_pack(pack_path, doc)
    return changed


# ------------------------------------------------------------------ AI environment
def env_dir():
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(base, "BuzzEnhanceClips")


def env_python():
    d = os.path.join(env_dir(), "venv")
    for p in (os.path.join(d, "Scripts", "python.exe"), os.path.join(d, "bin", "python")):
        if os.path.isfile(p):
            return p
    return None


def model_dir():
    return os.path.join(env_dir(), "model_repo", "enhancer_stage2")


def env_has_av(py):
    r = subprocess.run([py, "-I", "-c", "import av"], capture_output=True)
    return r.returncode == 0


def env_ready():
    py = env_python()
    return bool(py) and env_has_av(py) and os.path.isfile(os.path.join(env_dir(), "ready.txt")) and \
        os.path.isfile(os.path.join(model_dir(), "ds", "G", "default", "mp_rank_00_model_states.pt"))


def base_python():
    """A Python 3.9-3.12 to build the environment from (PyTorch has no wheels for newer ones yet)."""
    cands = []
    if (3, 9) <= sys.version_info[:2] <= (3, 12):
        cands.append([sys.executable])
    py = shutil.which("py")
    if py:
        cands += [[py, "-3.12"], [py, "-3.11"], [py, "-3.10"], [py, "-3.9"]]
    for name in ("python3.12", "python3.11", "python3.10", "python3", "python"):
        p = shutil.which(name)
        if p:
            cands.append([p])
    for c in cands:
        try:
            r = subprocess.run(c + ["-c", "import sys; print(sys.version_info[:2] >= (3, 9) and sys.version_info[:2] <= (3, 12))"],
                               capture_output=True, text=True, timeout=30)
            if r.returncode == 0 and r.stdout.strip() == "True":
                return c
        except (OSError, subprocess.SubprocessError):
            pass
    raise Fail("The AI enhancer needs Python 3.9 to 3.12 (PyTorch has no newer builds yet). "
               "Install Python 3.12 from python.org and run Enhance All Clips again.")


DEEPSPEED_STUB = {
    "deepspeed/__init__.py": (
        "# Stub written by Enhance All Clips: resemble-enhance imports deepspeed only for training.\n"
        "class DeepSpeedConfig:\n"
        "    def __init__(self, *a, **k): raise RuntimeError('deepspeed stub: training is not supported')\n"
        "class DeepSpeedEngine:\n"
        "    pass\n"
        "def init_distributed(*a, **k): pass\n"
        "def initialize(*a, **k): raise RuntimeError('deepspeed stub: training is not supported')\n"),
    "deepspeed/accelerator/__init__.py": (
        "def get_accelerator():\n"
        "    class A:\n"
        "        def communication_backend_name(self): return 'gloo'\n"
        "    return A()\n"),
    "deepspeed/runtime/__init__.py": "",
    "deepspeed/runtime/engine.py": "from deepspeed import DeepSpeedEngine\n",
    "deepspeed/runtime/utils/__init__.py": "from torch.nn.utils import clip_grad_norm_\n",
}


def setup_env(lo, hi):
    """Create %LOCALAPPDATA%\\BuzzEnhanceClips: venv + PyTorch CPU + Resemble Enhance + model."""
    root = env_dir()
    os.makedirs(root, exist_ok=True)
    log_path = os.path.join(root, "setup.log")
    log = open(log_path, "a", encoding="utf-8")

    def run(cmd, what):
        log.write("\n$ " + " ".join(cmd) + "\n")
        log.flush()
        r = subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT)
        if r.returncode:
            raise Fail("Setting up the AI enhancer failed while %s. Details: %s" % (what, log_path))

    steps = 6
    step = lambda i, text: progress(lo + (hi - lo) * i / steps, "First run, setting up the AI enhancer: " + text)
    try:
        if not env_python():
            step(0, "creating its Python environment…")
            run(base_python() + ["-m", "venv", os.path.join(root, "venv")], "creating the environment")
        py = env_python()
        if not py:
            raise Fail("Could not create the Python environment in " + root)
        step(1, "updating pip…")
        run([py, "-m", "pip", "install", "--upgrade", "pip"], "updating pip")
        step(2, "downloading PyTorch (about 200 MB)…")
        run([py, "-m", "pip", "install"] + TORCH + ["--index-url", TORCH_INDEX], "installing PyTorch")
        step(3, "installing audio libraries…")
        run([py, "-m", "pip", "install"] + DEPS, "installing the audio libraries")
        step(4, "installing Resemble Enhance…")
        run([py, "-m", "pip", "install", "--no-deps", PACKAGE], "installing Resemble Enhance")
        site = subprocess.run([py, "-c", "import sysconfig; print(sysconfig.get_paths()['purelib'])"],
                              capture_output=True, text=True).stdout.strip()
        for rel, text in DEEPSPEED_STUB.items():
            path = os.path.join(site, *rel.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
        step(5, "downloading the enhancer model (about 700 MB)…")
        run([py, "-c", "from huggingface_hub import snapshot_download; snapshot_download(%r, local_dir=%r, "
                       "allow_patterns=['enhancer_stage2/*'])" % (MODEL_REPO, os.path.join(root, "model_repo"))],
            "downloading the model")
        run([py, "-I", WORKER, "--selftest", "--model", model_dir()], "testing the enhancer")
        with open(os.path.join(root, "ready.txt"), "w", encoding="utf-8") as f:
            f.write("Enhance All Clips environment ready.\n")
    finally:
        log.close()


# ------------------------------------------------------------------ commands
def same_file(a, b):
    return bool(a and b) and os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def cmd_list(project=""):
    items = [{"id": LEVEL_ID, "checked": True,
              "label": "Even out loudness: the game's own clips and generated clips at the same level",
              "note": "Not a pack: an option for the packs below. The game's own clips sound quiet and far next to "
                      "generated ones. Ticked, they get less boom, more presence and firmer compression and are "
                      "brought up to match (re-encoded once); generated and enhanced clips go to %g LUFS (older "
                      "enhanced ones losslessly); imported music that is too loud comes down to the game's "
                      "own music (losslessly). Untick to leave loudness as it is." % TARGET_LUFS},
             {"id": REDO_ID, "checked": False,
              "label": "Enhance again the clips that were already enhanced (to give them the newest settings)",
              "note": "Not a pack: an option. Remakes every enhanced clip of the ticked packs from its generated clip "
                      "(about %d seconds each), e.g. after an update of this tool. 1.1 added the S-sound fix "
                      "(S sounded like \"Sh\")." % SECONDS_PER_CLIP}]
    first = True
    for path in recent_packs(project):
        is_open = same_file(path, project)
        try:
            jobs, done, missing = scan(path, load_pack(path))
        except (OSError, ValueError) as e:
            items.append({"id": pack_id(path), "label": os.path.basename(path), "checked": False,
                          "note": "Can't read this pack: %s" % e})
            continue
        bits = ["%d generated clip%s to enhance" % (len(jobs), "" if len(jobs) == 1 else "s")]
        nat = len(level_jobs(path, load_pack(path)))
        if nat:
            bits.append("%d other clip%s to even out" % (nat, "" if nat == 1 else "s"))
        music = len(music_jobs(path, load_pack(path)))
        if music:
            bits.append("%d imported music clip%s to even out" % (music, "" if music == 1 else "s"))
        if jobs:
            bits.append("about %d min" % max(1, round(len(jobs) * SECONDS_PER_CLIP / 60)))
        if done:
            bits.append("%d already enhanced (about %d min to enhance again)" % (done, max(1, round(done * SECONDS_PER_CLIP / 60))))
        if missing:
            bits.append("%d clip file%s missing" % (missing, "" if missing == 1 else "s"))
        if is_open:
            bits.insert(0, "open in Studio now")
        items.append({"id": pack_id(path), "label": "%s   (%s)" % (os.path.basename(path), os.path.dirname(path)),
                      "checked": bool(jobs or nat or music or (is_open and done)) and first, "note": " · ".join(bits)})
        if jobs or nat or music or is_open:
            first = False
    emit({"items": items})


def run_worker(args, on_line, err_name):
    """Run enhance_worker.py in the AI environment; on_line(obj) per JSON line. -> error text or ''."""
    err_path = os.path.join(env_dir(), err_name)
    with open(err_path, "w", encoding="utf-8") as err_file:
        proc = subprocess.Popen([env_python(), "-I", WORKER] + args, stdout=subprocess.PIPE, stderr=err_file,
                                text=True, encoding="utf-8", errors="replace")
        for line in proc.stdout:
            try:
                o = json.loads(line)
            except ValueError:
                continue
            on_line(o)
        proc.wait()
    if not proc.returncode:
        return ""
    with open(err_path, encoding="utf-8", errors="replace") as f:
        return (f.read().strip().splitlines() or ["unknown error"])[-1]


def plural(n, word):
    return "%d %s%s" % (n, word, "" if n == 1 else "s")


def cmd_run(ids, explicit=(), target=TARGET_LUFS, level=None, game_target=GAME_TARGET_LUFS, redo=None, project=""):
    wanted = set(i for i in ids.split(",") if i)
    if level is None:
        level = LEVEL_ID in wanted
    if redo is None:
        redo = REDO_ID in wanted
    packs = [os.path.normpath(p) for p in explicit if os.path.isfile(p)] or \
        [p for p in recent_packs(project) if pack_id(p) in wanted]
    if not packs:
        raise Fail("Tick at least one pack (the first rows are only options)." if wanted and wanted <= {LEVEL_ID, REDO_ID}
                   else "None of the chosen packs could be found any more.")
    all_jobs = {}
    for p in packs:
        jobs, _, _ = scan(p, load_pack(p), redo)
        for src, job in jobs.items():
            if src not in all_jobs or job["force"]:
                all_jobs[src] = job
    if not all_jobs and not level:
        emit({"done": True, "message": "Nothing to do: the chosen packs have no generated clips left to enhance."})
        return

    work_lo = 2
    if not env_ready():
        py = env_python()
        if py and os.path.isfile(os.path.join(env_dir(), "ready.txt")) and not env_has_av(py):
            progress(2, "Adding the audio decoder to the enhancer (one time)…")
            r = subprocess.run([py, "-m", "pip", "install", "av"], capture_output=True, text=True)
            if r.returncode or not env_has_av(py):
                raise Fail("Could not install the audio decoder (PyAV): " + (r.stderr.strip().splitlines() or ["?"])[-1])
        else:
            setup_env(2, 20)
            work_lo = 20
    enhance_hi = 97 if not level else (work_lo + (97 - work_lo) * 0.9 if all_jobs else work_lo)
    failed, msg = [], []
    touched = set()  # packs whose links changed
    target_args = ["--target", "%g" % target] if level else []

    finished = set()
    if all_jobs:
        todo = [dict(j, src=s) for s, j in all_jobs.items()]
        progress(work_lo, "Starting the enhancer (loading the AI model)…")

        bad = set()

        def on_enhance(o):
            if "failed" in o:
                bad.add(o["failed"])
            if "clip" in o:
                n, total = o["clip"], o["total"]
                progress(work_lo + (enhance_hi - work_lo) * n / max(total, 1), "Enhancing clip %d of %d…" % (n, total))
            elif "failed" in o:
                failed.append("%s: %s" % (os.path.basename(o["failed"]), o.get("why", "")))

        with tempfile.TemporaryDirectory() as td:
            jobs_file = os.path.join(td, "jobs.json")
            with open(jobs_file, "w", encoding="utf-8") as f:
                json.dump(todo, f, ensure_ascii=False)
            err = run_worker(["--jobs", jobs_file, "--model", model_dir()] + target_args, on_enhance,
                             "last_run_errors.log")
        if err:
            # keep whatever finished: those clips are linked below, a new run continues with the rest
            failed.append("the enhancer stopped: " + err)
        finished = {j["src"] for j in todo if os.path.isfile(j["dst"]) and j["src"] not in bad}
        changed = 0
        for p in packs:
            n = apply_results(p, finished)
            changed += n
            if n:
                touched.add(p)
        msg.append("Enhanced %s; %s updated in %s." % (plural(len(finished), "clip"),
                                                         plural(changed, "question link"), plural(len(packs), "pack")))

    if level:
        ljobs = {}
        for p in packs:
            ljobs.update(level_jobs(p, load_pack(p)))
            ljobs.update(music_jobs(p, load_pack(p)))
        steps = {}

        def on_level(o):
            if "leveled" in o:
                steps[o["leveled"]] = o["use"]
            elif "clip" in o:
                n, total = o["clip"], o["total"]
                progress(enhance_hi + (97 - enhance_hi) * n / max(total, 1), "Evening out clip %d of %d…" % (n, total))
            elif "failed" in o:
                failed.append("%s: %s" % (os.path.basename(o["failed"]), o.get("why", "")))

        if ljobs:
            progress(enhance_hi, "Evening out the loudness…")
            with tempfile.TemporaryDirectory() as td:
                jobs_file = os.path.join(td, "level.json")
                with open(jobs_file, "w", encoding="utf-8") as f:
                    json.dump([dict(j, src=s) for s, j in ljobs.items()], f, ensure_ascii=False)
                err = run_worker(["--level", jobs_file, "--target", "%g" % target, "--game-target", "%g" % game_target,
                                  "--music-target", "%g" % MUSIC_LUFS],
                                 on_level, "last_level_errors.log")
            if err:
                failed.append("evening out stopped: " + err)
        changed = 0
        for p in packs:
            n = apply_levels(p, steps) + apply_music(p, steps)
            changed += n
            if n:
                touched.add(p)
        game = sum(1 for s in steps if ljobs[s]["mode"] == "closer" and steps[s])
        music = sum(1 for s in steps if ljobs[s]["mode"] == "music")
        ours = sum(1 for s in steps if ljobs[s]["mode"] == "level" and steps[s])
        msg.append("Loudness evened out: %s of the game's own brought closer and up, %s of ours moved to %g LUFS "
                   "(the rest were already within 1 dB), %s checked and turned down where too loud; %s updated." % (
                       plural(game, "clip"), plural(ours, "clip"), target, plural(music, "imported music clip"), plural(changed, "question link")))

    progress(98, "Updating the packs…")
    if failed:
        msg.append("\nNot done (%d):\n  " % len(failed) + "\n  ".join(failed[:12]) +
                   ("\n  …" if len(failed) > 12 else "") + "\nRun the tool again to retry them.")
    others = [p for p in touched if not (project and same_file(p, project))]
    if project and len(others) < len(touched):
        msg.append("\nThe open pack has been reloaded with the new clips.")
    if others:
        msg.append("\nIf you open %s in Studio, reopen it now (File > Open recent) before you edit or save it, so "
                   "Studio loads the new clip links." % ("this pack" if len(others) == 1 else "one of these packs"))
    msg.append("The original clips are kept next to the new ones.")
    emit({"done": True, "message": "\n".join(msg), "folder": os.path.dirname(packs[0]),
          "reload": sorted(touched)})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--root", default="")
    ap.add_argument("--items", default="")
    ap.add_argument("--output", default="")
    ap.add_argument("--project", default="", help="the pack open in Studio (Studio passes it)")
    ap.add_argument("--pack", action="append", default=[], help="a .buzz.json to process (instead of --items)")
    ap.add_argument("--target", type=float, default=TARGET_LUFS, help="loudness for 'even out', in LUFS")
    ap.add_argument("--game-target", type=float, default=GAME_TARGET_LUFS,
                    help="loudness for the game's own clips after 'closer', in LUFS")
    ap.add_argument("--level", choices=("on", "off"), help="with --pack: even out loudness (default on)")
    ap.add_argument("--redo", action="store_true", help="with --pack: enhance again clips already enhanced")
    a = ap.parse_args()
    try:
        if a.list:
            cmd_list(a.project)
        elif a.run:
            level = None if not a.pack else (a.level != "off")
            cmd_run(a.items, a.pack, a.target, level, a.game_target, (a.redo or None) if a.pack else None, a.project)
        else:
            print(__doc__)
    except Fail as e:
        emit({"error": str(e)})
        sys.exit(1)


if __name__ == "__main__":
    main()
