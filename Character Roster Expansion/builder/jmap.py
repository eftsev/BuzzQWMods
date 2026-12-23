"""Map Quiz TV joints to Quiz World joints of the same character by bind-pose world position + hierarchy."""
import os,sys,struct,zipfile,numpy as np,tvcommon,tvemo,tvbuild,graft,tvreduce as R,fk
from tvcommon import U32
import paths
ROOT = paths.WORK.rstrip('/')
G=zipfile.ZipFile(os.path.join(ROOT,'game/runtime/disc/PS3_GAME/USRDIR/GAME/GLOBAL.PAK'))
def qwf(ch,v,e='emo'):
    return [n for n in G.namelist() if ('/BZ3_%s/'%ch).lower() in n.lower() and n.lower().endswith('%d.%s'%(v,e))][0]
def qw_skel(ch,v=1):
    m=G.read(qwf(ch,v)); L,*_=graft._seg_info(m); P=R.parse_es(m[L['es']:L['es']+U32(m,L['es']+8)])
    bind=[fk.X(struct.unpack('>4f',p[0:16]),struct.unpack('>3f',p[16:28])) for p in P['poses']]
    W=fk.world(P['parents'],bind)
    return P['names'],P['parents'],np.array([np.array(x.t) for x in W])
def tv_skel(z,ch,v):
    t=z.read(tvcommon.tvname(z,ch,v,'emo')); L=tvemo.tv_layout(t)
    _,_,world,parents=tvemo.skeleton(t,L)
    return tvbuild.tv_joint_names(t,L),parents,np.array([np.array(x.t) for x in world])
def depth(par,i):
    d=0
    while par[i] is not None and par[i]>=0: i=par[i]; d+=1
    return d
if __name__=='__main__':
    z=tvcommon.tvpak()
    for tv,qw,v in [('80SGIRL','80SGIRL',1),('MIME','MIME',1),('VADAR','OVERLORD',1),('VAMPIRE','VAMPIRE',1),('QUIZMAN','QUIZMAN',1),('WRESTLER','WRESTLER',1),('CHEERY','CHEERY',1)]:
        qn,qp,qx=qw_skel(qw); tn,tp,tx=tv_skel(z,tv,v)
        d=np.linalg.norm(qx[:,None]-tx[None],axis=2)
        nn=d.min(1)
        print('%-9s QW %d TV %d | nearest-dist median %.3f p90 %.2f max %.2f | exact(<0.05) %d'%(tv,len(qn),len(tn),np.median(nn),np.percentile(nn,90),nn.max(),(nn<0.05).sum()))

def pie_joints(tp, tx):
    """(spine3 idx, head idx): head = centre-line joint with most children (face rig); spine3 = nearest ancestor
    of the head with >= 3 children (neck + both clavicles)."""
    n = len(tp)
    kids = {i: [j for j in range(n) if tp[j] == i] for i in range(n)}
    centre = [i for i in range(n) if abs(tx[i, 0]) < 0.5]
    head = max(centre, key=lambda i: (len(kids[i]), tx[i, 2]))
    j = tp[head]
    while j is not None and j >= 0 and len(kids[j]) < 3:
        j = tp[j]
    return (tp[j] if tp[j] is not None and tp[j] >= 0 else j), head      # TV 'Spine3' = parent of the neck/clavicle branch
