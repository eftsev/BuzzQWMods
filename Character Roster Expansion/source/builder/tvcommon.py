import zipfile, struct, paths
TVROOT = paths.QTV_EU
TVPATH = 'Global/GRAPHICS/BZ3_CONTESTANTS/BZ3_%s/%s%d.%s'
U32 = lambda b, o: struct.unpack('>I', b[o:o + 4])[0]
U16 = lambda b, o: struct.unpack('>H', b[o:o + 2])[0]
def tvpak():
    return zipfile.ZipFile(TVROOT + 'GLOBAL.PAK')
def tvname(z, char, v, ext):
    pre = 'Global/GRAPHICS/BZ3_CONTESTANTS/BZ3_%s/' % char
    for n in z.namelist():
        if n.upper().startswith(pre.upper()) and n.upper().endswith('%d.%s' % (v, ext.upper())):
            return n
