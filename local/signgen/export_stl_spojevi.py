import os, shutil, glob
import numpy as np, trimesh, shapely
from shapely.ops import unary_union
src = (open('build_3mf_v2.py').read().replace('SRC = "out16"', 'SRC = "out8"').replace('OFFSET = 13.0', 'OFFSET = 6.5')
       .replace('area > 1500', 'area > 400').replace('line.length / 2.0', 'line.length / 1.0'))
ns = {}
exec(src[:src.index("plates = []")], ns)          # parts, pack, geoms, bases, tags ...
geoms, bases, tags, SRC, BASE_T = ns['geoms'], ns['bases'], ns['tags'], ns['SRC'], ns['BASE_T']
import pickle
bases = pickle.load(open('joints.pkl','rb'))[0]

# --- crni deo: sklopljeno, grupisano po x (svaka grupa staje na ploču 256x256)
def num(t): return int(t.split("_")[0])
groups = [[t for t in tags if num(t) <= 5], [t for t in tags if 6 <= num(t) <= 8], [t for t in tags if num(t) >= 9]]
def extent(group):
    u = unary_union([bases[t] for t in group]).bounds
    return u[2] - u[0], u[3] - u[1]
print("grupe:", [[t[:2] for t in g] for g in groups], [tuple(round(v) for v in extent(g)) for g in groups])
assert all(max(extent(g)) <= 250 for g in groups)

def piece_mesh(tg):
    body = trimesh.load(f"{SRC}/{tg}_telo.stl"); body.apply_translation([0, 0, BASE_T])
    bq = shapely.set_precision(bases[tg], 0.001)
    bq = max(bq.geoms, key=lambda q: q.area) if bq.geom_type == 'MultiPolygon' else bq
    bm = trimesh.creation.extrude_polygon(bq, BASE_T)
    return trimesh.boolean.union([bm, body], engine="manifold")

out = "STL_Beboteka_50_spojevi"; shutil.rmtree(out, ignore_errors=True); os.makedirs(out)
names = {0: "levo_BEB", 1: "sredina_cucla", 2: "desno_TEKA"}
for gi, g in enumerate(groups):
    m = trimesh.util.concatenate([piece_mesh(t) for t in g])
    m.apply_translation(-m.bounds[0])
    m.export(f"{out}/Crno_podloga_i_zidovi_{gi+1}_{names[gi]}.stl")

# --- difuzori po bojama, spakovani na ploču
faces = [p for p in ns['parts'] if p['group'] == 'lice']
bycolor = {}
for p in faces: bycolor.setdefault(p['color'], []).append(p)
for c, items in bycolor.items():
    bins = ns['pack'](items)
    for bi, placed in enumerate(bins):
        ms = []
        for p, x, y in placed:
            m = p['mesh'].copy(); m.apply_translation([ns['MARGIN'] + x, ns['MARGIN'] + y, 0]); ms.append(m)
        m = trimesh.util.concatenate(ms)
        m.export(f"{out}/Difuzori_{c}{'' if len(bins) == 1 else '_' + str(bi + 1)}.stl")
for f in sorted(glob.glob(out + "/*.stl")):
    m = trimesh.load(f); print(os.path.basename(f), m.extents.round(0), "zatvoren" if m.is_watertight else "NIJE ZATVOREN")
