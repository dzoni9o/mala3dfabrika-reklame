import os, pickle, zipfile, glob, math
import numpy as np, trimesh
from shapely import wkb, wkt
from shapely.geometry import Polygon, box
from shapely.ops import unary_union
import sign_letters as s

SRC = "out16"; OUT = "Beboteka_reklama_v2.3mf"
BED = 256.0; MARGIN = 4.0; GAP = 6.0; STRIDE = BED * 1.2
PLATE_T = 3.0; PLATE_OFFSET = 13.0; SECTIONS = 4
COLOR_HEX = {"crna": "#1A1A1A", "plava": "#50B9ED", "roze": "#EE7FA2", "zuta": "#FBBC47",
             "narandzasta": "#FAA555", "zelena": "#55C1AC", "ljubicasta": "#977FB7"}
FIL = ["crna", "plava", "roze", "zuta", "narandzasta", "zelena", "ljubicasta"]   # extruder 1..7

man = pickle.load(open(f"{SRC}/manifest.pkl", "rb"))
geoms = {}
for tag, kind, g in man:
    try: geoms[tag] = wkb.loads(g, hex=True)
    except Exception: geoms[tag] = wkt.loads(g)

parts = []   # dict(name, mesh(local), color, group)
def add(name, mesh, color, group):
    m = mesh.copy()
    if not m.is_watertight:
        m.merge_vertices(); m.update_faces(m.nondegenerate_faces()); m.remove_unreferenced_vertices()
        trimesh.repair.fill_holes(m); trimesh.repair.fix_normals(m)
        if not m.is_watertight:
            m = trimesh.Trimesh(m.vertices, m.faces, process=True); trimesh.repair.fill_holes(m)
        print(name, "popravljen" if m.is_watertight else "NIJE ZATVOREN")
    m.apply_translation(-m.bounds[0]); m.apply_translation([0, 0, 0])
    parts.append(dict(name=name, mesh=m, color=color, group=group))

# --- podloga po elementu (Voronoi podela crne ivice), spojena sa zidovima u jedan komad
import shapely
from shapely.geometry import MultiPoint, Point
from shapely.strtree import STRtree
OFFSET = 13.0; BASE_T = 3.0
tags = sorted(geoms)
sil = unary_union([g.buffer(OFFSET, join_style=1) for g in geoms.values()])
sps = list(sil.geoms) if sil.geom_type == "MultiPolygon" else [sil]
sil = unary_union([Polygon(p.exterior, [h for h in p.interiors if Polygon(h).area > 1500]) for p in sps])
pts, owner = [], []
for tg in tags:
    bd = geoms[tg].boundary
    for line in (list(bd.geoms) if bd.geom_type == "MultiLineString" else [bd]):
        n = max(8, int(line.length / 2.0))
        for k in range(n):
            pts.append(line.interpolate(k / n, normalized=True)); owner.append(tg)
from shapely.ops import voronoi_diagram
vor = voronoi_diagram(MultiPoint(pts), envelope=sil.buffer(50))
tree = STRtree(pts)
cells = {tg: [] for tg in tags}
for cell in vor.geoms:
    for idx in tree.query(cell, predicate="contains"):
        cells[owner[idx]].append(cell); break
bases = {}
for tg in tags:
    reg = unary_union(cells[tg]).intersection(sil)
    reg = unary_union([reg.buffer(-0.15), geoms[tg].buffer(0.3)]).buffer(0)
    if reg.geom_type == "MultiPolygon": reg = max(reg.geoms, key=lambda q: q.area)
    other = unary_union([geoms[o] for o in tags if o != tg]).buffer(0.05)
    reg = reg.difference(other)
    if reg.geom_type == "MultiPolygon": reg = max(reg.geoms, key=lambda q: q.area)
    reg = reg.buffer(-0.1, join_style=1).buffer(0.1, join_style=1)     # ukloni tačke dodira (pinch)
    if reg.geom_type == "MultiPolygon": reg = max(reg.geoms, key=lambda q: q.area)
    bases[tg] = reg
parts = []
def add(name, mesh, color, group):
    m = mesh.copy(); m.apply_translation(-m.bounds[0])
    parts.append(dict(name=name, mesh=m, color=color, group=group))
for f in sorted(glob.glob(f"{SRC}/*_telo.stl")):
    base = os.path.basename(f)[:-9]; color = base.split("_", 1)[1]
    body = trimesh.load(f); body.apply_translation([0, 0, BASE_T])
    import shapely
    bq = shapely.set_precision(bases[base], 0.001)
    bq = max(bq.geoms, key=lambda q: q.area) if bq.geom_type == 'MultiPolygon' else bq
    bm = trimesh.creation.extrude_polygon(bq, BASE_T)
    comb = trimesh.boolean.union([bm, body], engine="manifold")
    add(base + "_podloga_i_zidovi", comb, "crna", "telo")
    lice = f.replace("_telo", "_lice")
    add(base + "_difuzor", trimesh.load(lice), color, "lice")
for f in sorted(glob.glob(f"{SRC}/*_ravno.stl")):
    base = os.path.basename(f)[:-10]
    raise SystemExit("ravni deo " + base + " nije podržan u v2")

# --- raspored na ploče (MaxRects, dozvoljena rotacija 90 stepeni)
usable = BED - 2 * MARGIN
def rotate90(p):
    m = p["mesh"].copy()
    m.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, [0, 0, 1]))
    m.apply_translation(-m.bounds[0]); q = dict(p); q["mesh"] = m; return q

class Bin:
    def __init__(self): self.free = [(0.0, 0.0, usable, usable)]; self.placed = []
    def try_place(self, w, h):
        best = None
        for (x, y, fw, fh) in self.free:
            if w <= fw and h <= fh:
                score = (min(fw - w, fh - h), max(fw - w, fh - h))
                if best is None or score < best[0]: best = (score, x, y)
        return best
    def place(self, p, x, y, w, h):
        w2, h2 = w + GAP, h + GAP
        new_free = []
        for (fx, fy, fw, fh) in self.free:
            if x >= fx + fw or x + w2 <= fx or y >= fy + fh or y + h2 <= fy:
                new_free.append((fx, fy, fw, fh)); continue
            if x > fx: new_free.append((fx, fy, x - fx, fh))
            if x + w2 < fx + fw: new_free.append((x + w2, fy, fx + fw - x - w2, fh))
            if y > fy: new_free.append((fx, fy, fw, y - fy))
            if y + h2 < fy + fh: new_free.append((fx, y + h2, fw, fy + fh - y - h2))
        self.free = [r for r in new_free if not any(o != r and o[0] <= r[0] and o[1] <= r[1] and o[0]+o[2] >= r[0]+r[2] and o[1]+o[3] >= r[1]+r[3] for o in new_free)]
        self.placed.append((p, x, y))

def pack(items):
    items = sorted(items, key=lambda p: -(p["mesh"].extents[0] * p["mesh"].extents[1]))
    bins = []
    for p in items:
        best = None
        for bi, b in enumerate(bins):
            for rot in (False, True):
                q = rotate90(p) if rot else p
                w, h = q["mesh"].extents[0], q["mesh"].extents[1]
                r = b.try_place(w, h)
                if r and (best is None or (r[0], bi) < (best[0], best[1])): best = (r[0], bi, q, r[1], r[2], w, h)
        if best is None:
            b = Bin(); bins.append(b); q = p
            if q["mesh"].extents[0] > usable or q["mesh"].extents[1] > usable:
                q = rotate90(p)
            w, h = q["mesh"].extents[0], q["mesh"].extents[1]
            if w > usable or h > usable: raise SystemExit(f"{p['name']} ne staje: {w:.0f}x{h:.0f}")
            r = b.try_place(w, h); best = (r[0], len(bins) - 1, q, r[1], r[2], w, h)
        _, bi, q, x, y, w, h = best
        bins[bi].place(q, x, y, w, h)
    return [b.placed for b in bins]

plates = []
black = [p for p in parts if p["color"] == "crna"]
for pl in pack(black): plates.append(("Crna: podloga + zidovi slova", pl))
faces = [p for p in parts if p["color"] != "crna"]
by_color = {}
for p in faces: by_color.setdefault(p["color"], []).append(p)
groups = [["roze", "zuta", "plava"], ["ljubicasta", "narandzasta", "zelena"]]
for cols in groups:
    for pl in pack([p for c in cols for p in by_color.get(c, [])]):
        plates.append(("Lica: " + ", ".join(cols), pl))

# --- upis 3MF
objs, items, cfg_objs, cfg_plates = [], [], [], []
oid = 0
for pi, (pname, placed) in enumerate(plates):
    ox = pi * STRIDE
    inst = []
    for p, x, y in placed:
        oid += 1
        m = p["mesh"]
        v = " ".join(f'<vertex x="{a:.9g}" y="{b:.9g}" z="{c:.9g}"/>' for a, b, c in m.vertices)
        t = " ".join(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in m.faces)
        objs.append(f'<object id="{oid}" name="{p["name"]}" type="model"><mesh><vertices>{v}</vertices><triangles>{t}</triangles></mesh></object>')
        items.append(f'<item objectid="{oid}" transform="1 0 0 0 1 0 0 0 1 {ox + MARGIN + x:.4f} {MARGIN + y:.4f} 0" printable="1"/>')
        ext = FIL.index(p["color"]) + 1
        cfg_objs.append(f'<object id="{oid}"><metadata key="name" value="{p["name"]}"/><metadata key="extruder" value="{ext}"/></object>')
        inst.append(f'<model_instance><metadata key="object_id" value="{oid}"/><metadata key="instance_id" value="0"/></model_instance>')
    cfg_plates.append(f'<plate><metadata key="plater_id" value="{pi+1}"/><metadata key="plater_name" value="{pname}"/><metadata key="locked" value="false"/>{"".join(inst)}</plate>')

model = ('<?xml version="1.0" encoding="UTF-8"?>\n<model unit="millimeter" xml:lang="en-US" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">'
         '<metadata name="Application">BambuStudio-02.00.00.00</metadata><metadata name="BambuStudio:3mfVersion">1</metadata>'
         f'<resources>{"".join(objs)}</resources><build>{"".join(items)}</build></model>')
cfg = '<?xml version="1.0" encoding="UTF-8"?>\n<config>' + "".join(cfg_objs) + "".join(cfg_plates) + "</config>"
import json
proj = {"printer_model": "Bambu Lab A1", "printer_settings_id": "Bambu Lab A1 0.4 nozzle", "nozzle_diameter": ["0.4"],
        "printable_area": ["0x0", "256x0", "256x256", "0x256"], "printable_height": "256",
        "filament_colour": [COLOR_HEX[c] for c in FIL], "filament_type": ["PLA"] * len(FIL),
        "filament_settings_id": ["Bambu PLA Basic @BBL A1"] * len(FIL)}
ct = ('<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
      '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
      '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>'
      '<Default Extension="config" ContentType="text/xml"/></Types>')
rels = ('<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')
with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
    z.writestr("[Content_Types].xml", ct); z.writestr("_rels/.rels", rels)
    z.writestr("3D/3dmodel.model", model); z.writestr("Metadata/model_settings.config", cfg)
    z.writestr("Metadata/project_settings.config", json.dumps(proj, indent=1))
print(f"{oid} objekata na {len(plates)} ploča")
for i, (n, pl) in enumerate(plates, 1): print(i, n, len(pl), "delova")
