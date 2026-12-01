import pickle, numpy as np, matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import PathPatch, Circle
from matplotlib.path import Path
bases2,tabs,fp=pickle.load(open('joints.pkl','rb'))
rows,(x0,y0,x1,y1),holes=pickle.load(open('screws.pkl','rb'))
def patch(g,**kw):
    gs=[g] if g.geom_type=='Polygon' else list(g.geoms); out=[]
    for p in gs:
        v=[];c=[]
        for r in [p.exterior,*p.interiors]:
            xy=np.array(r.coords)-[x0,y0]; v+=list(xy); c+=[Path.MOVETO]+[Path.LINETO]*(len(xy)-2)+[Path.CLOSEPOLY]
        out.append(PathPatch(Path(v,c),**kw))
    return out
W,H=x1-x0,y1-y0
def draw(ax,fine):
    for t in bases2:
        for p in patch(bases2[t],fc='#f2f2f2' if fine else '#d9d9d9',ec='#888',lw=.4): ax.add_patch(p)
        for p in patch(fp[t],fc='none',ec='#444',lw=.5): ax.add_patch(p)
    for i,(sx,sy,g) in enumerate(rows,1):
        ax.add_patch(Circle((sx,sy),1.75,fc='none',ec='r',lw=.9)); ax.plot([sx-6,sx+6],[sy,sy],'r',lw=.5); ax.plot([sx,sx],[sy-6,sy+6],'r',lw=.5)
        ax.annotate(f"{i}: x={sx:.1f}  y={sy:.1f}",(sx,sy),xytext=(sx+4,sy-9 if i%2 else sy+6),fontsize=6.5 if fine else 7,color='r')
    ax.set_xlim(-8,W+8); ax.set_ylim(-18,H+14); ax.set_aspect('equal')
    # kote od leve donje ivice
    ax.annotate('',(0,-8),(W,-8),arrowprops=dict(arrowstyle='<->',lw=.5)); ax.text(W/2,-14,f"{W:.1f} mm",ha='center',fontsize=7)
    ax.annotate('',(-5,0),(-5,H),arrowprops=dict(arrowstyle='<->',lw=.5)); ax.text(-6,H/2,f"{H:.1f} mm",rotation=90,ha='right',va='center',fontsize=7)
# PDF 1:1 (stranica 496 x 183 mm)
pw,ph=W+16,H+32
fig=plt.figure(figsize=(pw/25.4,ph/25.4)); ax=fig.add_axes([0,0,1,1]); draw(ax,True); ax.axis('off')
ax.text(W/2,H+6,"Beboteka – sablon za busenje 1:1 (stampati bez skaliranja). Crveni krstici = centri zavrtnja (vrh zljeba). Mere od leve donje ivice podloge.",ha='center',fontsize=7)
fig.savefig('Beboteka_sablon_busenje_1na1.pdf'); plt.close(fig)
fig,ax=plt.subplots(figsize=(15,5.6),dpi=150); draw(ax,False); ax.axis('off')
ax.set_title("Kacenje na zid: 4 zavrtnja (telo 3 mm, glava do 5.4 mm, plug 5 mm). Crveno = pozicija zavrtnja na zidu (mere u mm od leve donje ivice)",fontsize=10)
fig.savefig('kacenje_prikaz.png',bbox_inches='tight')
