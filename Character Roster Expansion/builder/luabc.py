"""Lua 5.1 bytecode reader/writer (keeps every field, so load->dump is byte-identical)."""
import struct


class Chunk:
    def __init__(self, data):
        self.d, self.p = data, 12
        h = data[:12]
        assert h[:4] == b"\x1bLua" and h[4] == 0x51, h
        self.hdr = h
        self.e = "<" if h[6] == 1 else ">"
        self.isz, self.ssz, self.insz, self.nsz, self.integral = h[7], h[8], h[9], h[10], h[11]
        self.main = self._func()
        assert self.p == len(data), (self.p, len(data))

    # ---- reading
    def _u8(self):
        self.p += 1
        return self.d[self.p - 1]

    def _int(self, n):
        v = int.from_bytes(self.d[self.p:self.p + n], "big" if self.e == ">" else "little")
        self.p += n
        return v

    def _str(self):
        n = self._int(self.ssz)
        if n == 0:
            return None
        v = self.d[self.p:self.p + n - 1]
        self.p += n
        return v

    def _func(self):
        f = {}
        f["src"] = self._str()
        f["line"], f["last"] = self._int(self.isz), self._int(self.isz)
        f["nup"], f["npar"], f["va"], f["ms"] = self._u8(), self._u8(), self._u8(), self._u8()
        f["code"] = [self._int(self.insz) for _ in range(self._int(self.isz))]
        consts = []
        for _ in range(self._int(self.isz)):
            t = self._u8()
            if t == 0:
                consts.append((0, None))
            elif t == 1:
                consts.append((1, self._u8()))
            elif t == 3:
                consts.append((3, self.d[self.p:self.p + self.nsz]))
                self.p += self.nsz
            elif t == 4:
                consts.append((4, self._str()))
            else:
                raise ValueError(t)
        f["consts"] = consts
        f["subs"] = [self._func() for _ in range(self._int(self.isz))]
        f["lines"] = [self._int(self.isz) for _ in range(self._int(self.isz))]
        f["locs"] = [(self._str(), self._int(self.isz), self._int(self.isz)) for _ in range(self._int(self.isz))]
        f["ups"] = [self._str() for _ in range(self._int(self.isz))]
        return f

    # ---- writing
    def _wint(self, v, n):
        return v.to_bytes(n, "big" if self.e == ">" else "little")

    def _wstr(self, s):
        if s is None:
            return self._wint(0, self.ssz)
        return self._wint(len(s) + 1, self.ssz) + s + b"\0"

    def _wfunc(self, f):
        I = lambda v: self._wint(v, self.isz)
        o = [self._wstr(f["src"]), I(f["line"]), I(f["last"]), bytes([f["nup"], f["npar"], f["va"], f["ms"]])]
        o.append(I(len(f["code"])) + b"".join(self._wint(c, self.insz) for c in f["code"]))
        o.append(I(len(f["consts"])))
        for t, v in f["consts"]:
            o.append(bytes([t]))
            if t == 1:
                o.append(bytes([v]))
            elif t == 3:
                o.append(v)
            elif t == 4:
                o.append(self._wstr(v))
        o.append(I(len(f["subs"])) + b"".join(self._wfunc(s) for s in f["subs"]))
        o.append(I(len(f["lines"])) + b"".join(I(x) for x in f["lines"]))
        o.append(I(len(f["locs"])) + b"".join(self._wstr(a) + I(b) + I(c) for a, b, c in f["locs"]))
        o.append(I(len(f["ups"])) + b"".join(self._wstr(u) for u in f["ups"]))
        return b"".join(o)

    def dump(self):
        return self.hdr + self._wfunc(self.main)

    # ---- helpers
    def num(self, x):
        if self.integral:
            return self._wint(int(x), self.nsz)
        return struct.pack(self.e + ("f" if self.nsz == 4 else "d"), float(x))


# opcodes used here
OP_GETGLOBAL, OP_LOADK, OP_CALL = 5, 1, 28


def iABx(op, a, bx):
    return op | (a << 6) | (bx << 14)


def iABC(op, a, b, c):
    return op | (a << 6) | (c << 14) | (b << 23)


class Appender:
    """Append  name(arg1, arg2, ...)  calls before the final RETURN of function f."""

    def __init__(self, chunk, f):
        self.c, self.f = chunk, f
        self.idx = {}
        for i, k in enumerate(f["consts"]):
            self.idx.setdefault(k, i)
        assert (f["code"][-1] & 0x3F) == 30, "last instruction must be RETURN"
        self.new, self.lines = [], []

    def k(self, v):
        key = (4, v.encode("latin1")) if isinstance(v, str) else (3, self.c.num(v))
        if key not in self.idx:
            self.idx[key] = len(self.f["consts"])
            self.f["consts"].append(key)
        i = self.idx[key]
        assert i < (1 << 18)
        return i

    def call(self, name, *args):
        assert len(args) + 1 <= self.f["ms"], "stack too small"
        self.new.append(iABx(OP_GETGLOBAL, 0, self.k(name)))
        for r, a in enumerate(args, 1):
            self.new.append(iABx(OP_LOADK, r, self.k(a)))
        self.new.append(iABC(OP_CALL, 0, len(args) + 1, 1))

    def finish(self):
        f = self.f
        ret = f["code"].pop()
        retline = f["lines"].pop() if f["lines"] else None
        f["code"] += self.new + [ret]
        if retline is not None:
            f["lines"] += [retline] * len(self.new) + [retline]
        self.new = []
