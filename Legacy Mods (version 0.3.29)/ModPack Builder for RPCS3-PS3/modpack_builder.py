"""ModPack Builder for RPCS3/PS3 (Buzz Mod Manager studio mod "modpack-builder").

Question Studio runs this script (mod.json "studioTool"):
    modpack_builder.py --list --root <BuzzPrepare folder>
        prints {"items": [{"id", "label", "checked", "note"}...]}: the game mods that can be packed
    modpack_builder.py --run --root <BuzzPrepare folder> --output <file.pkg> --items id,id,...
        prints JSON lines: {"progress": 0-100, "text": ...}, then {"done": true, "message": ..., "folder": ...}
        or {"error": ...}

It packs the chosen game mods (addons/<mod>/files, as the Mod Manager built them) for RPCS3 or a modded PS3:
  - a debug-type PKG that replaces the game update's archives in dev_hdd0/game/<title>/USRDIR/Patched: each is
    decrypted from the player's own copy, the mods' entries are added, and it is encrypted again exactly like the
    original (same NPD header, flags, block size and key);
  - "<name> - disc files": archives that exist only on the disc (new voice packs);
  - USRDIR/EBOOT.BIN in the PKG: the game's program with the EBOOT patches of mods that change it (mod.json
    "ps3"), as a debug SELF.
Standard library only; AES comes from Windows (bcrypt.dll), or from the "cryptography" package elsewhere.
"""
import argparse
import datetime
import hashlib
import hmac
import json
import os
import struct
import sys
import tempfile
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))


class Fail(Exception):
    pass


def emit(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


# ------------------------------------------------------------------ AES
class _CngAes:
    """AES-128 through Windows CNG (bcrypt.dll)."""

    def __init__(self):
        import ctypes
        self.c = ctypes
        self.b = ctypes.WinDLL("bcrypt")
        self.algs = {}
        for mode in ("ChainingModeECB", "ChainingModeCBC"):
            h = ctypes.c_void_p()
            if self.b.BCryptOpenAlgorithmProvider(ctypes.byref(h), ctypes.c_wchar_p("AES"), None, 0) != 0:
                raise OSError("BCryptOpenAlgorithmProvider failed")
            value = ctypes.create_unicode_buffer(mode)
            if self.b.BCryptSetProperty(h, ctypes.c_wchar_p("ChainingMode"), value, ctypes.sizeof(value), 0) != 0:
                raise OSError("BCryptSetProperty failed")
            self.algs[mode] = h
        self.res = ctypes.c_ulong()

    def _run(self, alg, key, data, iv, encrypt):
        c = self.c
        if not data:
            return b""
        k = c.c_void_p()
        kb = c.create_string_buffer(bytes(key), 16)
        if self.b.BCryptGenerateSymmetricKey(alg, c.byref(k), None, 0, kb, 16, 0) != 0:
            raise OSError("BCryptGenerateSymmetricKey failed")
        try:
            inb = c.create_string_buffer(bytes(data), len(data))
            out = c.create_string_buffer(len(data))
            ivb = c.create_string_buffer(bytes(iv), 16) if iv is not None else None
            fn = self.b.BCryptEncrypt if encrypt else self.b.BCryptDecrypt
            if fn(k, inb, len(data), None, ivb, 16 if iv is not None else 0, out, len(data), c.byref(self.res), 0) != 0:
                raise OSError("BCrypt AES failed")
            return out.raw
        finally:
            self.b.BCryptDestroyKey(k)

    def ecb(self, key, data, encrypt=True):
        return self._run(self.algs["ChainingModeECB"], key, data, None, encrypt)

    def cbc(self, key, iv, data, encrypt=True):
        return self._run(self.algs["ChainingModeCBC"], key, data, iv, encrypt)


class _PyCaAes:
    def __init__(self):
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
        self.Cipher, self.algorithms, self.modes = Cipher, algorithms, modes

    def ecb(self, key, data, encrypt=True):
        c = self.Cipher(self.algorithms.AES(bytes(key)), self.modes.ECB())
        x = c.encryptor() if encrypt else c.decryptor()
        return x.update(bytes(data)) + x.finalize()

    def cbc(self, key, iv, data, encrypt=True):
        c = self.Cipher(self.algorithms.AES(bytes(key)), self.modes.CBC(bytes(iv)))
        x = c.encryptor() if encrypt else c.decryptor()
        return x.update(bytes(data)) + x.finalize()


def _make_aes():
    if os.name == "nt":
        try:
            return _CngAes()
        except OSError:
            pass
    try:
        return _PyCaAes()
    except ImportError:
        raise Fail("No AES available: on this system the Python package \"cryptography\" is needed "
                   "(pip install cryptography).")


AES = None


def aes():
    global AES
    if AES is None:
        AES = _make_aes()
        if AES.ecb(bytes.fromhex("000102030405060708090a0b0c0d0e0f"),
                   bytes.fromhex("00112233445566778899aabbccddeeff")) != bytes.fromhex("69c4e0d86a7b0430d8cdb78070b4c55a"):
            raise Fail("Internal error: AES self-test failed.")
    return AES


def xor(a, b):
    return (int.from_bytes(a, "big") ^ int.from_bytes(b[:len(a)], "big")).to_bytes(len(a), "big")


def _shift(block):
    v = (int.from_bytes(block, "big") << 1) & ((1 << 128) - 1)
    if block[0] & 0x80:
        v ^= 0x87
    return v.to_bytes(16, "big")


def cmac(key, msg):
    a = aes()
    k1 = _shift(a.ecb(key, bytes(16)))
    if msg and len(msg) % 16 == 0:
        m = msg[:-16] + xor(msg[-16:], k1)
    else:
        k2 = _shift(k1)
        p = msg + b"\x80" + bytes((15 - len(msg) % 16) % 16)
        m = p[:-16] + xor(p[-16:], k2)
    return a.cbc(key, bytes(16), m)[-16:]


# ------------------------------------------------------------------ NPD (SDAT / EDAT)
H = bytes.fromhex
SDAT_KEY = H("0d655ef8e674a98ab8505cfa7d012933")  # published platform constants
EDAT_KEY = [H("be959ca8308defa2e5e180c63712a9ae"), H("4ca9c14b01c95309969bec68aa0bc081")]
OMAC_KEY_2 = H("6ba52976efda16ef3c339fb2971e256b")
SDAT_FLAG, COMPRESSED, ENC_KEY, F10, F20, DEBUG = 0x01000000, 0x1, 0x8, 0x10, 0x20, 0x80000000


class Npd:
    def __init__(self, data):
        if len(data) < 0x100 or data[:4] != b"NPD\0":
            raise Fail("Not an SDAT/EDAT file.")
        self.version, self.license = struct.unpack(">II", data[4:12])
        self.content_id = data[0x10:0x40]
        self.digest, self.dev = data[0x40:0x50], data[0x60:0x70]
        self.flags, self.bs, self.size = struct.unpack(">IIQ", data[0x80:0x90])
        if self.flags & (COMPRESSED | DEBUG):
            raise Fail("Compressed or debug SDAT/EDAT files are not supported.")
        if not self.bs or self.bs % 16 or self.bs > 16 << 20:
            raise Fail("Damaged SDAT/EDAT header.")
        self.ms = 0x20 if self.flags & F20 else 0x10
        self.blocks = (self.size + self.bs - 1) // self.bs
        self.erk = EDAT_KEY[1 if self.version == 4 else 0]
        self.iv = bytes(16) if self.version <= 1 else self.digest

    def block_len(self, i):
        return self.bs if (i + 1 < self.blocks or self.size % self.bs == 0) else self.size % self.bs

    def keys(self, key, i):
        a = aes()
        seed = (self.dev[:12] if self.version > 1 else bytes(12)) + struct.pack(">I", i)
        bk = a.ecb(key, seed)
        hs = a.ecb(key, bk) if self.flags & F10 else bk
        if self.flags & ENC_KEY:
            return a.ecb(self.erk, bk, False), a.ecb(self.erk, hs, False)
        return bk, hs

    def mac(self, hk, data):
        if not self.flags & F10:
            return cmac(hk, data)
        return hmac.new(hk + (bytes(4) if self.flags & F20 else b""), data, hashlib.sha1).digest()

    def header_key(self, key):
        return aes().ecb(self.erk, key, False) if self.flags & ENC_KEY else key

    def encrypted_size(self):
        return 0x100 + sum(self.ms + ((self.block_len(i) + 15) & ~15) for i in range(self.blocks))


def decrypt_npd(data, key):
    n = Npd(data)
    out = bytearray()
    lead = n.flags & F20
    for i in range(n.blocks):
        ma = 0x100 + i * (n.ms + n.bs) if lead else 0x100 + i * n.ms
        da = ma + n.ms if lead else 0x100 + n.blocks * n.ms + i * n.bs
        ln = n.block_len(i)
        pad = (ln + 15) & ~15
        meta, enc = data[ma:ma + n.ms], data[da:da + pad]
        if len(meta) != n.ms or len(enc) != pad:
            raise Fail("The SDAT/EDAT file is cut short.")
        ck, hk = n.keys(key, i)
        expected = xor(meta[:16], meta[16:32]) if n.ms == 0x20 else meta[:16]
        if n.mac(hk, enc)[:16] != expected:
            raise Fail("The SDAT/EDAT file is damaged or the key is wrong (block %d)." % i)
        out += aes().cbc(ck, n.iv, enc, False)[:ln]
    return bytes(out)


def encrypt_npd(template, plain, key):
    header = bytearray(template[:0x100])
    header[0x88:0x90] = struct.pack(">Q", len(plain))
    n = Npd(bytes(header))
    metas, datas, body = [], [], []
    for i in range(n.blocks):
        chunk = plain[i * n.bs:(i + 1) * n.bs]
        chunk += bytes((16 - len(chunk) % 16) % 16)
        ck, hk = n.keys(key, i)
        enc = aes().cbc(ck, n.iv, chunk, True)
        mac = n.mac(hk, enc)
        if n.ms == 0x20:
            # Stored hash = xor of the halves; the second half starts with the rest of the 20-byte HMAC.
            second = mac[16:20] + bytes(12)
            meta = xor(mac[:16], second) + second
        else:
            meta = mac[:16]
        metas.append(meta)
        if n.flags & F20:
            body += [meta, enc]
        else:
            datas.append(enc)
    if not n.flags & F20:
        body = metas + datas
    hk = n.header_key(key)
    header[0x90:0xA0] = cmac(hk, b"".join(metas))
    header[0xA0:0xB0] = cmac(hk, bytes(header[:0xA0]))
    tail = template[Npd(template).encrypted_size():]  # the packager's tag ("SDATA 2.7.0.W"), as in the original
    if not (tail.startswith(b"SDATA") or tail.startswith(b"EDATA")):
        tail = b""
    return bytes(header) + b"".join(body) + tail


# ------------------------------------------------------------------ ELF (the game's EBOOT)
def segments(elf):
    if elf[:4] != b"\x7fELF" or elf[4] != 2 or elf[5] != 2:
        raise Fail("The game's EBOOT.elf is not a PS3 executable.")
    phoff = struct.unpack(">Q", elf[0x20:0x28])[0]
    phentsize, phnum = struct.unpack(">HH", elf[0x36:0x3A])
    out = []
    for i in range(phnum):
        p = elf[phoff + i * phentsize:phoff + i * phentsize + 56]
        t, fl, off, va, pa, fsz, msz, al = struct.unpack(">IIQQQQQQ", p)
        out.append((t, fl, off, va, fsz, msz))
    return out


def ppu_hash(elf):
    """RPCS3's executable hash: per program header p_type, p_flags; for LOAD with memsz also vaddr, memsz, bytes."""
    sha = hashlib.sha1()
    for t, fl, off, va, fsz, msz in segments(elf):
        sha.update(struct.pack(">II", t, fl))
        if t == 1 and msz:
            sha.update(struct.pack(">QQ", va, msz))
            sha.update(elf[off:off + fsz])
    return "PPU-" + sha.hexdigest()


def debug_self(elf, content_id):
    """The game's program as a debug ("fake") SELF: a standard SCE header (key revision 0x8000: not encrypted,
    no metadata) followed by the whole ELF, each segment found through the segment table. RPCS3 boots it in
    place of the update's EBOOT.BIN (unself.cpp: "Debug/Fake SELF: data is not encrypted, read directly"), and
    BuzzSetup's own reader (ps3_crypto.py) accepts it, which the builder uses to check it."""
    if elf[:7] != b"\x7fELF\x02\x02\x01":
        raise Fail("The game's EBOOT.elf is not a PS3 executable.")
    phoff, shoff = struct.unpack(">QQ", elf[0x20:0x30])
    phentsize, phnum, shentsize, shnum = struct.unpack(">HHHH", elf[0x36:0x3E])
    if phentsize != 56 or (shnum and shentsize != 64):
        raise Fail("The game's EBOOT.elf has unusual header tables.")
    phdrs = elf[phoff:phoff + 56 * phnum]
    shdrs = elf[shoff:shoff + 64 * shnum] if shnum and shoff + 64 * shnum <= len(elf) else b""
    align = lambda n, a=16: (n + a - 1) // a * a
    app_off, elf_off = 0x70, 0x90
    phdr_off = elf_off + 0x40
    shdr_off = align(phdr_off + len(phdrs))
    seg_off = align(shdr_off + len(shdrs))
    ver_off = seg_off + 0x20 * phnum
    ctrl_off = ver_off + 0x10
    control = (struct.pack(">IIQ", 1, 0x30, 1) + bytes(0x20) +                    # control flags
               struct.pack(">IIQ", 3, 0x90, 0) +                                  # NPDRM: free license, executable
               struct.pack(">4sIII", b"NPD\0", 1, 3, 1) + content_id.ljust(0x30, b"\0")[:0x30] + bytes(0x40))
    header_size = align(ctrl_off + len(control), 0x80)
    segs = b""
    for i in range(phnum):
        _, _, off, _, _, filesz, _, _ = struct.unpack(">IIQQQQQQ", phdrs[i * 56:i * 56 + 56])
        segs += struct.pack(">QQIIQ", header_size + off if filesz else 0, filesz, 1, 0, 2)  # plain, not encrypted
    out = bytearray(header_size)
    struct.pack_into(">4sIHHIQQ", out, 0, b"SCE\0", 2, 0x8000, 1, 0, header_size, len(elf))
    struct.pack_into(">10Q", out, 0x20, 3, app_off, elf_off, phdr_off, header_size + shoff if shdrs else 0,
                     seg_off, ver_off, ctrl_off, len(control), 0)
    struct.pack_into(">QIIQ", out, app_off, 0x1010000001000003, 0x01000002, 8, 0x0001000000000000)  # NPDRM app
    out[elf_off:elf_off + 0x40] = elf[:0x40]
    out[phdr_off:phdr_off + len(phdrs)] = phdrs
    out[shdr_off:shdr_off + len(shdrs)] = shdrs
    out[seg_off:seg_off + len(segs)] = segs
    struct.pack_into(">IIII", out, ver_off, 1, 1, 0x10, 0)
    out[ctrl_off:ctrl_off + len(control)] = control
    return bytes(out) + elf


def check_debug_self(self_data, elf, runtime):
    """Reads the SELF back with BuzzSetup's own reader (build-files/launcher/ps3_crypto.py) when it is there,
    otherwise with the same rules, and compares every segment with the patched ELF."""
    phoff = struct.unpack(">Q", elf[0x20:0x28])[0]
    phnum = struct.unpack(">H", elf[0x38:0x3A])[0]
    rebuilt = None
    reader = os.path.join(os.path.dirname(os.path.dirname(runtime)), "build-files", "launcher", "ps3_crypto.py")
    if os.path.isfile(reader):
        import importlib.util
        spec = importlib.util.spec_from_file_location("buzz_ps3_crypto", reader)
        mod = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(mod)
            rebuilt = mod.CertifiedFile(self_data, None).elf()
        except ImportError:
            rebuilt = None
    header_size = struct.unpack(">Q", self_data[0x10:0x18])[0]
    seg_off = struct.unpack(">Q", self_data[0x20 + 5 * 8:0x20 + 6 * 8])[0]
    for i in range(phnum):
        _, _, off, _, _, filesz, _, _ = struct.unpack(">IIQQQQQQ", elf[phoff + i * 56:phoff + i * 56 + 56])
        s_off, s_size, comp, _, enc = struct.unpack(">QQIIQ", self_data[seg_off + i * 32:seg_off + i * 32 + 32])
        want = elf[off:off + filesz]
        if s_size != filesz or comp != 1 or enc != 2 or self_data[s_off:s_off + s_size] != want or \
                (rebuilt is not None and rebuilt[off:off + filesz] != want):
            raise Fail("Internal error: the patched EBOOT didn't verify (segment %d)." % i)
    if self_data[header_size:] != elf:
        raise Fail("Internal error: the patched EBOOT didn't verify.")
    return rebuilt is not None


def elf_offset(elf, vaddr, size=4):
    for t, fl, off, va, fsz, msz in segments(elf):
        if t == 1 and va <= vaddr and vaddr + size <= va + fsz:
            return off + vaddr - va
    return -1


# Remembered per user, outside the mod's folder (the key comes from the player's own EBOOT; it isn't shared).
CACHE = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "BuzzModPackBuilder", "cache.json")


def find_klicensee(data, elf, progress):
    """A free EDAT's klicensee is the title's own, kept in its EBOOT: the 16 bytes for which
    dev_hash = CMAC(klic ^ NP_OMAC_KEY_2, header[0:0x60])."""
    n = Npd(data)
    header = data[:0x60]
    cid = n.content_id.rstrip(b"\0").decode("latin-1")
    try:
        cached = bytes.fromhex(json.load(open(CACHE, encoding="utf-8")).get("klicensee", {}).get(cid, ""))
    except (OSError, ValueError):
        cached = b""
    if len(cached) == 16 and cmac(xor(cached, OMAC_KEY_2), header) == n.dev:
        return cached
    a = aes()
    tried = set()
    spans = [(off, off + fsz) for t, fl, off, va, fsz, msz in segments(elf) if t == 1 and fsz >= 16]
    total = sum(e - s for s, e in spans) or 1
    for step, phase in ((8, 0), (8, 4)):  # 8-aligned first (the usual place), then the rest
        done = 0
        for s, e in spans:
            for at in range(s + phase, e - 15, step):
                cand = elf[at:at + 16]
                if cand in tried:
                    continue
                tried.add(cand)
                k = xor(cand, OMAC_KEY_2)
                l = a.ecb(k, bytes(16))
                k1 = _shift(l)
                if a.cbc(k, bytes(16), header[:0x50] + xor(header[0x50:0x60], k1))[-16:] == n.dev:
                    try:
                        store = json.load(open(CACHE, encoding="utf-8"))
                    except (OSError, ValueError):
                        store = {}
                    store.setdefault("klicensee", {})[cid] = cand.hex()
                    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
                    with open(CACHE, "w", encoding="utf-8") as f:
                        json.dump(store, f, indent=2)
                    return cand
                done += step
                if done % (1 << 18) == 0:
                    progress("Finding the update's key in the game's EBOOT (once)… %d%%"
                             % (50 * done // total + (50 if phase else 0)))
    raise Fail("The key of the update file %s was not found in the game's EBOOT. Prepare the game again with "
               "BuzzSetup (with its update)." % cid)


def npd_key(data, elf_loader, progress):
    n = Npd(data)
    if n.flags & SDAT_FLAG:
        return xor(n.dev, SDAT_KEY)
    if n.license & 3 != 3:
        raise Fail("This EDAT needs a purchased license; only free update files can be packed.")
    return find_klicensee(data, elf_loader(), progress)


# ------------------------------------------------------------------ stored ZIP (Buzz PAK)
def read_zip(data, label):
    eocd = data.rfind(b"PK\x05\x06", max(0, len(data) - 65558))
    if eocd < 0 or eocd + 22 > len(data):
        raise Fail("%s is damaged (no ZIP directory)." % label)
    size, stored = struct.unpack("<II", data[eocd + 12:eocd + 20])
    start = eocd - size
    if start < 0:
        raise Fail("%s is damaged (ZIP directory)." % label)
    records, pos, directory = [], 0, data[start:eocd]
    while pos + 46 <= len(directory) and directory[pos:pos + 4] == b"PK\x01\x02":
        n, x, c = struct.unpack("<HHH", directory[pos + 28:pos + 34])
        length = 46 + n + x + c
        records.append([directory[pos + 46:pos + 46 + n].decode("utf-8"), directory[pos:pos + length]])
        pos += length
    return {"data": bytearray(data[:start]), "records": records, "shift": start - stored}


def zip_put(z, entries, label):
    """Adds or replaces entries like the Mod Manager (and the game's own archives): data 16-byte aligned and
    appended, the central directory rewritten in order, new names at the end."""
    out, records, shift = z["data"], z["records"], z["shift"]
    index = {r[0]: i for i, r in enumerate(records)}
    for name in sorted(entries):
        data = entries[name]
        nb = name.encode("utf-8")
        out += bytes((16 - (len(out) + 30 + len(nb)) % 16) % 16)
        header = len(out)
        crc = zlib.crc32(data) & 0xFFFFFFFF
        out += struct.pack("<IHHHHHIIIHH", 0x04034B50, 10, 0, 0, 0, 0, crc, len(data), len(data), len(nb), 0)
        out += nb + data
        rec = struct.pack("<IHHHHHHIIIHHHHHII", 0x02014B50, 20, 10, 0, 0, 0, 0, crc, len(data), len(data),
                          len(nb), 0, 0, 0, 0, 0, header - shift) + nb
        if name in index:
            records[index[name]][1] = rec
        else:
            index[name] = len(records)
            records.append([name, rec])
        if len(out) - shift > 0xFFFFFFF0:
            raise Fail("%s would grow past 4 GB." % label)
    directory = b"".join(r[1] for r in records)
    end = struct.pack("<IHHHHIIH", 0x06054B50, 0, 0, len(records), len(records), len(directory), len(out) - shift, 0)
    return bytes(out) + directory + end


# ------------------------------------------------------------------ PS3 package (debug type)
def write_pkg(path, content_id, items, progress):
    """items: (name, file path or None for a folder, size). Debug packages are encrypted with a SHA-1 keystream
    from the header's QA digest; RPCS3 and custom firmware/HEN install them without signatures."""
    table_size = 32 * len(items)
    names, name_at = b"", []
    for name, _, _ in items:
        name_at.append(table_size + len(names))
        names += name + bytes((16 - len(name) % 16) % 16)
    cursor = table_size + len(names)
    qa = hashlib.sha1(content_id)
    data_at = []
    for name, src, size in items:
        data_at.append(cursor)
        cursor += (size + 15) & ~15
        qa.update(name + struct.pack(">Q", size))
    data_size = cursor
    table = b""
    for i, (name, src, size) in enumerate(items):
        kind = 0x80000000 | (4 if src is None else 3)  # 3 file, 4 folder; 0x80000000 overwrite
        table += struct.pack(">IIQQII", name_at[i], len(name), 0 if src is None else data_at[i], size, kind, 0)
    qa.update(datetime.datetime.now(datetime.timezone.utc).isoformat().encode())
    qa = qa.digest()[:16]

    meta_offset, data_offset, trailer = 0xC0, 0x140, 0x60
    total = data_offset + data_size + trailer
    meta = struct.pack(">III", 1, 4, 3) + struct.pack(">III", 2, 4, 4) + struct.pack(">IIQ", 4, 8, total)
    header = bytearray(0xC0)
    header[0:4] = b"\x7fPKG"
    struct.pack_into(">HHIIIIQQQ", header, 4, 0x0000, 0x0001, meta_offset, 3, len(meta), len(items), total,
                     data_offset, data_size)
    header[0x30:0x30 + len(content_id)] = content_id
    header[0x60:0x70] = qa
    header[0x80:0x90] = hashlib.sha1(bytes(header[:0x80])).digest()[:16]

    base = hashlib.sha1(qa[:8] * 2 + qa[8:] * 2 + bytes(24))
    state = {"block": 0}

    def encrypt(chunk):
        # chunk length is a multiple of 16
        first = state["block"]
        count = len(chunk) // 16
        stream = bytearray(len(chunk))
        for i in range(count):
            h = base.copy()
            h.update((first + i).to_bytes(8, "big"))
            stream[i * 16:i * 16 + 16] = h.digest()[:16]
        state["block"] += count
        return xor(chunk, bytes(stream))

    tmp = path + ".part"
    file_hash = hashlib.sha1()
    written = 0
    with open(tmp, "wb") as out:
        def put(b):
            out.write(b)
            file_hash.update(b)
        put(bytes(header))
        put(meta)
        put(bytes(data_offset - meta_offset - len(meta)))
        put(encrypt(table + names))
        for name, src, size in items:
            if src is None:
                continue
            with open(src, "rb") as f:
                left = size
                while left:
                    chunk = f.read(min(left, 1 << 20))
                    if not chunk:
                        raise Fail("Can't read %s." % src)
                    left -= len(chunk)
                    if not left:
                        chunk += bytes((16 - len(chunk) % 16) % 16)
                    put(encrypt(chunk))
                    written += len(chunk)
                    progress(written, data_size)
        out.write(file_hash.digest() + bytes(trailer - 20))
    os.replace(tmp, path)


# ------------------------------------------------------------------ the BuzzPrepare folder
DISC_GAME = "disc/PS3_GAME/USRDIR/GAME/"


def read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def find_title(runtime):
    games = os.path.join(runtime, "dev_hdd0", "game")
    if os.path.isdir(games):
        for name in sorted(os.listdir(games)):
            if os.path.isdir(os.path.join(games, name, "USRDIR", "Patched")):
                return name
    return ""


def update_archive_for(patched, disc_archive):
    base = os.path.splitext(disc_archive)[0]
    for ext in (".SDAT", ".EDAT"):
        if os.path.isfile(os.path.join(patched, base + ext)):
            return base + ext
    return ""


def game_languages(runtime, patched):
    """Languages this edition of the game has: a <LANG>.PAK on the disc or a <LANG>.EDAT in the update."""
    langs = set()
    disc = os.path.join(runtime, *DISC_GAME.split("/"))
    for folder, ext in ((disc, ".PAK"), (patched, ".EDAT")):
        if folder and os.path.isdir(folder):
            for name in os.listdir(folder):
                base, e = os.path.splitext(name)
                if e.upper() == ext and len(base) == 3 and base.isalpha():
                    langs.add(base.upper())
    return langs


def redirect_entry(entry, patched, langs):
    """For a file of a disc-only archive (e.g. a new voice pack, CHRSNDnn.PAK): the update archive that can hold it.
    The game finds files by path in every archive it has mounted (the update's EDATs included), so a voice file
    "GRC/Audio/..." works from GRC.EDAT. Returns (archive, None), (None, "skip") for a language this edition doesn't
    have, or (None, None) when it has to stay on the disc."""
    lang = entry.split("/", 1)[0].upper()
    if len(lang) == 3 and lang.isalpha():
        if patched and os.path.isfile(os.path.join(patched, lang + ".EDAT")):
            return lang + ".EDAT", None
        if lang not in langs:
            return None, "skip"
    return None, None


def scan_mods(root):
    addons = os.path.join(root, "addons")
    enabled = read_json(os.path.join(addons, "addons.json")).get("enabled", [])
    runtime = os.path.join(root, "game", "runtime")
    title = find_title(runtime)
    patched = os.path.join(runtime, "dev_hdd0", "game", title, "USRDIR", "Patched") if title else ""
    mods = []
    for folder in sorted(os.listdir(addons)) if os.path.isdir(addons) else []:
        d = os.path.join(addons, folder)
        j = read_json(os.path.join(d, "mod.json"))
        mid = j.get("id", "")
        if not mid or j.get("type") == "studio":
            continue
        files = os.path.join(d, "files")
        has_files = os.path.isdir(files) and any(fs for _, _, fs in os.walk(files))
        has_patch = bool(j.get("ps3", {}).get("patches"))
        if not (has_files or has_patch):
            continue
        needs_disc = False
        disc = os.path.join(files, *DISC_GAME.split("/"))
        if os.path.isdir(disc):
            langs = game_languages(runtime, patched)
            for a in os.listdir(disc):
                if patched and update_archive_for(patched, a):
                    continue
                for dp, _, fs in os.walk(os.path.join(disc, a)):
                    rel = os.path.relpath(dp, os.path.join(disc, a)).replace("\\", "/")
                    if fs and redirect_entry((rel + "/x") if rel != "." else "x", patched, langs) == (None, None):
                        needs_disc = True
                        break
                if needs_disc:
                    break
        mods.append({"id": mid, "name": j.get("name", mid), "version": j.get("version", ""), "dir": d, "json": j,
                     "on": mid in enabled, "has_patch": has_patch, "needs_disc": needs_disc,
                     "order": enabled.index(mid) if mid in enabled else 100000 + len(mods)})
    mods.sort(key=lambda m: m["order"])
    return mods


def list_items(root):
    items = []
    for m in scan_mods(root):
        notes = []
        if m["has_patch"]:
            notes.append("changes the game's program: the patched program goes in the PKG (EBOOT.BIN)")
        if m["needs_disc"]:
            notes.append("some files can't go in a PKG: saved in a \"disc files\" folder next to it, to copy into "
                         "the game's folder")
        if not m["on"]:
            notes.append("off in the Mod Manager")
        label = m["name"] + (" " + m["version"] if m["version"] else "")
        items.append({"id": m["id"], "label": label, "checked": m["on"], "note": "; ".join(notes)})
    return items


def created_by_mod(mod_dir, rel, runtime):
    for a in read_json(os.path.join(mod_dir, "applied.json")).get("archives", []):
        if a.get("path", "").lower() == rel.lower():
            return bool(a.get("created"))
    return not os.path.exists(os.path.join(runtime, rel))


def read_bytes(path):
    with open(path, "rb") as f:
        return f.read()


def add_entry(target, archive, entry, src, mod):
    entries = target.setdefault(archive, {})
    old = entries.get(entry)
    if old and old[1] != mod and read_bytes(old[0]) != read_bytes(src):
        raise Fail("%s and %s both change %s in %s, so they can't be packed together. Leave one of them out."
                   % (old[1], mod, entry, archive))
    entries[entry] = (src, mod)


def yaml_quote(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def build(root, ids, pkg_path, progress):
    progress(0, "Reading the mods…")
    runtime = os.path.join(root, "game", "runtime")
    title = find_title(runtime)
    if not title:
        raise Fail("This BuzzPrepare folder has no prepared game with its update (game\\runtime\\dev_hdd0\\game\\"
                   "<title>\\USRDIR\\Patched). Prepare Buzz! Quiz World with BuzzSetup first.")
    patched = os.path.join(runtime, "dev_hdd0", "game", title, "USRDIR", "Patched")
    elf_cache = {}

    def elf():
        if "elf" not in elf_cache:
            elf_cache["elf"] = read_bytes(os.path.join(runtime, "EBOOT.elf"))
        return elf_cache["elf"]

    mods = [m for m in scan_mods(root) if m["id"] in ids]
    if not mods:
        raise Fail("Choose at least one mod.")
    out_dir = os.path.dirname(os.path.abspath(pkg_path))
    base = os.path.splitext(os.path.basename(pkg_path))[0]
    result = {"pkg": "", "disc": "", "patch": "", "notes": []}

    # Every built entry: update archives (the mods' Patched/*.dec and the disc archives the update overrides)
    # and disc-only archives.
    from_update, from_disc, disc_only = {}, {}, {}
    langs = game_languages(runtime, patched)
    moved, skipped_lang = {}, set()
    hdd = "dev_hdd0/game/%s/USRDIR/Patched/" % title
    for m in mods:
        files = os.path.join(m["dir"], "files")
        for dp, _, fs in os.walk(files):
            for fn in fs:
                src = os.path.join(dp, fn)
                rel = os.path.relpath(src, files).replace("\\", "/")
                if rel.lower().startswith(hdd.lower()):
                    archive, _, entry = rel[len(hdd):].partition("/")
                    if entry and archive.lower().endswith(".dec"):
                        add_entry(from_update, archive[:-4], entry, src, m["name"])
                elif rel.lower().startswith(DISC_GAME.lower()):
                    archive, _, entry = rel[len(DISC_GAME):].partition("/")
                    if not entry:
                        continue
                    update = update_archive_for(patched, archive)
                    if update:
                        add_entry(from_disc, update, entry, src, m["name"])
                    else:
                        if not created_by_mod(m["dir"], DISC_GAME + archive, runtime):
                            raise Fail("%s changes the disc archive %s, which a package can't replace. Leave it out."
                                       % (m["name"], archive))
                        target, why = redirect_entry(entry, patched, langs)
                        if target:
                            add_entry(from_disc, target, entry, src, m["name"])
                            moved.setdefault(archive, set()).add(target)
                        elif why == "skip":
                            skipped_lang.add(entry.split("/", 1)[0].upper())
                        else:
                            add_entry(disc_only, archive, entry, src, m["name"])

    if moved:
        result["notes"].append("%s: in the PKG (inside %s), so no disc files are needed for them."
                               % (", ".join(sorted(moved)), ", ".join(sorted(set().union(*moved.values())))))
    if skipped_lang:
        result["notes"].append("Left out (this edition of the game has no such language): %s."
                               % ", ".join(sorted(skipped_lang)))
    temp = tempfile.TemporaryDirectory(prefix=".modpack-", dir=out_dir)
    items, shadowed = [], 0
    archives = sorted(set(from_update) | set(from_disc), key=str.lower)
    for i, archive in enumerate(archives):
        progress(5 + 55 * i // max(1, len(archives)), "Packing %s…" % archive)
        original = read_bytes(os.path.join(patched, archive))
        key = npd_key(original, elf, lambda text: progress(5 + 55 * i // max(1, len(archives)), text))
        z = read_zip(decrypt_npd(original, key), archive)
        present = {r[0] for r in z["records"]}
        put = {e: read_bytes(s) for e, (s, _) in from_update.get(archive, {}).items()}
        for e, (s, _) in from_disc.get(archive, {}).items():
            if e in put:
                continue
            if e in present:  # the update already overrides this disc file
                shadowed += 1
                continue
            put[e] = read_bytes(s)
        if not put:
            continue
        encrypted = encrypt_npd(original, zip_put(z, put, archive), key)
        path = os.path.join(temp.name, archive)
        with open(path, "wb") as f:
            f.write(encrypted)
        items.append((("USRDIR/Patched/" + archive).encode(), path, len(encrypted)))
    if shadowed:
        result["notes"].append("%d disc file(s) left out: the game update already replaces them, so the game doesn't "
                               "use them (in the Recomp either)." % shadowed)

    # Mods that change the game's program (mod.json "ps3" patches): the patched EBOOT goes in the PKG as
    # USRDIR/EBOOT.BIN (a debug SELF), in place of the update's. No separate RPCS3 patch file is needed.
    patched_elf = None
    for m in mods:
        ps3 = m["json"].get("ps3", {})
        if not ps3.get("patches"):
            continue
        if patched_elf is None:
            patched_elf = bytearray(elf())
        for p in ps3["patches"]:
            try:
                address, orig, value = (int(p[k], 16) for k in ("address", "original", "value"))
            except (KeyError, ValueError, TypeError):
                raise Fail("%s: its mod.json has an unsupported \"ps3\" patch." % m["name"])
            if p.get("type") != "be32":
                raise Fail("%s: its mod.json has an unsupported \"ps3\" patch." % m["name"])
            at = elf_offset(elf(), address)
            if at < 0 or struct.unpack(">I", elf()[at:at + 4])[0] != orig:
                raise Fail("%s: the game's EBOOT doesn't have the expected instruction at 0x%X. It was made for another "
                           "game version." % (m["name"], address))
            struct.pack_into(">I", patched_elf, at, value)
        result["eboot_mods"] = result.get("eboot_mods", []) + [m["name"]]
    if patched_elf is not None:
        progress(62, "Patching the game's program (EBOOT.BIN)…")
        update_cid = b""
        for name in sorted(os.listdir(patched)):
            if name.upper().endswith(".EDAT"):
                update_cid = read_bytes(os.path.join(patched, name))[0x10:0x40].rstrip(b"\0")
                break
        eboot = debug_self(bytes(patched_elf), update_cid or ("EP9000-%s_00-BUZZMODPACK00001" % title).encode())
        reread = check_debug_self(eboot, bytes(patched_elf), runtime)
        path = os.path.join(temp.name, "EBOOT.BIN")
        with open(path, "wb") as f:
            f.write(eboot)
        items.append((b"USRDIR/EBOOT.BIN", path, len(eboot)))
        result["eboot_hash"] = ppu_hash(bytes(patched_elf))
        result["notes"].append("%s: the game's program is patched and in the PKG (USRDIR/EBOOT.BIN, a debug SELF; "
                               "checked%s)." % (", ".join(result["eboot_mods"]),
                                                " with BuzzSetup's own reader" if reread else ""))

    # Disc-only archives (new voice packs).
    if disc_only:
        result["disc"] = os.path.join(out_dir, base + " - disc files")
        game = os.path.join(result["disc"], "PS3_GAME", "USRDIR", "GAME")
        os.makedirs(game, exist_ok=True)
        for n, (archive, entries) in enumerate(sorted(disc_only.items())):
            progress(64 + 10 * n // len(disc_only), "Writing %s…" % archive)
            data = zip_put({"data": bytearray(), "records": [], "shift": 0},
                           {e: read_bytes(s) for e, (s, _) in entries.items()}, archive)
            with open(os.path.join(game, archive), "wb") as f:
                f.write(data)

    # The package.
    if items:
        progress(75, "Writing the PKG…")
        all_items = [(b"USRDIR", None, 0), (b"USRDIR/Patched", None, 0)] + items
        write_pkg(pkg_path, ("EP9000-%s_00-BUZZMODPACK00001" % title).encode(), all_items,
                  lambda done, total: progress(75 + 20 * done // max(1, total), "Writing the PKG…"))
        result["pkg"] = pkg_path
    else:
        result["notes"].append("No PKG was needed: the chosen mods don't change the game's archives.")
    temp.cleanup()

    # Instructions next to the outputs.
    readme = ["Buzz! Quiz World mod pack, made by Question Studio's ModPack Builder on %s." %
              datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), "", "Mods:"]
    readme += ["  - %s %s" % (m["name"], m["version"]) for m in mods]
    if result["notes"]:
        readme += ["", "Notes:"] + ["  - " + n for n in result["notes"]]
    readme += ["", "BEFORE YOU START",
               "  The game (%s) needs its official update (v1.02) installed first: the PKG replaces files of that "
               "update." % title, ""]
    if result["pkg"]:
        readme += ["PKG (%s)" % os.path.basename(pkg_path),
                   "  RPCS3: File > Install Packages/Raps/Edats, pick the PKG.",
                   "  PS3 (custom firmware or HEN): copy it to a USB stick and install it with the Package Manager.",
                   "  To remove the mods, reinstall the official update.", ""]
    if result["disc"]:
        owners = sorted(disc_only)
        readme += ["DISC FILES (%s)" % os.path.basename(result["disc"]),
                   "  New voice packs (%s) that the game reads from the disc folder only." % ", ".join(owners),
                   "  RPCS3: copy the PS3_GAME folder inside it over the game's PS3_GAME folder (right-click the game "
                   "> Open Install Folder shows where it is).",
                   "  PS3: copy it the same way into your disc backup's folder (a real disc can't be changed).", ""]
    if result.get("eboot_mods"):
        readme += ["GAME PROGRAM (inside the PKG)",
                   "  %s change the game's program, so the PKG also replaces the update's EBOOT.BIN with a patched "
                   "copy (a debug SELF: not encrypted, no keys needed)." % ", ".join(result["eboot_mods"]),
                   "  RPCS3: nothing else to do. Its log shows the new \"PPU executable hash\": %s (RPCS3 compiles the "
                   "program again on the first start)." % result["eboot_hash"],
                   "  If you made an RPCS3 patch file with an older version of this builder, untick it in Manage > "
                   "Game Patches: it isn't needed any more.",
                   "  PS3: a debug SELF only runs on firmware that allows them (e.g. debug/fself-enabled CFW); not "
                   "tested yet.",
                   "  To undo, reinstall the official update.", ""]
    result["readme"] = os.path.join(out_dir, base + " - README.txt")
    with open(result["readme"], "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(readme))
    progress(100, "Done.")
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--root", required=True)
    ap.add_argument("--output")
    ap.add_argument("--items", default="")
    args = ap.parse_args()
    try:
        if args.list:
            emit({"items": list_items(args.root)})
            return 0
        if not args.output:
            raise Fail("No output file.")
        ids = [i for i in args.items.split(",") if i]
        last = {"p": -1, "t": None}

        def progress(p, text):
            if p != last["p"] or text != last["t"]:
                last["p"], last["t"] = p, text
                emit({"progress": p, "text": text})

        r = build(os.path.normpath(args.root), ids, os.path.normpath(args.output), progress)
        made = []
        if r["pkg"]:
            made.append("PKG: " + r["pkg"])
        if r["disc"]:
            made.append("Disc files: " + r["disc"])
        made.append("How to install: " + r["readme"])
        message = "The pack is ready.\n\n" + "\n".join(made)
        if r["notes"]:
            message += "\n\n" + "\n".join(r["notes"])
        emit({"done": True, "message": message, "folder": os.path.dirname(r["readme"])})
        return 0
    except Fail as e:
        emit({"error": str(e)})
        return 1
    except Exception as e:  # unexpected: show it rather than a silent failure
        emit({"error": "Unexpected error: %s: %s" % (type(e).__name__, e)})
        return 1


if __name__ == "__main__":
    sys.exit(main())
