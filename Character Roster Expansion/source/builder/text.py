"""Scripts, names, commentary and voices. make() -> {(archive, entry): bytes}"""
import sys,os,zipfile,shutil,struct,re,paths; sys.path.append(paths.TOOLS)
import zipedit,lua51 as L,scripts_patch as SP,tvscripts as TS,install_tv2 as T2,install_tv3 as T3,moodfix as M,speechfix as F,buzzpack,luabc,skins_build as B
from an_common import UMQ,CLEAN
from tvcommon import TVROOT
BASE=paths.BASE; G=paths.G; P='dev_hdd0/game/BCES00647/USRDIR/Patched/'; BOX=paths.WORK+'game/runtime/'
def read(a,n): return zipfile.ZipFile(BASE+a).read(n)
os.makedirs(BOX+P,exist_ok=True)
LS=('GRC','POL','RUS','CZE','CRO'); res={}
# voices: the disc's own packs, English lines under every Quiz World language
for c in TS.CHARS.values():
    n='CHRSND%02d.PAK'%c['uid']; shutil.copyfile(TVROOT+n,BOX+G+n); z=zipfile.ZipFile(BOX+G+n); add=[(l+x[3:],z.read(x)) for x in z.namelist() if x.startswith('GBR/') for l in LS]; z.close(); zipedit.put(BOX+G+n,add)
shutil.copyfile(os.path.dirname(UMQ)+'/CHRSND46.PAK',BOX+G+'CHRSND46.PAK'); M.add_standins()
# scripts
from skins_test import patch_characterlist as swap
def _unused(d):
    ch=L.load(d); f=ch.main
    for i,(t,v) in enumerate(f['consts']):
        if t==4 and v in('default','debug'): f['consts'][i]=(4,{'default':'debug','debug':'default'}[v])
    return ch.dump()
import tvbuild,tvemo,tvcommon,tvsource
from tvcommon import U32
ZS={'EU':tvcommon.tvpak(),'US':tvsource.USView()}
def prefix(ch,n,src='EU'):
    t=ZS[src].read(tvcommon.tvname(ZS[src],ch,n,'emo')); l=tvemo.tv_layout(t)
    return tvbuild.costume_prefix(ch,[U32(t,l['mats']+8*i+4) for i in range(l['nmat'])])
for a in (G+'GLOBALSCRIPTS.PAK',P+'GLOBALSCRIPTS.SDAT.dec'):
    z=zipfile.ZipFile(BASE+a); cur={}
    rd=lambda n:cur.get(n) or z.read(n)
    S='Global/SCRIPTS/'; cur[S+'characterlist.clu']=swap(z.read(S+'characterlist.clu')); cur.update(SP.patch(rd))
    for g in (['STEVIE'],[c for c in TS.CHARS if c!='STEVIE']): cur.update(TS.patch(rd,g,{c:[prefix(c,n) for n in(1,2,3,4)] for c in g}))
    for q,(tv,cap,uid,_,pb,vs) in T2.CHARS.items():
        for i,v in enumerate(vs): n=S+'character_%d.clu'%uid; cur[n]=SP.add_costume(rd(n),'%s%d'%(cap.upper(),4+i),'BZ3_GUI_COSTUME_SEL_%s%s'%(pb,T2.SUF[v-1]),prefix(tv,v)+'PIESPLAT_')
    for k in T3.ORDER:
        if k in T3.SCRIPT_ONLY: uid,s,po,pie=T3.SCRIPT_ONLY[k]
        else: sr,tv,tvv,q,cap,ov,uid,_,po=T3.BUILD[k]; s='%s%d'%(q,ov); pie=prefix(tv,tvv,sr)+'PIESPLAT_'
        for r in (('default','USA') if uid==7 else ('default',)):
            if r=='USA' and s=='OVERLORD_US1': continue
            n=S+'character_%d.clu'%uid; cur[n]=SP.add_costume_to(rd(n),s,po,pie,r)
    for n,d in cur.items(): res[a,n]=d
# commentary, names
m0=M.member('CRO'); txt=M.patch(read(G+'CRO.PAK',m0).decode('latin1'))[0].encode('latin1')
for l in LS:
    for a in (G+l+'.PAK',P+l+'.EDAT.dec'): res[a,M.member(l)]=txt
    b=l+'/NAMEDTEXT/default'; z=zipfile.ZipFile(BASE+P+l+'.EDAT.dec'); nt=dict(hdr=z.read(b+'.hdr'),hst=z.read(b+'.hst'),ndx=z.read(b+'.ndx'))
    for add in ({46:'Робби' if l=='RUS' else 'Robbie'},{5:'Stevie'},{c['uid']:c['name'] for k,c in TS.CHARS.items() if k!='STEVIE'}): nt=buzzpack.named_text(nt['hdr'],nt['hst'],nt['ndx'],{'CharacterName_%d'%u:n for u,n in add.items()})
    for x in ('hdr','hst','ndx'): res[P+l+'.EDAT.dec',b+'.'+x]=nt[x]
    zipedit_path=BOX+P+l+'.EDAT.dec'; zo=zipfile.ZipFile(zipedit_path,'w'); zo.writestr(M.member(l),txt); zo.close()
    d,_=F.build(l,read(G+l+'SCRIPTS.PAK',F.member(l)))
    for a in (G+l+'SCRIPTS.PAK',P+l+'SCRIPTS.SDAT.dec'): res[a,F.member(l)]=d
for c in [x['uid'] for x in TS.CHARS.values()]+[46]:
    n=G+'CHRSND%02d.PAK'%c; z=zipfile.ZipFile(BOX+n)
    for x in z.namelist(): res[n,x]=z.read(x)
