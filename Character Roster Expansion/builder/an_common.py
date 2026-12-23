import zipfile, math
import skins_build as B, es01, rig, edgeclip as EC, fk, bombfit as BF
import paths
R=paths.WORK
INST=R+'game/runtime/disc/PS3_GAME/USRDIR/GAME/GLOBAL.PAK'
CLEAN=paths.BASE+paths.G+'GLOBAL.PAK'
def opn(): return zipfile.ZipFile(INST), zipfile.ZipFile(CLEAN)
def skel(z,c,cap,v=1): return es01.parse(z.read(B.ROOT%(c,cap,v,'emo')))
def clips(z,c,cap,v=1): return {e['hash']:e for e in B.ean_entries(z.read(B.ROOT%(c,cap,v,'ean')))}
def desc(S,j):
    out=[];
    for k,p in enumerate(S['parent']):
        if p==j: out+=[k]+desc(S,k)
    return out
UMQ=paths.UMQ+'GLOBAL.PAK'
def umq(): return zipfile.ZipFile(UMQ)
