"""Enhance All Clips worker: runs in the AI environment (%LOCALAPPDATA%\\BuzzEnhanceClips\\venv).

    enhance_worker.py --jobs jobs.json --model <enhancer_stage2 folder>
        jobs.json = [{"src": clip audio, "dst": <clip>.enhanced.rsf, "force": remake an existing dst}, ...]
        prints JSON lines: {"clip": n, "total": N} after each clip, {"failed": src, "why": ...} on errors
        --target LUFS: bring every enhanced clip to that loudness (default: the original clip's)
    enhance_worker.py --level jobs.json --target LUFS --game-target LUFS
        jobs.json = [{"src": .rsf clip, "dst": ..., "mode": "level" | "closer"}, ...]
        "level" (clips made by us): volume changed losslessly into <clip>.lvl.rsf (atrac3_level: whole
            2 dB steps toward --target, peaks kept under -1 dBFS); no file when already within 1 dB
        "closer" (the game's own host clips): the "closer" chain below into <clip>.closer.rsf, at
            --game-target; an existing dst newer than its source is reused
        prints {"leveled": src, "use": true/false (false: keep the source), "lufs": before}
    enhance_worker.py --selftest --model <folder>
        loads everything and encodes a short test tone (no files written)

Chain per clip (the "FINAL" version):
    Resemble Enhance (nfe 64, lambd 0.5, tau 0.5) -> 48 kHz, loudness of the original, limiter
    -> match EQ (eq_match_fir.npy: retail host / generated average spectrum, 80 Hz-10.5 kHz, -6..+3 dB)
    -> +3 dB high shelf at 6 kHz -> S-sound fix (deshush: during S sounds only, -6 dB at 2.3-4.7 kHz,
    +2 dB at 6-10 kHz; the TTS makes S sound like "Sh") -> loudness of the original (or --target),
    limiter at -1.9 dBFS
    -> buzz_atrac3 (VLC ATRAC3, mono 48 kHz, 152-byte frames) -> .rsf speech header
"""
import argparse
import json
import os
import pathlib
import struct
import sys

if os.name == "nt":
    pathlib.PosixPath = pathlib.WindowsPath     # the model's hparams.yaml stores Linux paths

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import numpy as np                              # noqa: E402
from scipy import signal                        # noqa: E402
from scipy.ndimage import minimum_filter1d, uniform_filter1d   # noqa: E402

RATE = 48000
MUSIC_BLOCK = 384               # bytes of one stereo ATRAC3 frame of the game's music
CEILING = 10 ** (-1.9 / 20)
LEVEL_PEAK = 10 ** (-1.0 / 20)                  # leveled clips: decoded peak stays below -1 dBFS
SHELF_DB, SHELF_HZ = 3.0, 6000.0


def say(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def active_rms(x):
    if len(x) < 4800:
        return float(np.sqrt(np.mean(x ** 2)) + 1e-12)
    f = np.lib.stride_tricks.sliding_window_view(x, 4800)[::2400]
    e = (f ** 2).mean(1)
    return float(np.sqrt(e[e > e.max() * 0.05].mean()) + 1e-12)


def limit(z, look=144):
    g = np.minimum(1.0, CEILING / np.maximum(np.abs(z), 1e-9))
    g = minimum_filter1d(g, 2 * look + 1)
    g = uniform_filter1d(g, look)
    g = minimum_filter1d(g, look // 2 * 2 + 1)
    return np.clip(z * g, -CEILING, CEILING)


def match(y, ref):
    return limit(y * (active_rms(ref) / active_rms(y)))


def lufs(x, sr=RATE):
    """Integrated loudness, ITU-R BS.1770 (K-weighting, 400 ms blocks, -70 / -10 LU gates).
    x: samples, or (channels, samples): the channels' energy is added up."""
    x = np.asarray(x, np.float64)
    k = np.tan(np.pi * 1681.974450955533 / sr)
    vh, q = 10 ** (3.999843853973347 / 20), 0.7071752369554196
    vb = vh ** 0.4996667741545416
    a0 = 1 + k / q + k * k
    y = signal.lfilter([(vh + vb * k / q + k * k) / a0, 2 * (k * k - vh) / a0, (vh - vb * k / q + k * k) / a0],
                       [1, 2 * (k * k - 1) / a0, (1 - k / q + k * k) / a0], x)
    k, q = np.tan(np.pi * 38.13547087602444 / sr), 0.5003270373238773
    a0 = 1 + k / q + k * k
    y = signal.lfilter([1, -2, 1], [1, 2 * (k * k - 1) / a0, (1 - k / q + k * k) / a0], y)
    n, hop = int(0.4 * sr), int(0.1 * sr)
    e = y * y if y.ndim == 1 else (y * y).sum(0)
    if len(e) < n:
        e = np.pad(e, (0, n - len(e)))
    c = np.concatenate(([0.0], np.cumsum(e)))
    z = (c[n::hop] - c[:len(c) - n:hop])[:(len(e) - n) // hop + 1] / n
    z = z[-0.691 + 10 * np.log10(z + 1e-20) > -70]
    if not len(z):
        return -70.0
    z = z[-0.691 + 10 * np.log10(z + 1e-20) > -0.691 + 10 * np.log10(z.mean()) - 10]
    return float(-0.691 + 10 * np.log10(z.mean()))


def to_loudness(y, target):
    return limit(y * 10 ** ((target - lufs(y)) / 20))


def peak_eq(x, f0, gain_db, q):
    a_ = 10 ** (gain_db / 40)
    w = 2 * np.pi * f0 / RATE
    al, c = np.sin(w) / (2 * q), np.cos(w)
    return signal.lfilter([1 + al * a_, -2 * c, 1 - al * a_], [1 + al / a_, -2 * c, 1 - al / a_], x)


def low_shelf(x, f0, gain_db, q=0.707):
    a_ = 10 ** (gain_db / 40)
    w = 2 * np.pi * f0 / RATE
    al, c = np.sin(w) / (2 * q), np.cos(w)
    s = 2 * np.sqrt(a_) * al
    return signal.lfilter([a_ * ((a_ + 1) - (a_ - 1) * c + s), 2 * a_ * ((a_ - 1) - (a_ + 1) * c),
                           a_ * ((a_ + 1) - (a_ - 1) * c - s)],
                          [(a_ + 1) + (a_ - 1) * c + s, -2 * ((a_ - 1) + (a_ + 1) * c), (a_ + 1) + (a_ - 1) * c - s], x)


def compress(x, thr_db, ratio, att, rel):
    """RMS compressor: 10 ms level, attack/release follower, gain reduction above thr_db."""
    lvl = np.sqrt(np.convolve(x * x, np.ones(480) / 480, "same") + 1e-12)
    a, r = np.exp(-1 / (att * RATE)), np.exp(-1 / (rel * RATE))
    env = np.empty_like(lvl)
    e = 0.0
    for i, v in enumerate(lvl.tolist()):
        e = a * e + (1 - a) * v if v > e else r * e + (1 - r) * v
        env[i] = e
    over = np.maximum(0, 20 * np.log10(env + 1e-12) - thr_db)
    return x * 10 ** (-over * (1 - 1 / ratio) / 20)


def closer(x):
    """The game's host clips sound relaxed and far next to generated ones even at equal loudness:
    less boom, more presence, firmer compression (holds word endings up). Picked by ear 2026-12-21."""
    y = low_shelf(x, 220, -3.0)
    y = peak_eq(y, 3000, 4.0, 0.8)
    return compress(y, thr_db=-28, ratio=3.0, att=0.003, rel=0.08)


def deshush(x, cut_db=-6.0, lift_db=2.0, sr=RATE):
    """During S sounds only: cut 2.3-4.7 kHz (where "Sh" lives), lift 6-10 kHz (where a clean S lives).
    Measured on S frames: the TTS (and the match EQ) put about 3.6 dB too much there next to the retail
    host; -4/+1.5 matches the host, the user picked the stronger -6/+2 by ear (2026-12-21).
    STFT, 75 % overlap; a frame counts as S by the share of its energy above 3 kHz. Vowels are untouched."""
    from scipy.ndimage import uniform_filter1d as smooth
    f, _, z = signal.stft(x, sr, nperseg=1024, noverlap=768)
    p = np.abs(z) ** 2
    tot, hi = p[f > 100].sum(0), p[f > 3000].sum(0)
    e = 10 * np.log10(tot + 1e-20)
    w = smooth(np.clip((hi / (tot + 1e-20) - 0.45) / 0.25, 0, 1) * (e > e.max() - 45), 3)

    def bump(lo, top, edge):
        g = ((f >= lo) & (f <= top)).astype(float)
        m = (f > lo - edge) & (f < lo)
        g[m] = 0.5 - 0.5 * np.cos(np.pi * (f[m] - (lo - edge)) / edge)
        m = (f > top) & (f < top + edge)
        g[m] = 0.5 + 0.5 * np.cos(np.pi * (f[m] - top) / edge)
        return g

    shape = cut_db * bump(2300, 4700, 800) + lift_db * bump(6000, 10000, 1500)
    _, y = signal.istft(z * 10 ** (np.outer(shape, w) / 20), sr, nperseg=1024, noverlap=768)
    return y[:len(x)] if len(y) >= len(x) else np.pad(y, (0, len(x) - len(y)))


def high_shelf(x, gain_db=SHELF_DB, f0=SHELF_HZ, q=0.707):
    a_ = 10 ** (gain_db / 40)
    w = 2 * np.pi * f0 / RATE
    al = np.sin(w) / (2 * q)
    c = np.cos(w)
    b = [a_ * ((a_ + 1) + (a_ - 1) * c + 2 * np.sqrt(a_) * al), -2 * a_ * ((a_ - 1) + (a_ + 1) * c),
         a_ * ((a_ + 1) + (a_ - 1) * c - 2 * np.sqrt(a_) * al)]
    a = [(a_ + 1) - (a_ - 1) * c + 2 * np.sqrt(a_) * al, 2 * ((a_ - 1) - (a_ + 1) * c),
         (a_ + 1) - (a_ - 1) * c - 2 * np.sqrt(a_) * al]
    return signal.lfilter(b, a, x)


def speech_header(size):
    """Mono 48 kHz speech .rsf header, 152-byte ATRAC3 frames (as buzz_rsf.speech_header)."""
    return (bytes([5, 0, 1, 1]) + struct.pack(">HH", RATE, 1) + struct.pack(">III", size, size, 0x98)
            + struct.pack(">I", size) + bytes([3, 0, 0, 0]) + bytes(4))


class Chain:
    def __init__(self, model):
        import torch
        from resemble_enhance.enhancer.inference import enhance
        import buzz_atrac3
        self.torch, self.enhance, self.atrac3 = torch, enhance, buzz_atrac3
        self.model = pathlib.Path(model)
        self.fir = np.load(os.path.join(HERE, "eq_match_fir.npy"))

    def to48(self, x, sr):
        if sr == RATE:
            return x
        import librosa
        return librosa.resample(x, orig_sr=sr, target_sr=RATE)

    def process(self, x, sr, target=None):
        """x: float mono at sr -> ATRAC3 frames (bytes). target: loudness in LUFS (None: the original's)"""
        ref = self.to48(np.asarray(x, np.float64), sr)
        y, ysr = self.enhance(self.torch.from_numpy(np.asarray(x, np.float32)), sr, "cpu",
                              nfe=64, solver="midpoint", lambd=0.5, tau=0.5, run_dir=self.model)
        y = match(self.to48(y.numpy().astype(np.float64), ysr), ref)
        y = match(signal.fftconvolve(y, self.fir, "same"), y)
        y = match(high_shelf(y), y)
        y = match(deshush(y), y)
        if target is not None:
            y = to_loudness(y, target)
        return self.atrac3.encode(y * 32768)


def decode_rsf(data):
    """.rsf bytes -> (header, frames, decoded float mono, rate). Decoded with ffmpeg's ATRAC3 (PyAV)."""
    import io
    import av
    rate = struct.unpack(">H", data[4:6])[0]
    size, ba = struct.unpack(">I", data[8:12])[0], struct.unpack(">I", data[0x10:0x14])[0]
    body = data[32:32 + size]
    extra = struct.pack("<HIHHHH", 1, 0x800, 0, 0, 1, 0)
    fmt = struct.pack("<HHIIHHH", 0x270, 1, rate, ba * rate // 1024, ba, 0, len(extra)) + extra
    chunks = (b"fmt " + struct.pack("<I", len(fmt)) + fmt + b"fact" + struct.pack("<II", 4, len(body) // ba * 1024)
              + b"data" + struct.pack("<I", len(body)) + body)
    riff = b"RIFF" + struct.pack("<I", 4 + len(chunks)) + b"WAVE" + chunks
    out = []
    with av.open(io.BytesIO(riff), format="wav") as c:
        for fr in c.decode(audio=0):
            a = fr.to_ndarray().astype(np.float64)
            out.append(a.reshape(-1) if a.ndim == 1 or a.shape[0] == 1 else a.mean(0))
    return data[:32], body, ba, (np.concatenate(out) if out else np.zeros(0)), rate


def write_atomic(dst, data):
    tmp = dst + ".partial"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, dst)


def closer_one(src, dst, target):
    """-> (True, loudness before). Game host clip -> closer chain -> buzz_atrac3 -> dst."""
    if os.path.isfile(dst) and os.path.getmtime(dst) >= os.path.getmtime(src):
        return True, None
    import buzz_atrac3
    hdr, frames, ba, x, rate = decode_rsf(open(src, "rb").read())
    if len(x) < rate * 0.1:
        raise ValueError("clip is too short")
    x = x if rate == RATE else __import__("librosa").resample(x, orig_sr=rate, target_sr=RATE)
    before = lufs(x)
    fr = buzz_atrac3.encode(to_loudness(closer(x), target) * 32768)
    write_atomic(dst, speech_header(len(fr)) + fr)
    return True, before


def level_one(src, dst, target):
    """-> (steps, loudness before). Writes dst when steps != 0."""
    import atrac3_level
    hdr, frames, ba, x, rate = decode_rsf(open(src, "rb").read())
    if len(x) < rate * 0.1:
        raise ValueError("clip is too short")
    before, peak = lufs(x, rate), float(np.abs(x).max()) + 1e-9
    k = int(round((target - before) / atrac3_level.STEP_DB))
    while k > 0 and peak * 10 ** (k * atrac3_level.STEP_DB / 20) > LEVEL_PEAK:
        k -= 1
    k = min(atrac3_level.headroom_up(frames, ba), k)
    if k:
        write_atomic(dst, hdr + atrac3_level.shift_frames(frames, k, ba))
    return k, before


def music_chunks(data):
    """Streamed stereo .rsf -> [(offset of a 64 KiB block's audio, its size)]; 32-byte header per block."""
    if data[:4] != bytes([6, 0, 2, 0]) or struct.unpack(">I", data[16:20])[0] != MUSIC_BLOCK or len(data) % 65536:
        raise ValueError("not a stereo music clip of the game's format")
    return [(p + 32, struct.unpack(">I", data[p + 8:p + 12])[0]) for p in range(0, len(data), 65536)]


def decode_music(data):
    """-> 48 kHz stereo samples, shape (2, n)."""
    import io
    import av
    body = b"".join(data[p:p + n] for p, n in music_chunks(data))
    extra = struct.pack("<HIHHHH", 1, 0x800, 0, 0, 1, 0)
    fmt = struct.pack("<HHIIHHH", 0x270, 2, RATE, MUSIC_BLOCK * RATE // 1024, MUSIC_BLOCK, 0, len(extra)) + extra
    chunks = b"fmt " + struct.pack("<I", len(fmt)) + fmt + b"data" + struct.pack("<I", len(body)) + body
    with av.open(io.BytesIO(b"RIFF" + struct.pack("<I", 4 + len(chunks)) + b"WAVE" + chunks), format="wav") as c:
        return np.concatenate([f.to_ndarray().astype(np.float64) for f in c.decode(audio=0)], axis=1)


def music_one(src, dst, target):
    """-> (True, loudness before). An imported music clip, turned down to target in whole 2 dB steps without
    re-encoding. Never turned up. Its header gets the game's own channel setting (0), which the builder's lacks."""
    import atrac3_level
    data = open(src, "rb").read()
    blocks = music_chunks(data)
    before = lufs(decode_music(data))
    k = min(0, int(round((target - before) / atrac3_level.STEP_DB)))
    out = bytearray(data)
    for p, n in blocks:
        out[p - 8:p - 4] = bytes(4)
        out[p:p + n] = atrac3_level.shift_frames(data[p:p + n], k, MUSIC_BLOCK // 2)
    write_atomic(dst, bytes(out))
    return True, before


def music_source_one(src, dst, target):
    """-> (use, loudness before). Any other audio file (mp3, wav…): a turned down 16-bit .wav for the pack builder."""
    import wave
    import av
    parts, size = [], 0
    with av.open(src) as c:
        to = av.AudioResampler(format="s16", layout="stereo", rate=RATE)
        for fr in c.decode(audio=0):
            for o in to.resample(fr):
                parts.append(o.to_ndarray().reshape(-1, 2))
                size += len(parts[-1])
                if size > RATE * 600:
                    raise ValueError("music is longer than 10 minutes")
        for o in to.resample(None):
            parts.append(o.to_ndarray().reshape(-1, 2))
    x = np.concatenate(parts).astype(np.float64) / 32768
    before = lufs(x.T)
    if before <= target + 1:
        return False, before
    y = np.round(x * 10 ** ((target - before) / 20) * 32767).astype("<i2")
    tmp = dst + ".partial"
    with wave.open(tmp, "wb") as f:
        f.setnchannels(2)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes(y.tobytes())
    os.replace(tmp, dst)
    return True, before


def run_level(jobs_file, target, game_target, music_target):
    with open(jobs_file, encoding="utf-8") as f:
        jobs = json.load(f)
    for n, job in enumerate(jobs, 1):
        try:
            if job.get("mode") == "closer":
                use, before = closer_one(job["src"], job["dst"], game_target)
            elif job.get("mode") == "music":
                one = music_one if job["src"].lower().endswith(".rsf") else music_source_one
                use, before = one(job["src"], job["dst"], music_target)
            else:
                k, before = level_one(job["src"], job["dst"], target)
                use = k != 0
            say({"leveled": job["src"], "use": use, "lufs": None if before is None else round(before, 2)})
        except Exception as e:      # one bad clip must not stop the rest
            say({"failed": job["src"], "why": "%s: %s" % (type(e).__name__, e)})
        say({"clip": n, "total": len(jobs)})


def read_audio(path):
    import soundfile as sf
    x, sr = sf.read(path, dtype="float32", always_2d=True)
    return x.mean(1), sr


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs")
    ap.add_argument("--model")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--level")
    ap.add_argument("--target", type=float)
    ap.add_argument("--game-target", type=float, default=-12.5)
    ap.add_argument("--music-target", type=float, default=-12.8)
    a = ap.parse_args()
    if a.level:
        run_level(a.level, a.target, a.game_target, a.music_target)
        return
    chain = Chain(a.model)
    if a.selftest:
        t = np.arange(RATE) / RATE
        frames = chain.process(0.2 * np.sin(2 * np.pi * 220 * t) * (1 + 0.3 * np.sin(2 * np.pi * 3 * t)), RATE)
        assert frames and len(frames) % 152 == 0
        say({"selftest": "ok", "frames": len(frames) // 152})
        return
    with open(a.jobs, encoding="utf-8") as f:
        jobs = json.load(f)
    total = len(jobs)
    for n, job in enumerate(jobs, 1):
        src, dst = job["src"], job["dst"]
        try:
            if job.get("force") or not os.path.isfile(dst):
                x, sr = read_audio(src)
                if len(x) < sr * 0.1:
                    raise ValueError("clip is too short")
                frames = chain.process(x, sr, a.target)
                tmp = dst + ".partial"
                with open(tmp, "wb") as f:
                    f.write(speech_header(len(frames)) + frames)
                os.replace(tmp, dst)
        except Exception as e:      # one bad clip must not stop the rest
            say({"failed": src, "why": "%s: %s" % (type(e).__name__, e)})
        say({"clip": n, "total": total})


if __name__ == "__main__":
    main()
