"""Lua 5.1 bytecode read/modify/write for the Buzz scripts (big-endian, 4-byte float numbers).

load(bytes) -> Chunk; Chunk.dump() -> bytes (exact round trip).
Functions are dicts: src, line, last, nup, npar, va, ms, code (list of u32), consts (list of (type, value)),
subs, lines, locs, ups. Constant values: nil None / bool / number = raw 4 bytes / string = str (latin1).
"""
import struct

OPS = ("MOVE LOADK LOADBOOL LOADNIL GETUPVAL GETGLOBAL GETTABLE SETGLOBAL SETUPVAL SETTABLE NEWTABLE SELF "
       "ADD SUB MUL DIV MOD POW UNM NOT LEN CONCAT JMP EQ LT LE TEST TESTSET CALL TAILCALL RETURN FORLOOP "
       "FORPREP TFORLOOP SETLIST CLOSE CLOSURE VARARG").split()
OP = {n: i for i, n in enumerate(OPS)}


class Chunk:
    def __init__(self, header, main):
        self.header, self.main = header, main

    def dump(self):
        out = bytearray(self.header)
        _wfunc(out, self.main)
        return bytes(out)


def load(data):
    h = data[:12]
    assert h[:4] == b'\x1bLua' and h[4] == 0x51 and h[6] == 0 and h[7] == 4 and h[8] == 4 and h[10] == 4, h.hex()
    p = [12]

    def u8():
        p[0] += 1
        return data[p[0] - 1]

    def i32():
        p[0] += 4
        return struct.unpack('>I', data[p[0] - 4:p[0]])[0]

    def s():
        n = i32()
        if n == 0:
            return None
        v = data[p[0]:p[0] + n - 1].decode('latin1')
        p[0] += n
        return v

    def func():
        f = dict(src=s(), line=i32(), last=i32(), nup=u8(), npar=u8(), va=u8(), ms=u8())
        f['code'] = [i32() for _ in range(i32())]
        consts = []
        for _ in range(i32()):
            t = u8()
            if t == 0:
                consts.append((0, None))
            elif t == 1:
                consts.append((1, bool(u8())))
            elif t == 3:
                consts.append((3, data[p[0]:p[0] + 4]))
                p[0] += 4
            else:
                assert t == 4, t
                consts.append((4, s()))
        f['consts'] = consts
        f['subs'] = [func() for _ in range(i32())]
        f['lines'] = [i32() for _ in range(i32())]
        f['locs'] = [(s(), i32(), i32()) for _ in range(i32())]
        f['ups'] = [s() for _ in range(i32())]
        return f

    m = func()
    assert p[0] == len(data), (p[0], len(data))
    return Chunk(h, m)


def _ws(out, v):
    if v is None:
        out += struct.pack('>I', 0)
    else:
        b = v.encode('latin1')
        out += struct.pack('>I', len(b) + 1) + b + b'\0'


def _wfunc(out, f):
    _ws(out, f['src'])
    out += struct.pack('>IIBBBB', f['line'], f['last'], f['nup'], f['npar'], f['va'], f['ms'])
    out += struct.pack('>I', len(f['code'])) + b''.join(struct.pack('>I', c) for c in f['code'])
    out += struct.pack('>I', len(f['consts']))
    for t, v in f['consts']:
        out.append(t)
        if t == 1:
            out.append(1 if v else 0)
        elif t == 3:
            out += v
        elif t == 4:
            _ws(out, v)
    out += struct.pack('>I', len(f['subs']))
    for sf in f['subs']:
        _wfunc(out, sf)
    out += struct.pack('>I', len(f['lines'])) + b''.join(struct.pack('>I', x) for x in f['lines'])
    out += struct.pack('>I', len(f['locs']))
    for n, a, b in f['locs']:
        _ws(out, n)
        out += struct.pack('>II', a, b)
    out += struct.pack('>I', len(f['ups']))
    for u in f['ups']:
        _ws(out, u)


# ---------------------------------------------------------------- helpers
def num(v):
    return struct.pack('>f', v)


def fnum(raw):
    return struct.unpack('>f', raw)[0]


def const(f, t, v):
    """Index of a constant, added if missing."""
    for i, c in enumerate(f['consts']):
        if c == (t, v):
            return i
    f['consts'].append((t, v))
    return len(f['consts']) - 1


def sconst(f, v):
    return const(f, 4, v)


def abc(op, a, b=0, c=0):
    return OP[op] | (a << 6) | (c << 14) | (b << 23)


def abx(op, a, bx):
    return OP[op] | (a << 6) | (bx << 14)


def decode(ins):
    return OPS[ins & 0x3F], (ins >> 6) & 0xFF, (ins >> 23) & 0x1FF, (ins >> 14) & 0x1FF, ins >> 14


def insert_code(f, at, instrs):
    """Insert instructions before index `at` (no jumps may cross `at`; checked)."""
    for pc, ins in enumerate(f['code']):
        op, a, b, c, bx = decode(ins)
        if op in ('JMP', 'FORLOOP', 'FORPREP'):
            tgt = pc + 1 + bx - 131071
            assert (pc < at) == (tgt < at) or tgt == at and pc < at, ('jump crosses insert point', pc, tgt)
    f['code'][at:at] = instrs
    if f['lines']:
        ln = f['lines'][at - 1] if at else f['line']
        f['lines'][at:at] = [ln] * len(instrs)


def strings(f):
    out = [v for t, v in f['consts'] if t == 4]
    for s in f['subs']:
        out += strings(s)
    return out
