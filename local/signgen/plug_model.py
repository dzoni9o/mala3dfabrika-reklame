#!/usr/bin/env python3
"""Logo sa tamnim telom i svetlim delovima (npr. utikač) -> prednja školjka + difuzori + zadnja ploča + 3D pregled."""
import sys, os, json, zipfile
import numpy as np, cv2, trimesh
from shapely.geometry import Polygon, LineString, box
from shapely.ops import unary_union
from shapely import affinity

img_path, out = sys.argv[1], sys.argv[2]
H_MM = float(sys.argv[3]) if len(sys.argv) > 3 else 230.0
MOUNT = sys.argv[4] if len(sys.argv) > 4 else 'oba'      # zid | sto | oba
WALL_ON = MOUNT in ('zid', 'oba'); TABLE_ON = MOUNT in ('sto', 'oba')
WALL, FACE, TOL, LEDGE, DEPTH, BACK, DIFF = 1.6, 1.6, 0.15, 1.0, 17.0, 1.6, 1.6
os.makedirs(out + '/preview', exist_ok=True)

im = cv2.imread(img_path, cv2.IMREAD_UNCHANGED)
solid = (im[:, :, 3] > 128)
rgb = im[:, :, :3]
lit_m = (solid & (rgb.max(-1) > 85)).astype(np.uint8) * 255
sil_m = solid.astype(np.uint8) * 255
ys, xs = np.where(solid); x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
mm = H_MM / (y1 - y0)

def polys(mask, min_area):
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    cs, h = cv2.findContours(mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE); res = []
    for i, c in enumerate(cs):
        if h[0][i][3] != -1 or cv2.contourArea(c) < min_area: continue
        p = Polygon(c[:, 0, :]).simplify(0.6)
        res.append(p.buffer(0))
    return res
def tomm(p):
    p = affinity.scale(p, mm, -mm, origin=(0, 0)); return affinity.translate(p, -x0 * mm, y1 * mm)

sil = unary_union([tomm(p) for p in polys(sil_m, 500)])
sil = sil.buffer(0.5).buffer(-0.5)
lits = [tomm(p) for p in polys(lit_m, 150)]
# najmanja širina svetlog dela: smeh je uzak -> debljamo ga na min 9 mm
def fix(p):
    w = 2 * p.area / max(p.length, 1e-6)
    return p.buffer((9 - w) / 2 + 0) if w < 9 else p
lits = [fix(p).intersection(sil.buffer(-WALL - 1)) for p in lits]
print('izvučeno', len(lits), 'svetlih delova; veličina', round(sil.bounds[2]-sil.bounds[0],1), 'x', round(sil.bounds[3]-sil.bounds[1],1), 'mm')

def ext(poly, z0, z1):
    parts = [poly] if poly.geom_type == 'Polygon' else list(poly.geoms)
    ms = []
    for g in parts:
        if g.is_empty or g.area < 0.5: continue
        m = trimesh.creation.extrude_polygon(g, z1 - z0); m.apply_translation([0, 0, z0]); ms.append(m)
    return trimesh.util.concatenate(ms)
def union(*ms):
    r = ms[0]
    for m in ms[1:]: r = r.union(m, engine='manifold')
    return r

zt = DEPTH; zf = DEPTH - FACE
openings = unary_union(lits)
face = sil.difference(openings)                               # prednja ploča sa otvorima
rings = unary_union([p.buffer(LEDGE + WALL).difference(p.buffer(LEDGE)) for p in lits]).intersection(sil)
outline = sil.difference(sil.buffer(-WALL))
walls = unary_union([rings, outline])
from shapely.geometry import Point
def P(px, py): return Point((px - x0) * mm, (y1 - py) * mm)
BOSS = [P(300, 800), P(700, 800), P(500, 430)]
STAND_BOSS = [P(440, 840), P(560, 840)] if TABLE_ON else []
KEY = [P(360, 450), P(640, 450)] if WALL_ON else []
ENTRY = P(200, 630)                     # ulaz USB-C: leva strana tela, vodoravno
ALLB = BOSS + STAND_BOSS
bosses = unary_union([b.buffer(3.6) for b in ALLB])
shell = union(ext(face, zf, zt), ext(walls.difference(openings), BACK, zf), ext(bosses.difference(openings), BACK, zf))
for b in ALLB:
    cyl = trimesh.creation.cylinder(radius=1.3, height=11, sections=24); cyl.apply_translation([b.x, b.y, BACK + 5.5 - 0.01]); shell = shell.difference(cyl, engine='manifold')
ez = (BACK + zf) / 2
ent = trimesh.creation.cylinder(radius=6.1, height=WALL + 8, sections=48)
ent.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [0, 1, 0])); ent.apply_translation([ENTRY.x + WALL / 2 - 2, ENTRY.y, ez])
shell = shell.difference(ent, engine='manifold')
# žičani prolazi 3.5x3.5 kroz zidove prstenova između svetlih delova (centar-centar)
cs = sorted([p.centroid for p in lits], key=lambda c: c.x)
cuts = []
hub = max(lits, key=lambda p: p.area).centroid
for p in lits:
    c = p.centroid
    if c.equals(hub): continue
    ln = LineString([hub, c]).buffer(1.75, cap_style=2)
    cuts.append(ext(ln.intersection(rings.buffer(0.2)), BACK, BACK + 3.5))
for c in cuts:
    if len(c.vertices): shell = shell.difference(c, engine='manifold')
backp = sil.buffer(-0.2)
holes = [b.buffer(1.7) for b in ALLB]
def keyhole(c): return unary_union([c.buffer(5.0), LineString([(c.x, c.y), (c.x, c.y + 8)]).buffer(2.6, cap_style=1)])
backp = backp.difference(unary_union(holes + [keyhole(k) for k in KEY]))
back = ext(backp, 0, BACK)
diffs = [ext(p.buffer(LEDGE - TOL), zf - DIFF, zf) for p in lits]

stand = None
if TABLE_ON:
    X0 = min(b.x for b in STAND_BOSS) - 10; X1 = max(b.x for b in STAND_BOSS) + 10; YT = max(b.y for b in STAND_BOSS) + 8
    cx = (X0 + X1) / 2; FW, FD_BACK, FD_FRONT, FT, RT = 100.0, 65.0, 28.0, 3.0, 6.0
    def bx(x0_, x1_, y0_, y1_, z0_, z1_):
        b_ = trimesh.creation.box(extents=[x1_ - x0_, y1_ - y0_, z1_ - z0_]); b_.apply_translation([(x0_ + x1_) / 2, (y0_ + y1_) / 2, (z0_ + z1_) / 2]); return b_
    riser = bx(X0, X1, 0, YT, -RT, 0)
    foot = bx(cx - FW / 2, cx + FW / 2, -FT, 0, -FD_BACK, FD_FRONT)
    gus = []
    for gx in (X0 + 1.5, X1 - 1.5):                     # trouglasta rebra 3 mm
        tri = Polygon([(0, 0), (0, 45), (-FD_BACK * 0.75, 0)])    # (z, y)
        g_ = trimesh.creation.extrude_polygon(tri, 3.0)             # extruzija po z -> kasnije rotacija
        g_.apply_transform(trimesh.transformations.rotation_matrix(-np.pi / 2, [0, 1, 0]))   # ekstruzija po x
        g_.apply_translation([gx - 1.5, 0, 0]); gus.append(g_)
    stand = union(riser, foot, *gus)
    for b_ in STAND_BOSS:
        c_ = trimesh.creation.cylinder(radius=1.7, height=RT + 2, sections=24); c_.apply_translation([b_.x, b_.y, -RT / 2]); stand = stand.difference(c_, engine='manifold')

COL = ['#f5f5f0', '#ffd60a', '#f5f5f0', '#ffd60a', '#f5f5f0']
items = []
def save(name, m, kind, color, label):
    m.export(f'{out}/preview/{name}'); items.append(dict(file=name, kind=kind, color=color, label=label))
save('Crno_prednja_skoljka.stl', shell, 'black', '#1b1b1d', 'skoljka_1_')
save('Crno_zadnja_ploca.stl', back, 'black', '#1b1b1d', 'ploca_2_')
if stand is not None: save('Crno_stalak.stl', stand, 'black', '#26262a', 'stalak_3_')
# boje: žuta ako je piksel u originalu žut
for i, p in enumerate(lits):
    c = tomm(p).centroid if False else p.representative_point()
    px = int(x0 + c.x / mm); py = int(y1 - c.y / mm)
    b, g, r = [int(v) for v in rgb[min(max(py,0),rgb.shape[0]-1), min(max(px,0),rgb.shape[1]-1)]]
    col = '#ffd60a' if (r > 200 and b < 120) else '#f5f5f0'
    save(f'{i+1:02d}_difuzor.stl', diffs[i], 'diffuser', col, f'difuzor_{i+1}')
json.dump(dict(items=items, size=[round(sil.bounds[2]-sil.bounds[0],1), round(sil.bounds[3]-sil.bounds[1],1), DEPTH]), open(f'{out}/preview/manifest.json', 'w'))

# STL za štampu (difuzori leže licem na stolu)
os.makedirs(out + '/STL', exist_ok=True)
sh = shell.copy(); sh.apply_transform(trimesh.transformations.reflection_matrix([0, 0, DEPTH/2], [0, 0, 1])); sh.apply_translation([0,0,0])
sh.export(out + '/STL/Crno_prednja_skoljka_licem_dole.stl'); back.export(out + '/STL/Crno_zadnja_ploca.stl')
if stand is not None:
    st_ = stand.copy(); st_.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [1, 0, 0]))   # noga na sto
    st_.apply_translation([0, 0, -st_.bounds[0][2]]); st_.export(out + '/STL/Crno_stalak_za_sto.stl')
for i, d in enumerate(diffs): d.export(f'{out}/STL/Difuzor_{i+1}.stl')
black = shell.volume + back.volume + (stand.volume if stand is not None else 0)
stats = dict(black_cm3=round(black / 1000, 1), black_g=round(black / 1000 * 1.24), files=[dict(name=n, size=[round(x,1) for x in m.extents[:2]], cm3=round(m.volume/1000,1)) for n, m in [('Crno_prednja_skoljka', shell), ('Crno_zadnja_ploca', back)] + ([('Crno_stalak', stand)] if stand is not None else [])])
ok = all(m.is_watertight for m in [shell, back] + diffs + ([stand] if stand is not None else []))
print(stats, 'watertight:', ok)
json.dump(dict(ok=bool(ok), stats=stats), open(out + '/result.json', 'w'), default=float)
with zipfile.ZipFile(out + '/Beboteka_STL.zip', 'w') as z:
    for f in os.listdir(out + '/STL'): z.write(f'{out}/STL/{f}', f)
