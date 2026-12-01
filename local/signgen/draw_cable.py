import pickle, numpy as np, matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import PathPatch, Circle
from matplotlib.path import Path
from shapely.geometry import Point
cb=pickle.load(open('cable.pkl','rb')); bases3=cb['bases3']; raw=cb['groove_raw']; bb=cb['bb']; x0,y0=bb[0],bb[1]
cav,mic=pickle.load(open('cav.pkl','rb'))
rows,_,kh=pickle.load(open('screws.pkl','rb'))
def patch(g,**kw):
    out=[]
    for p in (g.geoms if hasattr(g,'geoms') else [g]):
        if p.geom_type!='Polygon': continue
        v=[];c=[]
        for r in [p.exterior,*p.interiors]:
            xy=np.array(r.coords)-[x0,y0]; v+=list(xy); c+=[Path.MOVETO]+[Path.LINETO]*(len(xy)-2)+[Path.CLOSEPOLY]
        out.append(PathPatch(Path(v,c),**kw))
    return out
fig,ax=plt.subplots(figsize=(16,5.8),dpi=165); ax.set_aspect('equal')
for t in bases3:
    for p in patch(bases3[t],fc='#e9e9e9',ec='#999',lw=.4): ax.add_patch(p)
for t in cav:
    for p in patch(cav[t],fc='#fff1b8',ec='#b08900',lw=.5): ax.add_patch(p)
for p in patch(raw,fc='#2c7fb8',ec='none',alpha=.8): ax.add_patch(p)
D12,D3,GW,GD=cb['dims']
from matplotlib.patches import Circle
seen=[]
for a_,b_,pa,pb in [(c_[0],c_[1],c_[2],c_[3]) for c_ in cb['chosen']]:
    for p in (pa,pb):
        if not any(abs(p[0]-q[0])<.01 and abs(p[1]-q[1])<.01 for q in seen): seen.append(p)
for p in seen: ax.add_patch(Circle((p[0]-x0,p[1]-y0),D3/2+.6,fc='#1a9641',ec='k',lw=.5))
import numpy as np
from matplotlib.patches import Polygon as MP
bl=cb['bulge']; Ne=np.array(bl['N']); c=np.array(cb['entry'][0])
sh=bl['shell']; ax.add_patch(MP(np.array(sh.exterior.coords)-[x0,y0],fc='#d7191c',ec='k',lw=.6,alpha=.55))
ax.add_patch(MP(np.array(bl['pocket'].exterior.coords)-[x0,y0],fc='#ffe0e0',ec='#d7191c',lw=.6))
ax.annotate('izbočina za USB-C (džep 14 x 15,5 mm, rupa 12,2 mm)',(c[0]-x0,c[1]-y0),xytext=(c[0]-x0-60,c[1]-y0-30),color='#d7191c',fontsize=9,arrowprops=dict(arrowstyle='->',color='#d7191c'))
ax.autoscale_view(); ax.axis('off')
ax.set_title("Crveno: zaobljena izbočina za USB-C konektor (bočno, slovo A). Zeleno: rupe 3 mm u dnu šupljina. Plavo: kanal 3,5 mm na poleđini podloge (dubina 2 mm). Žuto: svetleće šupljine (zatvorene)",fontsize=9)
fig.savefig('kablovi_konacno.png',bbox_inches='tight')
print('jedinstvenih rupa 3 mm:',len(seen))
