import struct, zlib
def unsegs(b):
    assert b[:4]==b'segs', b[:4]
    ver, n = struct.unpack('>HH', b[4:8]); full, csize = struct.unpack('>II', b[8:16])
    out=bytearray()
    for i in range(n):
        cs, us, off = struct.unpack('>HHI', b[16+8*i:24+8*i])
        off &= ~1
        us = us or 0x10000
        chunk = b[off:off+(cs or 0x10000)]
        try: out += zlib.decompress(chunk, -15)
        except Exception: out += chunk
    return bytes(out), full
