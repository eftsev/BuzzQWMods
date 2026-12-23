"""Add or replace stored entries in a game .PAK (plain stored zip) in place.

put(path, entries): entries = [(name, bytes)]. New data is appended after the last local entry
(16-byte aligned data, as the game's own archives), the central directory is rewritten; a replaced
entry's old bytes stay in the file unreferenced. Entry order in the central directory is kept;
new names are added at the end.
"""
import struct
import zipfile
import zlib


def put(path, entries):
    z = zipfile.ZipFile(path)
    infos = z.infolist()
    cd_offset = z.start_dir
    z.close()
    with open(path, 'r+b') as f:
        f.seek(cd_offset)
        cd = f.read()
        # parse central directory records as raw bytes
        recs, p = [], 0
        while cd[p:p + 4] == b'PK\x01\x02':
            nlen, xlen, clen = struct.unpack('<HHH', cd[p + 28:p + 34])
            size = 46 + nlen + xlen + clen
            recs.append([cd[p + 46:p + 46 + nlen].decode('cp437'), bytearray(cd[p:p + size])])
            p += size
        assert len(recs) == len(infos), (len(recs), len(infos))
        index = {name: i for i, (name, _) in enumerate(recs)}
        f.seek(cd_offset)
        f.truncate()
        pos = cd_offset
        for name, data in entries:
            nb = name.encode()
            pad = (-(pos + 30 + len(nb))) % 16
            f.write(b'\0' * pad)
            pos += pad
            crc = zlib.crc32(data)
            f.write(struct.pack('<IHHHHHIIIHH', 0x04034B50, 10, 0, 0, 0, 0, crc, len(data), len(data), len(nb), 0)
                    + nb + data)
            rec = bytearray(struct.pack('<IHHHHHHIIIHHHHHII', 0x02014B50, 20, 10, 0, 0, 0, 0, crc, len(data),
                                        len(data), len(nb), 0, 0, 0, 0, 0, pos) + nb)
            if name in index:
                recs[index[name]][1] = rec
            else:
                index[name] = len(recs)
                recs.append([name, rec])
            pos += 30 + len(nb) + len(data)
        new_cd = b''.join(r for _, r in recs)
        f.write(new_cd)
        f.write(struct.pack('<IHHHHIIH', 0x06054B50, 0, 0, len(recs), len(recs), len(new_cd), pos, 0))
    z = zipfile.ZipFile(path)
    assert z.testzip() is None
    for name, data in entries:
        assert z.read(name) == data, name
    z.close()


def remove(path, names):
    """Drop entries from the central directory (their bytes stay in the file, unreferenced)."""
    names = set(names)
    z = zipfile.ZipFile(path)
    cd_offset = z.start_dir
    z.close()
    with open(path, 'r+b') as f:
        f.seek(cd_offset)
        cd = f.read()
        recs, p = [], 0
        while cd[p:p + 4] == b'PK\x01\x02':
            nlen, xlen, clen = struct.unpack('<HHH', cd[p + 28:p + 34])
            size = 46 + nlen + xlen + clen
            recs.append((cd[p + 46:p + 46 + nlen].decode('cp437'), cd[p:p + size]))
            p += size
        keep = [r for n, r in recs if n not in names]
        assert len(recs) - len(keep) == len(names), 'not all names present'
        new_cd = b''.join(keep)
        f.seek(cd_offset)
        f.truncate()
        f.write(new_cd)
        f.write(struct.pack('<IHHHHIIH', 0x06054B50, 0, 0, len(keep), len(keep), len(new_cd), cd_offset, 0))
    z = zipfile.ZipFile(path)
    assert z.testzip() is None
    assert not names & set(z.namelist())
    z.close()
