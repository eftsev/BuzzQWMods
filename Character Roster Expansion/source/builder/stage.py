"""Graphics: models, textures, animations and portraits, built into a copy of the player's GLOBAL.PAK.
   stage.py umq | tv | late"""
import sys,zipfile,time,struct
from multiprocessing import Pool
import os; HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE)
from an_common import CLEAN,INST,UMQ
import zipedit, skins_build as B
CS='Global/GRAPHICS/BZ3_GUI/ContSel.ete'; H=lambda s:B.h(s+'.GTF')
UC=[('VAMPIRE','Vampire'),('BALLERINA','Ballerina'),('GENERAL','General'),('RAZOR','Razor'),('ROBOTSUIT','RobotSuit')]
def tv1(a):
    if a[0]=='STEVIE': sys.path.insert(0,os.path.join(HERE,'old_stevie'))
    import tvbuild,tvcommon,tvscripts; ch,v=a; c=tvscripts.CHARS[ch]
    f,r=tvbuild.build_costume(tvcommon.tvpak(),zipfile.ZipFile(CLEAN),ch,v,ch,c['cap'],v,keep_bone_names=c['bones']); return a,sorted(f.items())
def tv2(ch):
    import install_tv2 as T,tvcommon
    for k in list(T.CHARS):
        if k!=ch: del T.CHARS[k]
    e,_,_=T.build_all(tvcommon.tvpak(),zipfile.ZipFile(CLEAN)); return ch,e
def tv3(k):
    import install_tv3 as T,tvcommon,tvsource
    f,_=T.build(k,{'EU':tvcommon.tvpak(),'US':tvsource.USView()},zipfile.ZipFile(CLEAN)); return k,sorted(f.items())
def graft(a):
    import graft_install as G; q,n=zipfile.ZipFile(CLEAN),zipfile.ZipFile(INST); return a,G.build(q,n,*a)[0]
def bomb(a):
    if a[0][0]=='ROBOTSUIT': sys.path.insert(0,os.path.join(HERE,'old_robot'))
    import bomb_tv as T; t,v=a; return a,[(B.ROOT%(t[0],t[1],v,'ean'),T.build(zipfile.ZipFile(INST),t,v)[0])]
def ote(ch):
    import install_ote as T; got=[]; zipedit.put=lambda p,e:got.extend(e); T.BACKUP='x'
    for k in list(T.PLAN):
        if k!=ch: del T.PLAN[k]
    z=zipfile.ZipFile(INST); T.sys.argv=['x','install']
    import os,shutil; T.os.makedirs=lambda *a,**k:0; T.os.path.exists=lambda p:True
    try: T.main()
    except (AssertionError,KeyError): pass          # main() re-reads the pak, which is written by the parent here
    return ch,got
def bomb1(c):
    import bomb_build2 as M; got=[]; zipedit.put=lambda p,e:got.extend(e); M.apply(INST,zipfile.ZipFile(CLEAN),log=lambda *a:0,chars=[c]); return c,got
def run(p,f,jobs):
    out=[]
    for k,e in p.imap(f,jobs): out+=e
    zipedit.put(INST,out); print(f.__name__,len(out),'files',round(time.time()-T0),'s',flush=True)
if __name__=='__main__':
    T0=time.time(); S=sys.argv[1]
    if S=='umq':
        q,u=zipfile.ZipFile(CLEAN),zipfile.ZipFile(UMQ); sh=dict(B.ete_rows(u.read(B.SHARED_ETE))); e=[]
        for c,cap in UC: e+=B.build(q,u,c,cap,sh)[0]
        e+=B.build_umq_costume(q,u,'NURSE','Nurse',3,3,4,sh)[0]
        r=dict(B.ete_rows(u.read(CS))); x=[(H(n),r[H(n)]) for n in ['MUM_GUI_CONT_SEL_RobotSuit','MUM_GUI_CONT_SEL_RobotSuit_OFF','MUM_GUI_COSTUME_SEL_RobotSuit','MUM_GUI_COSTUME_SEL_RobotSuit_A','MUM_GUI_COSTUME_SEL_RobotSuit_B']]
        x.append((H('BZ9_GUI_COSTUME_SEL_Nurse_C'),r[H('MUM_GUI_COSTUME_SEL_Nurse_B')])); e.append((CS,B.ete(q.read(CS),x)[0])); zipedit.put(INST,sorted(e))
        import bomb_build2,robot_pip,params_fix
        
        with Pool(5) as p: run(p,bomb1,[c for c,_ in UC])
        zipedit.put(INST,robot_pip.entries(q,zipfile.ZipFile(INST))); zipedit.put(INST,[x for x in params_fix.entries(zipfile.ZipFile(INST)) if x[0] in {n for n,_ in e}])
        print('umq',round(time.time()-T0)); 
        with Pool(5) as p: run(p,graft,UC)
        # Robbie: Gran's face-soot clip
        g=next(x for x in B.ean_entries(q.read(B.ROOT%('GRAN','Gran',1,'ean'))) if x['hash']==B.h('AN.SOOT_FACE.SHADERANIM')); z=zipfile.ZipFile(INST); e=[]
        for v in (1,2,3):
            n=B.ROOT%('ROBOTSUIT','RobotSuit',v,'ean'); es=B.ean_entries(z.read(n))
            if g['hash'] not in {x['hash'] for x in es}: e.append((n,B.ean_write(es+[dict(g)])))
        zipedit.put(INST,e); print('robot soot clip',len(e))
    if S=='tv':
        import tvscripts,install_tv2,install_tv3
        with Pool(7,maxtasksperchild=1) as p:
            j=[(c,v) for c in tvscripts.CHARS for v in (1,2,3,4)]
            rs=p.imap(tv1,j); r2=p.imap(tv2,list(install_tv2.CHARS)); r3=p.imap(tv3,[k for k in install_tv3.ORDER if k in install_tv3.BUILD]); out=[]
            for r in (rs,r2,r3):
                for k,e in r: out+=e
            zipedit.put(INST,out); 
        import balport,tvcommon,tvmat; z=zipfile.ZipFile(INST); rs,order=balport.build(z.read(CS)); z.close()
        tvcs=dict(tvmat.tv_ete_rows(tvcommon.tvpak().read(CS))); S4=['','_A','_B','_C']; want=[]
        for c in tvscripts.CHARS.values(): want+=['BZ3_GUI_CONT_SEL_%s'%c['portrait'],'BZ3_GUI_CONT_SEL_%s_OFF'%c['portrait']]+['BZ3_GUI_COSTUME_SEL_%s%s'%(c['portrait'],x) for x in S4]
        import importlib; importlib.reload(install_tv2)
        for c in install_tv2.CHARS.values(): want+=['BZ3_GUI_COSTUME_SEL_%s%s'%(c[4],S4[v-1]) for v in c[5]]
        want+=[b[8] for b in install_tv3.BUILD.values()]
        for w in want:
            if H(w) not in rs: rs[H(w)]=tvcs[H(w)]; order.append(H(w))
        keep=B.ete_rows; B.ete_rows=lambda r:[(h,rs[h]) for h in order]; new=B.ete(b'')[0]; B.ete_rows=keep; zipedit.put(INST,[(CS,new)])
        print('tv',len(out),round(time.time()-T0),'s')
    if S=='late':
        import umqpie_fix; zipedit.put(INST,[(n,b) for n,b,_ in umqpie_fix.entries(zipfile.ZipFile(INST))]); print('pie ok')
        import install_ote,bomb_tv
        with Pool(7,maxtasksperchild=1) as p:
            run(p,ote,list(install_ote.PLAN))
        with Pool(7,maxtasksperchild=1) as p: run(p,bomb,[(t,v) for t in bomb_tv.PLAN for v in (1,2,3)])
