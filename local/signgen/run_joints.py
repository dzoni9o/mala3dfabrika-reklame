import numpy as np, shapely, trimesh, pickle
import json as _j
CFG = _j.load(open('config.json'))
from shapely.ops import unary_union
from joints import joints
src = (open('build_3mf_v2.py').read().replace('SRC = "out16"', 'SRC = "out8"').replace('OFFSET = 13.0', 'OFFSET = %s; RIM_FAR = %s' % (CFG['rim'], CFG['rim_far'])).replace('BASE_T = 3.0', 'BASE_T = %s' % CFG['base_t'])
       .replace('area > 1500', 'area > 400').replace('line.length / 2.0', 'line.length / 1.0'))
BR = ('sil = unary_union([g.buffer(OFFSET, join_style=1) for g in geoms.values()])\n'
      '_k = list(geoms)\n'
      'for _i in range(len(_k)):\n'
      '    for _j in range(_i+1, len(_k)):\n'
      '        _a, _b = geoms[_k[_i]], geoms[_k[_j]]\n'
      '        if _a.distance(_b) < 2*RIM_FAR:\n'
      '            sil = unary_union([sil, unary_union([_a.buffer(RIM_FAR, join_style=1), _b.buffer(RIM_FAR, join_style=1)]).intersection(unary_union([_a, _b]).convex_hull)])\n')
src = src.replace('sil = unary_union([g.buffer(OFFSET, join_style=1) for g in geoms.values()])\n', BR, 1)
ns = {}; exec(src[:src.index("plates = []")], ns)
bases, tags, SRC = ns['bases'], ns['tags'], ns['SRC']
def footprint(t):
    m = trimesh.load(f"{SRC}/{t}_telo.stl")
    sec = m.section(plane_origin=[0,0,0.5], plane_normal=[0,0,1])
    p, T = sec.to_2D() if hasattr(sec,'to_2D') else sec.to_planar()
    res=[]
    for pg in p.polygons_full:
        f=lambda r:(np.c_[np.array(r.coords),np.zeros(len(r.coords)),np.ones(len(r.coords))]@T.T)[:,:2]
        res.append(shapely.Polygon(f(pg.exterior),[f(h) for h in pg.interiors]))
    return unary_union(res)
fp = {t: footprint(t) for t in tags}
num = lambda t: t[:2]
fused = {frozenset((t1,t2)) for t1 in tags for t2 in tags if {num(t1),num(t2)} in ({'06','07'},{'07','08'},{'02','03'},{'03','04'},{'02','04'},{'12','13'},{'13','14'},{'12','14'})}
bases2, tabs, rep = joints(bases, fp, tags, fused)
for r in rep: print(r[0][:2], r[1][:2], 'seam', r[2], 'zeljeno', r[3], 'postavljeno', r[4], r[5])
print("ukupno spojeva", len(tabs))
pickle.dump((bases2, [(s,r,list(t.exterior.coords),pr) for s,r,t,pr in tabs], fp), open('joints.pkl','wb'))
