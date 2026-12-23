import struct,tvcommon,tvmat,tvmat2,zipfile,numpy as np
U32=tvcommon.U32
def tv_params(b):
    s,e=U32(b,0x40),U32(b,0x44); out={}
    for o in range(s,e,0x48):
        out[U32(b,o+4)]=struct.unpack('>4f',b[o+8:o+0x18])
    return out
def qw_params(b):
    """-> {name hash or 'base': (offset of floats, 4 floats)}"""
    P=U32(b,0x34); out={'base':(P,struct.unpack('>4f',b[P:P+16]))}
    o=P+0x10
    while o+0x20<=len(b) and U32(b,o+8)==0x0f000000:
        out[U32(b,o+4)]=(o+0x10,struct.unpack('>4f',b[o+0x10:o+0x20])); o+=0x20
    return out
