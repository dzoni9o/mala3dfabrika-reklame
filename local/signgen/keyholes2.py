import pickle, numpy as np, shapely, trimesh
from shapely.geometry import Point, box, Polygon
from shapely.ops import unary_union
exec(open('run_joints.py').read().split("bases2, tabs, rep")[0])
bases2, tabs_raw, fp = pickle.load(open('joints.pkl','rb'))
def section_fp(path,z):
    m=trimesh.load(path); sec=m.section(plane_origin=[0,0,z],plane_normal=[0,0,1])
    p,T=sec.to_2D(); res=[]
    for pg in p.polygons_full:
        f=lambda r:(np.c_[np.array(r.coords),np.zeros(len(r.coords)),np.ones(len(r.coords))]@T.T)[:,:2]
        res.append(Polygon(f(pg.exterior),[f(h) for h in pg.interiors]))
    return unary_union(res)
lice={t:section_fp(f"{SRC}/{t}_lice.stl",0.5) for t in tags}
print('lice u fp-uskoj zoni? presek lice sa zidovima (treba ~0):',round(sum(lice[t].intersection(fp[t]).area for t in tags),2),' lice pokriva:',round(sum(l.area for l in lice.values())))
grp=lambda t:0 if int(t[:2])<=5 else (1 if int(t[:2])<=8 else 2)
PRESETS=[(5.8,3.2,6.0)]
def keyhole(x,y,dh,ws,ls):
    return Point(x,y).buffer(dh/2,64).union(box(x-ws/2,y,x+ws/2,y+ls).union(Point(x,y+ls).buffer(ws/2,32)))
LICE=unary_union(list(lice.values()))
free={t:bases2[t].buffer(-1.0).difference(fp[t].buffer(1.0)).difference(LICE.buffer(1.0)) for t in tags}
out={}
for gi in (0,2):
    ts=[t for t in tags if grp(t)==gi]; fz=unary_union([free[t] for t in ts])
    minx,miny,maxx,maxy=unary_union([bases2[t] for t in ts]).bounds
    done=False
    for pr in PRESETS:
        picks=[]
        for lo,hi in ((0.0,0.45),(0.55,1.0)):
            best=None
            for x in np.arange(minx+lo*(maxx-minx),minx+hi*(maxx-minx),0.8):
                for y in np.arange(miny,maxy,0.8):
                    if keyhole(x,y,*pr).within(fz):
                        if best is None or y>best[1]: best=(x,y)
            picks.append(best)
        print('blok',gi+1,'preset',pr,picks)
        if all(picks): out[gi]=(pr,picks); done=True; break
    if not done: print('  -> nema mesta za 2 rupe')
pickle.dump(out,open('keyholes.pkl','wb'))
