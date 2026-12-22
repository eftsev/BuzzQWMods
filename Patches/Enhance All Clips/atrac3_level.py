"""Lossless volume change of ATRAC3 speech clips (.rsf), in steps of 2^(1/3) (about 2.0 dB).

Every value an ATRAC3 frame codes is mantissa * SF_TABLE[sf index], with SF_TABLE[i] = 2^((i-15)/3)
(libavcodec/atrac3.c). Adding k to every scale-factor index (spectrum subbands and tonal components)
multiplies the whole decoded signal by 2^(k/3) and leaves everything else bit-for-bit the same: no
decode/re-encode, no quality loss. Gain-control points are relative between frames, so they stay.

    shift_frames(frames, k, block=152) -> new frames, or raises ValueError (index over 63, a frame
                                          this parser can't read); indexes below 0 are held at 0
    STEP_DB = 20*log10(2^(1/3)) = 2.007 dB

Needs only buzz_atrac3's code tables (it imports numpy).
"""
import math

STEP_DB = 20 * math.log10(2 ** (1 / 3))

from buzz_atrac3 import _HUFF     # (symbol + 31, code length) per VLC selector, ffmpeg's order
CLC_BITS = [0, 4, 3, 3, 4, 4, 5, 6]


def _decoders():
    """{(code, length): symbol} per selector."""
    out = []
    for t in _HUFF:
        d, acc = {}, 0
        for sym, ln in t:
            d[(acc >> (32 - ln), ln)] = sym
            acc += 1 << (32 - ln)
        out.append(d)
    return out


_DEC = _decoders()


class _Bits:
    def __init__(self, data):
        self.v = int.from_bytes(data, "big")
        self.n = len(data) * 8
        self.pos = 0

    def get(self, k):
        if k == 0:
            return 0
        if self.pos + k > self.n:
            raise ValueError("frame ends early")
        r = (self.v >> (self.n - self.pos - k)) & ((1 << k) - 1)
        self.pos += k
        return r

    def vlc(self, sel):
        d, code = _DEC[sel - 1], 0
        for ln in range(1, 7):
            code = (code << 1) | self.get(1)
            if (code, ln) in d:
                return
        raise ValueError("bad VLC code")


def _skip_values(b, sel, clc, count):
    if sel == 1:
        count //= 2                  # selector 1 codes values in pairs
    for _ in range(count):
        if clc:
            b.get(CLC_BITS[sel])
        else:
            b.vlc(sel)


def sf_positions(frame):
    """Bit offsets of every 6-bit scale-factor index in one mono ATRAC3 sound unit."""
    b = _Bits(frame)
    if b.get(6) != 0x28:
        raise ValueError("not an ATRAC3 sound unit")
    bands = b.get(2)
    for _ in range(bands + 1):                       # gain control
        for _ in range(b.get(3)):
            b.get(9)
    pos = []
    ncomp = b.get(5)                                 # tonal components
    if ncomp:
        sel_mode = b.get(2)
        if sel_mode == 2:
            raise ValueError("bad tonal coding mode")
        clc = sel_mode & 1
        for _ in range(ncomp):
            flags = [b.get(1) for _ in range(bands + 1)]
            per = b.get(3) + 1
            step = b.get(3)
            if step <= 1:
                raise ValueError("bad tonal quantiser")
            if sel_mode == 3:
                clc = b.get(1)
            for band in range((bands + 1) * 4):
                if not flags[band >> 2]:
                    continue
                for _ in range(b.get(3)):
                    pos.append(b.pos)
                    b.get(6)
                    where = band * 64 + b.get(6)
                    _skip_values(b, step, clc, min(1024 - where, per))
    nsub = b.get(5) + 1                              # spectrum
    b.get(1)
    sels = [b.get(3) for _ in range(nsub)]
    for s in sels:
        if s:
            pos.append(b.pos)
            b.get(6)
    return pos


def frame_sfs(frame):
    v, n = int.from_bytes(frame, "big"), len(frame) * 8
    return [(v >> (n - p - 6)) & 63 for p in sf_positions(frame)]


def shift_frames(frames, k, block=152):
    if len(frames) % block:
        raise ValueError("data is not whole frames")
    if k == 0:
        return bytes(frames)
    out = bytearray()
    for off in range(0, len(frames), block):
        f = frames[off:off + block]
        v, n = int.from_bytes(f, "big"), block * 8
        for p in sf_positions(f):
            sh = n - p - 6
            i = (v >> sh) & 63
            j = i + k
            if j < 0:
                j = 0          # index 0 is about 100 dB under speech level: holding it there is inaudible
            elif j > 63:
                raise ValueError("volume change too large for this clip")
            v = (v & ~(63 << sh)) | (j << sh)
        out += v.to_bytes(block, "big")
    return bytes(out)


def headroom_up(frames, block=152):
    """Steps up the scale-factor range allows (going down is always possible, see shift_frames)."""
    hi = 0
    for off in range(0, len(frames), block):
        hi = max([hi] + frame_sfs(frames[off:off + block]))
    return 63 - hi
