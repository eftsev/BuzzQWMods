import io, struct, numpy as np
from PIL import Image
def rgba(g):
    fmt=g[24]&~0x60; w,hh=struct.unpack('>HH',g[32:36])
    if fmt==0x85 or fmt==0x8e or fmt==0x9e or fmt==0xbe:
        return np.frombuffer(g[0x80:0x80+w*hh*4],np.uint8).reshape(hh,w,4)[...,[1,2,3,0]].astype(float)
    four={0x86:b'DXT1',0x87:b'DXT3',0x88:b'DXT5'}[fmt]; bs=8 if four==b'DXT1' else 16
    size=max(1,(w+3)//4)*max(1,(hh+3)//4)*bs
    pf=struct.pack('<II4s5I',32,4,four,0,0,0,0,0)
    hdr=b'DDS '+struct.pack('<7I44x',124,0x1007|0x80000,hh,w,size,0,1)+pf+struct.pack('<5I',0x1000,0,0,0,0)
    return np.asarray(Image.open(io.BytesIO(hdr+g[0x80:0x80+size])).convert('RGBA'),float)
