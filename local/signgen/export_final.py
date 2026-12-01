import os, shutil, glob, pickle, numpy as np, trimesh, shapely
from shapely.ops import unary_union
exec(open('run_joints.py').read().split("fp = {t: footprint(t)")[0])    # ns, tags, SRC
cb = pickle.load(open('cable.pkl','rb')); bases3, groove_raw, rebate_raw = cb['bases3'], cb['groove_raw'], cb['rebate_raw']
RD = cb['RD']; COVER_T = 0.6; COVER_CLR = 0.12
D12, D3, GW, GD = cb['dims']; BASE_T = ns['BASE_T']; H = BASE_T + CFG['depth']; PAD_T = CFG['pad_t']
fp = pickle.load(open('joints.pkl','rb'))[2]
from shapely.geometry import Point
_holes = []
for c_ in cb['chosen']:
    for p_ in (c_[2], c_[3]):
        if not any(abs(p_[0]-q[0]) < .01 and abs(p_[1]-q[1]) < .01 for q in _holes): _holes.append(p_)
PAD = unary_union([unary_union(rebate_raw).buffer(1.5) if isinstance(rebate_raw, list) else rebate_raw.buffer(1.5)] + [Point(p).buffer(D3/2 + 3.0) for p in _holes])   # tamo gde su kanali: podloga ostaje 3 mm
cav, mic = pickle.load(open('cav.pkl','rb'))
clusters = [['06','07','08'], ['02','03','04'], ['12','13','14']]
T = {t[:2]: t for t in tags}
f32 = lambda mm: (setattr(mm, 'vertices', mm.vertices.astype(np.float32).astype(np.float64)) or mm)
def poly1(g):
    g = shapely.set_precision(g, 0.001)
    return g if g.geom_type == 'Polygon' else max([q for q in shapely.get_parts(g) if q.geom_type == 'Polygon'], key=lambda q: q.area)
def extrude(g, h, z0=0.0):
    m = trimesh.creation.extrude_polygon(poly1(g), h); m.apply_translation([0, 0, z0]); return f32(m)
def groove_mesh(g, rebate=None):
    out = []
    for geom, depth in ((g, GD), (rebate, RD)):
        if geom is None or geom.is_empty: continue
        geom = shapely.set_precision(geom, 0.001)
        out += [extrude(q, depth + 0.3, -0.3) for q in shapely.get_parts(geom) if q.geom_type == 'Polygon' and q.area > 0.5]   # izlazi ispod ploce
    return out
def piece_mesh(tg):
    bm = extrude(bases3[tg], BASE_T)
    pd_ = PAD.intersection(bases3[tg])
    if pd_.area > 1: bm = trimesh.boolean.union([bm] + [extrude(q, PAD_T) for q in shapely.get_parts(pd_) if q.geom_type == 'Polygon' and q.area > 1], engine='manifold')
    gm = groove_mesh(groove_raw.intersection(bases3[tg]), rebate_raw.intersection(bases3[tg]))
    if gm: bm = trimesh.boolean.difference([bm] + gm, engine='manifold')
    body = f32(trimesh.load(f"{SRC}/{tg}_telo.stl")); body.apply_translation([0, 0, BASE_T])
    m = trimesh.boolean.union([bm, f32(body)], engine='manifold')
    m.vertices = m.vertices.astype(np.float32).astype(np.float64)
    m.update_faces(m.nondegenerate_faces()); m.merge_vertices(); m.remove_unreferenced_vertices()
    return m
FILLB = 0.05
def cluster_mesh(nums):
    ts = [T[n] for n in nums]
    base = unary_union([bases3[t] for t in ts]).buffer(0.2, join_style=2).buffer(-0.2, join_style=2)
    base = poly1(base); base = shapely.Polygon(base.exterior, [h for h in base.interiors if shapely.Polygon(h).area > 5])
    walls = unary_union([fp[t] for t in ts])
    closed = walls.buffer(0.25, join_style=2).buffer(-0.25, join_style=2)
    fill = closed.difference(walls)
    cavp = unary_union([shapely.Polygon(p.exterior).difference(p) for t in ts for p in shapely.get_parts(fp[t]) if p.geom_type == 'Polygon'])
    fill = fill.difference(cavp.buffer(0.05))
    allw = unary_union([walls, fill]) if not fill.is_empty else walls
    pockets = [shapely.Polygon(h) for q in shapely.get_parts(allw) if q.geom_type == 'Polygon' for h in q.interiors
               if shapely.Polygon(h).area < 15 and not shapely.Polygon(h).intersects(cavp.buffer(-0.3))]
    fills = [g for g in shapely.get_parts(fill) if g.area > 0.05 and g.geom_type == 'Polygon'] + pockets
    parts = [extrude(base, BASE_T)]
    pd_ = PAD.intersection(base)
    if pd_.area > 1: parts[0] = trimesh.boolean.union(parts + [extrude(q, PAD_T) for q in shapely.get_parts(pd_) if q.geom_type == 'Polygon' and q.area > 1], engine='manifold')
    gm = groove_mesh(groove_raw.intersection(base), rebate_raw.intersection(base))
    if gm: parts[0] = trimesh.boolean.difference(parts + gm, engine='manifold')
    for t in ts:
        m = f32(trimesh.load(f"{SRC}/{t}_telo.stl")); m.apply_translation([0, 0, BASE_T]); parts.append(m)
    for g in fills: parts.append(extrude(g.buffer(FILLB), H))
    m = trimesh.boolean.union(parts, engine='manifold')
    if '14' in nums:      # zaobljena izbocina za USB-C konektor + bocna rupa 12 mm
        import bulge as BG
        bl = cb['bulge']; N = np.array(bl['N'])
        sh = extrude(bl['shell'], H - BASE_T - 0.05, BASE_T)
        pk = extrude(bl['pocket'], BG.Z_TOP_POCKET - BG.Z_FLOOR, BG.Z_FLOOR)
        cyl = trimesh.creation.cylinder(radius=D12/2, height=6.0, sections=96)
        R = trimesh.geometry.align_vectors(np.array([0, 0, 1.0]), np.array([N[0], N[1], 0.0]))
        cyl.apply_transform(R); p0 = np.array(bl['hole_p0']); cyl.apply_translation([p0[0] + N[0]*2.0, p0[1] + N[1]*2.0, BG.Z_HOLE])
        m = trimesh.boolean.union([m, sh], engine='manifold')
        m = trimesh.boolean.difference([m, pk, f32(cyl)], engine='manifold')
    m.vertices = m.vertices.astype(np.float32).astype(np.float64)
    m.update_faces(m.nondegenerate_faces()); m.merge_vertices(); m.remove_unreferenced_vertices()
    return m
files = {
    'Crno_podloga_i_zidovi_1_levo_BEB':   ['01', ['02','03','04'], '05'],
    'Crno_podloga_i_zidovi_2_sredina_cucla': [['06','07','08']],
    'Crno_podloga_i_zidovi_3_desno_TEKA': ['09', '10', '11', ['12','13','14']],
}
out = 'STL_Beboteka_50_final'; shutil.rmtree(out, ignore_errors=True); os.makedirs(out)
def _cl(i):
    global FILLB
    for FILLB in (0.05, 0.06, 0.04, 0.07, 0.03, 0.08, 0.055, 0.045):
        mm_ = cluster_mesh(i)
        import io; rl = trimesh.load(io.BytesIO(mm_.export(file_type='stl')), file_type='stl')
        if rl.is_watertight and rl.is_winding_consistent: return mm_
    return mm_
MAN = {}
for name, items in files.items():
    ms = [_cl(i) if isinstance(i, list) else piece_mesh(T[i]) for i in items]
    keep = []
    for mm in ms:
        for b in mm.split(only_watertight=False):
            if abs(b.volume) > 1.0: keep.append(b)
    m = trimesh.util.concatenate(keep); _off = m.bounds[0].copy(); m.apply_translation(-m.bounds[0])
    MAN[name + '.stl'] = [float(_off[0]), float(_off[1]), float(_off[2])]
    m.export(f"{out}/{name}.stl"); print(name, m.extents.round(1))
import json; json.dump(dict(black=MAN, base_t=BASE_T), open('manifest_black.json', 'w'))
# poklopci kanala
covs = [shapely.set_precision(c.buffer(-COVER_CLR), 0.001) for c in shapely.get_parts(unary_union(list(shapely.get_parts(rebate_raw)))) ]
covs = [poly1(c) for c in covs]
cmeshes = []
x = y = rowh = 0.0; M = 245.0
cinfo = []
for i, c in enumerate(sorted(covs, key=lambda q: -q.bounds[3] + q.bounds[1])):
    minx, miny, maxx, maxy = c.bounds; w, h = maxx - minx, maxy - miny
    if w < h and w < 20: pass
    if x + w > M: x = 0; y += rowh + 3; rowh = 0
    m = trimesh.creation.extrude_polygon(c, COVER_T); m.apply_translation([x - minx, y - miny, 0]); cmeshes.append(m)
    cinfo.append((i + 1, round(w, 1), round(h, 1), round(c.area, 1)))
    x += w + 3; rowh = max(rowh, h)
cm = trimesh.util.concatenate(cmeshes); cm.export(f"{out}/Poklopci_kanala.stl")
print('poklopci:', len(covs), 'ekstenti', cm.extents.round(1))
for f in glob.glob('STL_Beboteka_50_spojevi/Difuzori_*.stl'): shutil.copy(f, out)
