import numpy as np, trimesh, pickle, shapely
from shapely.geometry import Polygon, Point, LineString
from shapely.ops import unary_union, nearest_points
exec(open('run_joints.py').read().split("bases2, tabs, rep")[0])
bases2,tabs_raw,fp=pickle.load(open('joints.pkl','rb'))
rows,bb,holes=pickle.load(open('screws.pkl','rb'))
def section(path,z):
    m=trimesh.load(path); sec=m.section(plane_origin=[0,0,z],plane_normal=[0,0,1]); p,T=sec.to_2D(); res=[]
    for pg in p.polygons_full:
        f=lambda r:(np.c_[np.array(r.coords),np.zeros(len(r.coords)),np.ones(len(r.coords))]@T.T)[:,:2]
        res.append(Polygon(f(pg.exterior),[f(h) for h in pg.interiors]))
    return unary_union(res)
cav={}
for t in tags:
    c=section(f"{SRC}/{t}_lice.stl",0.5).buffer(-1.45)
    cav[t]=max(c.geoms,key=lambda q:q.area) if hasattr(c,'geoms') else c
x0,y0=bb[0],bb[1]
print("Najveci upisani krug u svakoj supljini (precnik mm):")
mic={}
for t in tags:
    l=shapely.maximum_inscribed_circle(cav[t],0.05); c=l.coords[0]; r=l.length
    mic[t]=(c,r); print(f"  {t[:2]} {t.split('_',1)[1]:12s} sredina ({c[0]-x0:.0f},{c[1]-y0:.0f}) precnik {2*r:.1f}  povrsina {cav[t].area:.0f}")
pickle.dump((cav,mic),open('cav.pkl','wb'))
