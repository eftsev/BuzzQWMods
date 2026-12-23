"""Skins experiment: unlock QW's hidden characters 34/36/39/44 and add UMQ models.

usage: skins_test.py <qw GLOBAL.PAK> <umq GLOBAL.PAK> <scripts archive>...
"""
import struct
import sys
import zipfile
import zlib

CHARS = [("VAMPIRE", "Vampire"), ("BALLERINA", "Ballerina"), ("GENERAL", "General"), ("RAZOR", "Razor")]
ROOT = "Global/GRAPHICS/BZ3_CONTESTANTS/BZ3_%s/%s%d.%s"
EXTS = ("ean", "ema", "emo", "esh", "ete")


# ---- Lua 5.1 big-endian: locate SETTABLE instructions in the main function
class R:
    def __init__(self, d):
        self.d, self.p = d, 12

    def u8(self):
        self.p += 1
        return self.d[self.p - 1]

    def i(self):
        self.p += 4
        return struct.unpack(">I", self.d[self.p - 4:self.p])[0]

    def s(self):
        n = self.i()
        v = self.d[self.p:self.p + n - 1] if n else None
        self.p += n
        return v

    def main(self):
        self.s(); self.i(); self.i(); self.p += 4
        n = self.i()
        code_at = self.p
        code = [self.i() for _ in range(n)]
        consts = []
        for _ in range(self.i()):
            t = self.u8()
            if t == 0: consts.append(None)
            elif t == 1: consts.append(self.u8())
            elif t == 3: self.p += 4; consts.append(0)
            else: consts.append(self.s())
        return code_at, code, consts


def patch_characterlist(data):
    code_at, code, consts = R(data).main()
    k_default, k_debug = consts.index(b"default") + 256, consts.index(b"debug") + 256
    out = bytearray(data)
    hits = {}
    for pc, ins in enumerate(code):
        if ins & 0x3F == 9:  # SETTABLE
            b = (ins >> 23) & 0x1FF
            if b in (k_default, k_debug):
                hits[b] = pc
    assert set(hits) == {k_default, k_debug}, hits
    for b, pc in hits.items():
        other = k_debug if b == k_default else k_default
        ins = (code[pc] & ~(0x1FF << 23)) | (other << 23)
        out[code_at + 4 * pc:code_at + 4 * pc + 4] = struct.pack(">I", ins)
    return bytes(out)


def replace_same_size(path, name, new):
    """Overwrite a stored entry in place (same size), fixing both CRC fields."""
    z = zipfile.ZipFile(path)
    info = z.getinfo(name)
    assert info.compress_type == 0 and info.file_size == len(new)
    cd_offset = z.start_dir
    with open(path, "r+b") as f:
        f.seek(info.header_offset)
        h = f.read(30)
        nl, el = struct.unpack("<HH", h[26:30])
        crc = zlib.crc32(new)
        f.seek(info.header_offset + 14); f.write(struct.pack("<I", crc))
        f.seek(info.header_offset + 30 + nl + el); f.write(new)
        # central directory record
        f.seek(cd_offset)
        cd = f.read()
        pos = 0
        while cd[pos:pos + 4] == b"PK\x01\x02":
            nl2, el2, cl2 = struct.unpack("<HHH", cd[pos + 28:pos + 34])
            if cd[pos + 46:pos + 46 + nl2].decode() == name:
                f.seek(cd_offset + pos + 16); f.write(struct.pack("<I", crc))
                break
            pos += 46 + nl2 + el2 + cl2
        else:
            raise SystemExit("central record not found: " + name)


def append_entries(path, entries):
    """Append stored entries (16-byte aligned data) and rewrite the central directory."""
    z = zipfile.ZipFile(path)
    existing = set(z.namelist())
    cd_offset = z.start_dir
    with open(path, "r+b") as f:
        f.seek(cd_offset)
        cd = f.read()
        eocd = cd.rindex(b"PK\x05\x06")
        old_cd, count = cd[:eocd], struct.unpack("<H", cd[eocd + 10:eocd + 12])[0]
        f.seek(cd_offset); f.truncate()
        pos = cd_offset
        new_cd = bytearray()
        for name, data in entries:
            assert name not in existing, name
            nb = name.encode()
            pad = (-(pos + 30 + len(nb))) % 16
            f.write(b"\0" * pad); pos += pad
            crc = zlib.crc32(data)
            lh = struct.pack("<IHHHHHIIIHH", 0x04034B50, 10, 0, 0, 0, 0, crc, len(data), len(data), len(nb), 0)
            f.write(lh + nb + data)
            new_cd += struct.pack("<IHHHHHHIIIHHHHHII", 0x02014B50, 20, 10, 0, 0, 0, 0, crc, len(data), len(data),
                                  len(nb), 0, 0, 0, 0, 0, pos) + nb
            pos += 30 + len(nb) + len(data)
        cd_start = pos
        f.write(old_cd + new_cd)
        total = count + len(entries)
        f.write(struct.pack("<IHHHHIIH", 0x06054B50, 0, 0, total, total, len(old_cd) + len(new_cd), cd_start, 0))


def esc_for(umq_emo, template):
    """QW keeps the PIP camera in a 128-byte .esc. Reuse a QW template, swap in the model's camera id."""
    marks = []
    at = umq_emo.find(b"\x45\xfa\x00\x00\x41\x20\x00\x00", 0x300)
    while at > 0:
        marks.append(at)
        at = umq_emo.find(b"\x45\xfa\x00\x00\x41\x20\x00\x00", at + 1)
    # the camera whose id is also in the node table near the header is the PIP camera
    ids = [umq_emo[m - 4:m] for m in marks if umq_emo.find(umq_emo[m - 4:m], 0x200, 0x400) > 0]
    assert len(ids) == 1, ("camera ids", ids)
    cam_id = ids[0]
    return template[:0x24] + cam_id + template[0x28:]


def main():
    qw, umq, scripts = sys.argv[1], sys.argv[2], sys.argv[3:]
    u = zipfile.ZipFile(umq)
    q = zipfile.ZipFile(qw)
    template = q.read(ROOT % ("YOGI", "Yogi", 1, "esc"))
    # sanity: the camera-id rule reproduces QW's own .esc for shared characters
    for up, cap in (("GRAN", "Gran"), ("MIME", "Mime"), ("KNIGHT", "Knight")):
        e = q.read(ROOT % (up, cap, 1, "esc"))
        assert esc_for(u.read(ROOT % (up, cap, 1, "emo")), template)[0x24:0x28] == e[0x24:0x28], up
    q.close()
    entries = []
    for up, cap in CHARS:
        for v in (1, 2, 3):
            for e in EXTS:
                entries.append((ROOT % (up, cap, v, e), u.read(ROOT % (up, cap, v, e))))
            entries.append((ROOT % (up, cap, v, "esc"), esc_for(u.read(ROOT % (up, cap, v, "emo")), template)))
    entries.sort()
    append_entries(qw, entries)
    print("added", len(entries), "files to", qw)
    for s in scripts:
        name = "Global/SCRIPTS/characterlist.clu"
        old = zipfile.ZipFile(s).read(name)
        replace_same_size(s, name, patch_characterlist(old))
        print("unlocked roster in", s)


if __name__ == "__main__":
    main()
