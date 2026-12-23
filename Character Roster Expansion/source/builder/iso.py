"""Copies single files out of a decrypted PS3 .iso (ISO 9660, with Joliet names when present)."""
import os, struct

SECTOR = 2048


class Iso:
    def __init__(self, path):
        self.f = open(path, 'rb')
        self.root, self.joliet = None, False
        for n in range(16, 64):
            self.f.seek(n * SECTOR)
            d = self.f.read(SECTOR)
            if d[1:6] != b'CD001' or d[0] == 255:
                break
            joliet = d[0] == 2 and d[88:91] in (b'%/@', b'%/C', b'%/E')
            if d[0] == 1 or joliet:
                self.root, self.joliet = self._extent(d[156:190]), joliet
                if joliet:
                    break
        if not self.root:
            raise ValueError('not a readable disc image')

    @staticmethod
    def _extent(r):
        return [(struct.unpack_from('<I', r, 2)[0], struct.unpack_from('<I', r, 10)[0])]

    def _list(self, extents):
        out = {}
        for at, size in extents:
            self.f.seek(at * SECTOR)
            d = self.f.read(size)
            for s in range(0, size, SECTOR):
                p = s
                while p < min(s + SECTOR, size) and d[p]:
                    r = d[p:p + d[p]]
                    name = r[33:33 + r[32]]
                    p += r[0]
                    if name in (b'\0', b'\1'):
                        continue
                    name = (name.decode('utf-16-be') if self.joliet else name.decode('latin1')).split(';')[0].rstrip('.')
                    out.setdefault(name.upper(), []).extend(self._extent(r))      # a big file has several parts
        return out

    def find(self, path):
        at = self.root
        for part in path.split('/'):
            at = self._list(at).get(part.upper())
            if not at:
                return None
        return at

    def read(self, path):
        at = self.find(path)
        if not at:
            return None
        out = b''
        for a, n in at:
            self.f.seek(a * SECTOR)
            out += self.f.read(n)
        return out

    def copy(self, path, target):
        at = self.find(path)
        if not at:
            return False
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, 'wb') as o:
            for a, n in at:
                self.f.seek(a * SECTOR)
                while n:
                    b = self.f.read(min(n, 1 << 20))
                    if not b:
                        raise ValueError('the disc image is incomplete')
                    o.write(b)
                    n -= len(b)
        return True
