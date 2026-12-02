#!/usr/bin/env python3
"""Generator reklame v3: zadnja ploča (zid, ključaonice, LED traka, jedna uzdignuta zona za USB-C)
+ prednja ploča sa odstojnicima (cevi sa rupom po sredini) + difuzori.

python sign_v3.py slika.png izlazni_folder [--max 230] [--entry-side left|right|bottom] [--entry-pos 0.5] ...
"""
import io
import itertools
import shapely
import argparse, json, os, sys, zipfile, math
import numpy as np, cv2, trimesh
from shapely.geometry import Polygon, Point, LineString, box
from shapely.ops import unary_union, nearest_points
from shapely import affinity
from shapely.prepared import prep

ap = argparse.ArgumentParser()
ap.add_argument('image'); ap.add_argument('out')
ap.add_argument('--max', type=float, default=230.0, help='duža strana natpisa, mm')
ap.add_argument('--depth', type=float, default=20.0, help='ukupna debljina, mm')
ap.add_argument('--back', type=float, default=2.0, help='debljina zadnje ploče')
ap.add_argument('--wall', type=float, default=1.6)
ap.add_argument('--face', type=float, default=1.6, help='debljina prednje ploče')
ap.add_argument('--strip', type=float, default=10.0, help='širina LED trake, mm')
ap.add_argument('--hole', type=float, default=12.1, help='prečnik rupe za USB-C, mm')
ap.add_argument('--entry-side', default='left', choices=['left', 'right', 'bottom'])
ap.add_argument('--entry-pos', type=float, default=0.5, help='0..1 duž te strane (od dole / od leve)')
ap.add_argument('--pocket-depth', type=float, default=22.0)
ap.add_argument('--pocket-width', type=float, default=20.0)
ap.add_argument('--pocket-wall', type=float, default=1.8, help='debljina zida kutije za USB-C, mm')
ap.add_argument('--backer', default='auto', choices=['auto', 'none', 'contour', 'rect'], help='podloga: auto = samo kad je motiv iz više delova')
ap.add_argument('--backer-margin', type=float, default=6.0, help='rub podloge oko motiva, mm')
ap.add_argument('--tubes', default=None, help='JSON [[x,y],...] mm: ručno postavljeni odstojnici (preglasava automatiku)')
ap.add_argument('--keys', default=None, help='JSON [[x,y],...] mm: ručno postavljene ključaonice')
ap.add_argument('--lit-mask', default=None, help='PNG maska: belo = svetli (preglasava automatiku)')
ap.add_argument('--ring-gap', type=float, default=2.0, help='koliko su krace pregrade oko svetlih delova od zadnje ploce, mm')
ap.add_argument('--ring-wall', type=float, default=1.0, help='debljina pregrada oko svetlih delova, mm')
ap.add_argument('--lit-mode', default='auto', choices=['auto', 'bright', 'color', 'dark', 'features'], help='sta svetli: svetli pikseli / samo obojeni / tamni pikseli')
a = ap.parse_args()

WALL, FACE, BACK, DEPTH = a.wall, a.face, a.back, a.depth
DEPTH_MIN = BACK + a.hole + 2.0 + FACE + 0.1            # manje od ovoga rupa za USB-C ne staje u zonu
_raised = DEPTH < DEPTH_MIN - 0.01
if _raised: DEPTH = DEPTH_MIN
RW, RGAP = a.ring_wall, a.ring_gap
TOL, LEDGE, DIFF, PW = 0.15, 1.0, 1.6, a.pocket_wall
Zf = DEPTH - FACE                       # donja ivica prednje ploče
MIN_LIT = max(a.strip - 2 * LEDGE + 1.0, 6.0)
os.makedirs(a.out + '/preview', exist_ok=True); os.makedirs(a.out + '/STL', exist_ok=True)
warn = []
warn_img = None
if _raised: warn.append('debljina povećana na %.1f mm: manje ne dozvoljava rupa za USB-C od %.1f mm' % (DEPTH, a.hole))

# ---------- slika -> siluete ----------
im = cv2.imread(a.image, cv2.IMREAD_UNCHANGED)
if im.ndim == 2: im = cv2.cvtColor(im, cv2.COLOR_GRAY2BGRA)
if im.shape[2] == 3: im = np.dstack([im, np.full(im.shape[:2], 255, np.uint8)])
rgb = im[:, :, :3]
if (im[:, :, 3] < 250).any(): solid = im[:, :, 3] > 128
else:                                                   # nema providnosti: pozadina = najčešća boja na ivici slike
    _b = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]]).astype(int)
    _u, _c = np.unique(_b // 8, axis=0, return_counts=True); _bg = np.median(_b[(_b // 8 == _u[_c.argmax()]).all(1)], axis=0)
    _cand = (np.abs(rgb.astype(int) - _bg).max(-1) <= 40).astype(np.uint8)
    _n, _lb = cv2.connectedComponents(_cand, connectivity=4)                 # pozadina je samo ono što je spojeno sa ivicom slike
    _bl = np.unique(np.concatenate([_lb[0], _lb[-1], _lb[:, 0], _lb[:, -1]])); _bl = _bl[_bl > 0]
    solid = ~np.isin(_lb, _bl)                                                # crne oči/usta unutar motiva ostaju motiv i kad je pozadina crna
    solid = cv2.morphologyEx(solid.astype(np.uint8), cv2.MORPH_OPEN, np.ones((2, 2), np.uint8)) > 0
    if solid.mean() > 0.97: warn_img = 'pozadina slike se ne razlikuje od motiva: natpis je ceo pravougaonik'

def polys(mask, min_area):
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    cs, h = cv2.findContours(mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE); res = []
    for i, c in enumerate(cs):
        if h[0][i][3] != -1 or cv2.contourArea(c) < min_area: continue
        holes = [cs[j][:, 0, :] for j in range(len(cs)) if h[0][j][3] == i and cv2.contourArea(cs[j]) > 30]
        p = Polygon(c[:, 0, :], holes).simplify(0.6).buffer(0)
        res.append(p)
    return res


_mx, _mn = rgb.max(-1).astype(int), rgb.min(-1).astype(int)
_whiteish = (_mx > 150) & (_mx - _mn < 60)                                     # belo/svetlo sivo = telo
_dark = (solid & (_mx <= 85)).astype(np.uint8)
_nl, _lab = cv2.connectedComponents(_dark, connectivity=8)
_near_bg = cv2.dilate((~solid).astype(np.uint8), np.ones((7, 7), np.uint8)) > 0
_edge = np.unique(_lab[_near_bg & (_lab > 0)])
_iso_dark = (_dark > 0) & ~np.isin(_lab, _edge)                                # tamni delovi koji ne dodiruju ivicu (oči, usta); tamna kontura ostaje telo
_modes = {'bright': _mx > 85, 'color': (_mx - _mn > 60) & (_mx > 85), 'dark': _mx <= 85,
          'features': _iso_dark | ((_mx - _mn > 60) & (_mx > 85))}
_nparts = len(polys(solid.astype(np.uint8) * 255, 300))
BACKER = a.backer if a.backer != 'auto' else ('contour' if _nparts > 1 else 'none')
BM = a.backer_margin if BACKER != 'none' else 0.0
MODE = a.lit_mode
if MODE == 'auto' and BACKER != 'none':                                        # na podlozi svetli sam motiv (belo i obojeno), tamni detalji ostaju crni
    MODE = 'bright'; print('auto: podloga, svetli motiv')
if MODE == 'auto':                                                              # dosta belog: belo = crno telo, svetle obojeni i izolovani tamni detalji
    MODE = 'features' if (solid & _whiteish).sum() > 0.4 * max(solid.sum(), 1) else 'bright'
    if MODE == 'features': print('auto: belo se tretira kao telo (crno), svetle ostali detalji')
if a.lit_mask:                                                                # korisnik je ručno označio šta svetli
    _m = cv2.imread(a.lit_mask, cv2.IMREAD_GRAYSCALE)
    if _m is not None:
        if _m.shape != solid.shape: _m = cv2.resize(_m, (solid.shape[1], solid.shape[0]), interpolation=cv2.INTER_NEAREST)
        lit_m = (solid & (_m > 128)).astype(np.uint8) * 255; MODE = 'maska'
if MODE != 'maska': lit_m = (solid & _modes[MODE]).astype(np.uint8) * 255
if BACKER != 'none' and a.lit_mode == 'auto' and MODE != 'maska' and (lit_m > 0).sum() < 0.2 * max(solid.sum(), 1):
    lit_m = solid.astype(np.uint8) * 255                                       # tamni motiv na podlozi: svetli ceo motiv
sil_m = solid.astype(np.uint8) * 255
if solid.sum() < 50: sys.exit('na slici nema prepoznatljivog motiva (cela slika je jedne boje)')
ys, xs = np.where(solid); x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
mm = (a.max - 2 * BM) / max(x1 - x0, y1 - y0)                 # sa podlogom: ukupna dužina (motiv + rub) = zadata


def tomm(p):
    p = affinity.scale(p, mm, -mm, origin=(0, 0)); return affinity.translate(p, -x0 * mm + BM, y1 * mm + BM)


sil = unary_union([tomm(p) for p in polys(sil_m, 300)]).buffer(0.5).buffer(-0.5)
if warn_img: warn.append(warn_img)
if BACKER != 'none':                                    # puna podloga iza motiva: popunjava praznine između slova/delova
    _pp = list(sil.geoms) if sil.geom_type != 'Polygon' else [sil]
    if BACKER == 'rect':
        _bx = sil.bounds; _r = min(BM, 10.0)
        sil = box(_bx[0] - BM, _bx[1] - BM, _bx[2] + BM, _bx[3] + BM).buffer(-_r, join_style=2).buffer(_r)
    else:
        _S = 3.0                                         # blago zaglađivanje: rub prati motiv
        _g = unary_union([Polygon(q.exterior) for q in _pp]).buffer(BM + _S).buffer(-_S)
        _g = unary_union([Polygon(q.exterior) for q in (_g.geoms if _g.geom_type != 'Polygon' else [_g])])
        if _g.geom_type != 'Polygon': _g = unary_union(_pp).convex_hull.buffer(BM)
        sil = _g
    print('podloga:', BACKER, 'rub', BM)
if sil.geom_type != 'Polygon':                          # odvojeni delovi: spoji ih mostovima (najkraće stablo)
    comps = list(sil.geoms); joined, rest, bridges = [comps[0]], comps[1:], []
    while rest:
        U = unary_union(joined); r = min(rest, key=lambda g: U.distance(g)); p1, p2 = nearest_points(U, r)
        bridges.append(LineString([p1, p2]).buffer(6.0)); joined.append(r); rest.remove(r)
    sil = unary_union(comps + bridges).buffer(0.5).buffer(-0.5)
    if sil.geom_type != 'Polygon': sil = max(sil.geoms, key=lambda g: g.area)
    warn.append('natpis ima %d odvojenih delova: spojeni su mostovima od 12 mm da bi ploča bila jedan komad' % len(comps))
SIL = sil
W_MM, H_MM = SIL.bounds[2] - SIL.bounds[0], SIL.bounds[3] - SIL.bounds[1]
if max(W_MM, H_MM) > 250: warn.append('natpis je veći od 250 mm: ne staje na sto štampača A1 u jednom komadu (deljenje na delove još nije dodato)')


def fix(p):
    w = 2 * p.area / max(p.length, 1e-6)
    return p.buffer((MIN_LIT - w) / 2) if w < MIN_LIT else p


_hsv = cv2.cvtColor(rgb, cv2.COLOR_BGR2HSV)
_cls = np.where(_mx - _mn < 60, 0, 1 + ((_hsv[..., 0].astype(int) + 15) // 30) % 6)   # 0 = belo/sivo, 1..6 = boje po 60°
_src = []
for _k in np.unique(_cls[lit_m > 0]):                  # svaka boja svoj difuzor (žuta munja na belom utikaču = dva dela)
    _src += polys(((lit_m > 0) & (_cls == _k)).astype(np.uint8) * 255, 120)
_raw = [tomm(_p) for _p in _src]
lits, COLORS = [], []
for _i, _p in enumerate(_src):
    _near = any(j != _i and _raw[j].distance(_raw[_i]) < 3.0 and _raw[j].area > _raw[_i].area for j in range(len(_raw)))
    _g = (_raw[_i] if _near else fix(_raw[_i])).intersection(SIL.buffer(-WALL - LEDGE))   # deo uz veći svetli deo dobija svetlo od njega: ne širi se
    if _g.is_empty or _g.area <= 4: continue
    _c = _p.representative_point(); _b, _gg, _r = [int(q) for q in rgb[min(int(_c.y), rgb.shape[0] - 1), min(int(_c.x), rgb.shape[1] - 1)]]
    if max(_r, _gg, _b) < 90: _r, _gg, _b = 255, 244, 200      # tamni detalji svetle toplo belom
    lits.append(_g); COLORS.append('#%02x%02x%02x' % (_r, _gg, _b))
lits = [max(g.geoms, key=lambda q: q.area) if g.geom_type != 'Polygon' else g for g in lits]
if not lits:                                           # ništa nije prepoznato kao svetlo: ceo natpis svetli
    _g = SIL.buffer(-WALL - LEDGE)
    if _g.geom_type != 'Polygon': _g = max(_g.geoms, key=lambda q: q.area)
    lits, COLORS = [_g], ['#fff4c8']
    warn.append('na slici nije nađen svetao detalj: ceo natpis svetli (probaj drugi režim „Šta svetli“)')
if sum(p.area for p in lits) > 0.7 * SIL.area: warn.append('svetli delovi pokrivaju skoro ceo natpis; probaj režim "Samo obojeni" ili "Tamni delovi"')
_D = 2 * (LEDGE - TOL) + 0.25                           # najmanji razmak između svetlih delova: difuzori (ispod prednje ploče) se ne smeju dodirivati
_order = sorted(range(len(lits)), key=lambda i: lits[i].area); _done, _nl, _nc, _cut = [], [], [], 0   # manji deo ostaje ceo, veći se odmiče (detalji se ne gube)
for i in _order:
    g = lits[i].difference(unary_union(_done).buffer(_D)) if _done else lits[i]
    if g.area < lits[i].area - 0.5: _cut += 1
    for q in (list(g.geoms) if g.geom_type != 'Polygon' else [g]):
        if q.geom_type == 'Polygon' and q.area > 4: _nl.append(q); _nc.append(COLORS[i]); _done.append(q)
if _cut: warn.append('%d svetlih delova je blizu susednog; razmak je povećan na %.1f mm (da se difuzori ne preklapaju)' % (_cut, _D))
lits, COLORS = _nl, _nc
sil_in = SIL.buffer(-0.2)
openings = unary_union(lits)
print('natpis %.1f x %.1f mm, svetlih delova: %d' % (W_MM, H_MM, len(lits)))


# ---------- pomoćne ----------
def ext(poly, z0, z1):
    parts = [poly] if poly.geom_type == 'Polygon' else [g for g in getattr(poly, 'geoms', []) if g.geom_type == 'Polygon']
    ms = []
    for g in parts:
        if g.is_empty or g.area < 0.3: continue
        m = None
        for fix in (lambda q: shapely.set_precision(q.buffer(0), 0.01),            # koordinate na 0.01 mm: nema degenerisanih trouglova ni posle STL zaokruživanja
                    lambda q: shapely.set_precision(q.simplify(0.03).buffer(0), 0.01),
                    lambda q: shapely.set_precision(q.buffer(0.05, join_style=2).buffer(-0.05, join_style=2).simplify(0.05), 0.02)):
            try:
                q = fix(g)
                if q.geom_type != 'Polygon': q = max(getattr(q, 'geoms', []), key=lambda r: r.area, default=None)
                if q is None or q.is_empty: continue
                t = trimesh.creation.extrude_polygon(q, z1 - z0)
                if t.is_volume and t.volume > 1e-3: m = t; break
            except Exception: continue
        if m is None: continue
        m.apply_translation([0, 0, z0]); ms.append(m)
    return trimesh.util.concatenate(ms) if ms else None


def union(*ms):
    ms = [m for m in ms if m is not None]
    if not ms: sys.exit('nema geometrije za ovaj deo; probaj drugu sliku ili drugi režim "Šta svetli"')
    r = ms[0]
    for m in ms[1:]: r = r.union(m, engine='manifold')
    return r


def sub(m, c): return m.difference(c, engine='manifold')


def cyl(x, y, z0, z1, r, ax='z', sec=32):
    c = trimesh.creation.cylinder(radius=r, height=z1 - z0, sections=sec); c.apply_translation([0, 0, (z0 + z1) / 2])
    c.apply_translation([x, y, 0]); return c


# ---------- plastični šraf (navoj) ----------
S_MAJ, S_MIN, S_PITCH, S_CL, S_LEN = 2.2, 1.7, 1.6, 0.4, 10.0       # veliki/mali poluprečnik, korak, zazor navoja u cevi, dužina navoja


def thread_mesh(rmaj, rmin, pitch, z0, z1, taper=0.0, nth=40, dz=0.25, zref=None):
    zs = np.arange(z0, z1, dz); zs = np.append(zs, z1)
    th = np.linspace(0, 2 * np.pi, nth, endpoint=False); TH, Z = np.meshgrid(th, zs)
    phi = (TH / (2 * np.pi) - (Z - (z0 if zref is None else zref)) / pitch) % 1.0; d = np.minimum(phi, 1 - phi)
    R = rmin + (rmaj - rmin) * np.clip((0.30 - d) / 0.12, 0, 1)
    if taper: R = R * np.minimum(1.0, 0.55 + 0.45 * (z1 - Z) / taper)
    V = np.column_stack([(R * np.cos(TH)).ravel(), (R * np.sin(TH)).ravel(), Z.ravel(), ]); nz = len(zs)
    V = np.vstack([V, [0, 0, z0], [0, 0, z1]]); c0, c1 = nz * nth, nz * nth + 1
    j, i = np.meshgrid(np.arange(nz - 1), np.arange(nth), indexing='ij'); j, i = j.ravel(), i.ravel()
    a, b, c, e = j * nth + i, j * nth + (i + 1) % nth, (j + 1) * nth + i, (j + 1) * nth + (i + 1) % nth
    F = np.vstack([np.column_stack([a, b, e]), np.column_stack([a, e, c]),
                   np.column_stack([np.full(nth, c0), (np.arange(nth) + 1) % nth, np.arange(nth)]),
                   np.column_stack([np.full(nth, c1), (nz - 1) * nth + np.arange(nth), (nz - 1) * nth + (np.arange(nth) + 1) % nth])])
    m = trimesh.Trimesh(V, F, process=True); trimesh.repair.fix_normals(m)
    return m


# ---------- USB-C zona (uzdignuta) ----------
minx, miny, maxx, maxy = SIL.bounds


def make_zone(pos, side):
    if side == 'bottom':
        ex = minx + pos * (maxx - minx); n = np.array([0.0, -1.0])
        seg = SIL.intersection(LineString([(ex, miny - 5), (ex, maxy + 5)]))
        if seg.is_empty: return None
        P0 = np.array([ex, seg.bounds[1]])
    else:
        ey = miny + pos * (maxy - miny)
        seg = SIL.intersection(LineString([(minx - 5, ey), (maxx + 5, ey)]))
        if seg.is_empty: return None
        if side == 'left': P0 = np.array([seg.bounds[0], ey]); n = np.array([-1.0, 0.0])
        else: P0 = np.array([seg.bounds[2], ey]); n = np.array([1.0, 0.0])
    v = np.array([-n[1], n[0]])
    rect = Polygon([tuple(P0 + t * v - s_ * n) for t, s_ in [(-a.pocket_width / 2, -1.5), (a.pocket_width / 2, -1.5), (a.pocket_width / 2, a.pocket_depth), (-a.pocket_width / 2, a.pocket_depth)]])
    po = rect.intersection(sil_in).buffer(-2).buffer(2)
    if po.is_empty: return None
    if po.geom_type != 'Polygon': po = max(po.geoms, key=lambda q: q.area)
    fit = po.area / rect.area; clash = po.intersects(openings.buffer(LEDGE + WALL + 1))
    return dict(P0=P0, n=n, v=v, rect=rect, po=po, fit=fit, clash=clash)


# traži ulaz najbliži traženom položaju gde kutija staje cela i ne dodiruje svetao deo
_cands = sorted([round(0.05 + 0.025 * k, 3) for k in range(0, 37)], key=lambda q: abs(q - a.entry_pos))
def pick_zone():
    zs = []
    for _side in ('left', 'right', 'bottom'):            # sve strane: prednost ima mesto gde kutija staje i ne seče svetli deo
        for _q in _cands:
            z = make_zone(_q, _side)
            if z:
                z['side'], z['q'] = _side, _q
                z['eat'] = z['po'].intersection(openings.buffer(LEDGE + 0.6)).area if z['clash'] else 0.0
                zs.append(z)
    if not zs: sys.exit('nigde na natpisu nema mesta za USB-C ulaz')
    return min(zs, key=lambda z: (z['fit'] < 0.88, round(z['eat'] / 20), z['side'] != a.entry_side, abs(z['q'] - a.entry_pos)))


Z0 = pick_zone()
if BACKER != 'none' and Z0['clash']:                    # podloga se lokalno proširi da kutija za USB-C ne seče motiv
    zr = make_zone(a.entry_pos, a.entry_side) or Z0
    _keep = openings.buffer(LEDGE + WALL + 1.5)
    for _d in np.arange(1.0, 40.0, 1.0):
        _r2 = affinity.translate(zr['rect'], *(zr['n'] * _d))
        if not _r2.intersects(_keep): break
    SIL = sil = unary_union([SIL, unary_union([zr['rect'], _r2]).convex_hull.buffer(WALL + 2.0)]).buffer(6.0).buffer(-6.0)
    if SIL.geom_type != 'Polygon': SIL = sil = max(SIL.geoms, key=lambda q: q.area)
    sil_in = SIL.buffer(-0.2); minx, miny, maxx, maxy = SIL.bounds; W_MM, H_MM = maxx - minx, maxy - miny
    Z0 = pick_zone()
    warn.append('podloga je proširena kod USB-C ulaza da kutija ne bi sekla motiv')
_q = Z0['q']
if Z0['side'] != a.entry_side: warn.append('USB-C ulaz je na strani „%s“: na izabranoj strani kutija bi sekla svetli deo' % {'left': 'levo', 'right': 'desno', 'bottom': 'dole'}[Z0['side']])
if abs(_q - a.entry_pos) > 0.01: warn.append('USB-C ulaz pomeren na %d%% duž strane da bi kutija stala' % round(100 * _q))
P0, n, v, rect, pocket_out = Z0['P0'], Z0['n'], Z0['v'], Z0['rect'], Z0['po']
if Z0['fit'] < 0.8: warn.append('zona za USB-C ne staje cela u natpis (%.0f%%), pomeri ulaz' % (100 * Z0['fit']))
pocket_in = pocket_out.buffer(-PW)
pocket_wall = pocket_out.difference(pocket_in)
pocket_c = pocket_in.centroid
if Z0['clash']: warn.append('zona za USB-C dodiruje svetli deo, pomeri ulaz')
_pz = pocket_out.buffer(LEDGE + 0.6)                     # svetli deo ne sme preko kutije za USB-C: taj komad ostaje crn, ostatak dobija svoj difuzor
if any(p.intersects(_pz) for p in lits):
    _nl, _nc = [], []
    for p, c in zip(lits, COLORS):
        g = p.difference(_pz) if p.intersects(_pz) else p
        for q in (list(g.geoms) if g.geom_type != 'Polygon' else [g]):
            if q.geom_type == 'Polygon' and q.area > 4: _nl.append(q); _nc.append(c)
    lits, COLORS = _nl, _nc; openings = unary_union(lits)

# ---------- žice: najkraće stablo od USB zone do svih svetlih delova ----------
nodes = [pocket_c] + [p.centroid for p in lits]
intree, edges = {0}, []
while len(intree) < len(nodes):
    best = min(((i, j) for i in intree for j in range(len(nodes)) if j not in intree), key=lambda e: nodes[e[0]].distance(nodes[e[1]]))
    edges.append(best); intree.add(best[1])
wire_lines = [LineString([nodes[i], nodes[j]]) for i, j in edges]
wire_zone = unary_union([w.buffer(6.5) for w in wire_lines])

# ---------- ostrva: crni delovi potpuno okruženi svetlim (unutrašnjost slova o, oči, usta, prsten oko munje) ----------
# Ne mogu da vise na prednjoj ploči, pa postaju stubići zadnje ploče (kao kod pravih kanalnih slova).
_face0 = SIL.difference(openings)
_ext_band = SIL.intersection(LineString(SIL.exterior.coords).buffer(WALL + 0.5))
ISL = []
for q in (list(_face0.geoms) if _face0.geom_type != 'Polygon' else [_face0]):
    if q.geom_type != 'Polygon' or q.area < 0.3 or q.intersects(_ext_band): continue
    if 2 * q.area / max(q.length, 1e-6) < 0.9:              # pretanko za štampu: postaje deo svetlog
        for i, p in enumerate(lits):
            if Polygon(p.exterior).contains(q.representative_point()): lits[i] = p.union(q.buffer(0.05)).buffer(0); break
        continue
    ISL.append(q)
openings = unary_union(lits)
isl_all = unary_union(ISL) if ISL else Point(0, 0).buffer(0)
if ISL: print('ostrva (stubići na zadnjoj ploči):', len(ISL))

# ---------- ključaonice (zadnja ploča) i odstojnici (cevi sa navojem) ----------
KH_HEAD, KH_SLOT, KH_LEN = 4.5, 2.3, 8.0                     # rupa 9 mm za glavu šrafa iz zida, prorez 4.6 mm
TUBE_R = 4.5
_EMPTY = Point(0, 0).buffer(0)


def keyhole(c): return unary_union([c.buffer(KH_HEAD), LineString([(c.x, c.y), (c.x, c.y + KH_LEN)]).buffer(KH_SLOT, cap_style=1)])


def kh_centers(K):                                          # sva središta za koja cela ključaonica staje u oblast K
    r = K.buffer(-KH_HEAD)
    for t in (0, 2, 4, 6, KH_LEN): r = r.intersection(affinity.translate(K.buffer(-KH_SLOT), 0, -t))
    return r


def manual(s):                                              # ručni raspored sa plana (None = automatski)
    if s is None: return None
    try: return [Point(float(x), float(y)) for x, y in json.loads(s)][:40]
    except Exception: warn.append('ručni raspored nije pročitan, koristim automatski'); return None


def place(pts, ok, name, mind):                             # ostaje ako je na dozvoljenom mestu, inače se pomera najviše 8 mm, inače se izbacuje
    out, moved, dropped = [], 0, 0
    inner = ok.buffer(-0.05)
    for p in pts:
        if not ok.contains(p):
            if inner.is_empty or inner.distance(p) > 8.0: dropped += 1; continue
            p = nearest_points(inner, p)[0]; moved += 1
        if any(p.distance(q) < mind for q in out): dropped += 1; continue
        out.append(p)
    if moved: warn.append('%s: %d pomereno na najbliže dozvoljeno mesto' % (name, moved))
    if dropped: warn.append('%s: %d izbačeno (nema mesta ili je preblizu drugom)' % (name, dropped))
    return out


def spread(region, n, mind, step=1.5, seed=(), pref=None):  # do n tačaka u oblasti, što dalje jedna od druge (bar mind); pref = poželjna oblast
    out = list(seed)
    if region.is_empty or len(out) >= n: return out
    fp = prep(region); bx = region.bounds
    C = np.array([(x, y) for x in np.arange(bx[0], bx[2] + step, step) for y in np.arange(bx[1], bx[3] + step, step) if fp.contains(Point(x, y))])
    if not len(C): return out
    W = np.ones(len(C))
    if pref is not None and not pref.is_empty:
        pp = prep(pref); W = np.array([1.0 if pp.contains(Point(*c)) else 0.7 for c in C])   # van poželjne oblasti: kao da je 30% bliže drugima
    if out: d = np.array([min(np.hypot(c[0] - p.x, c[1] - p.y) for p in out) for c in C])
    else:
        j = int(np.argmin(np.hypot(C[:, 0] - SIL.centroid.x, C[:, 1] - SIL.centroid.y)))   # prva tačka: najbliža sredini
        out.append(Point(*C[j])); d = np.hypot(C[:, 0] - C[j, 0], C[:, 1] - C[j, 1])
    while len(out) < n:
        j = int((d * W).argmax())
        if d[j] < mind: break
        out.append(Point(*C[j])); d = np.minimum(d, np.hypot(C[:, 0] - C[j, 0], C[:, 1] - C[j, 1]))
    return out


_lit_all = unary_union(lits)
_ringfoot = unary_union([p.buffer(LEDGE + RW + 1.0) for p in lits]).difference(_lit_all)   # podnožje pregrada (+1 mm): glava šrafa iz zida ne sme da udari u njih
K_all = sil.buffer(-(WALL + 1.5)).difference(unary_union([_ringfoot, pocket_out.buffer(2.0), isl_all.buffer(1.0)]))
key_ok = kh_centers(K_all)                                                   # dozvoljeno svuda (i ispod svetlih delova)
key_dark = kh_centers(K_all.difference(_lit_all.buffer(LEDGE + 0.5)))       # samo ispod crnog dela

KEYS = []
_man_k = manual(a.keys)
if _man_k is not None: KEYS = place(_man_k, key_ok, 'ključaonice', 2 * KH_HEAD + 6)
else:
    for region in (key_dark.difference(wire_zone), key_dark, key_ok):
        if region.is_empty: continue
        ok_area = prep(region); cand = []
        for x in np.arange(minx + 8, maxx - 8, 3.0):
            for y in np.arange(miny + 0.45 * H_MM, maxy - 8, 3.0):
                if ok_area.contains(Point(x, y)): cand.append((x, y))
        if not cand: continue
        lv = {}
        for x, y in cand: lv.setdefault(round(y, 1), []).append(x)
        bestk, bs = None, 1e9
        for y, xl in lv.items():
            if len(xl) < 2: continue
            xa = min(xl, key=lambda q: abs(q - (minx + 0.22 * W_MM))); xb = min(xl, key=lambda q: abs(q - (minx + 0.78 * W_MM)))
            if xb - xa < 0.3 * W_MM: continue
            sc = abs(xa - (minx + 0.22 * W_MM)) + abs(xb - (minx + 0.78 * W_MM)) + 0.5 * (maxy - y)
            if sc < bs: bs, bestk = sc, [Point(xa, y), Point(xb, y)]
        if bestk is None:
            top = max(cand, key=lambda q: (q[1], -abs(q[0] - sil.centroid.x))); bestk = [Point(*top)]
            warn.append('našao samo jednu ključaonicu')
        KEYS = bestk; break
    if not KEYS: warn.append('nije nađeno mesto za ključaonice: postavi ih ručno na Planu ploče')
if any(keyhole(k).intersects(_lit_all.buffer(LEDGE + 0.5)) for k in KEYS): warn.append('ključaonica je ispod svetlog dela: LED traku zalepi pored nje')
key_zone = unary_union([keyhole(k).buffer(TUBE_R + 2.5) for k in KEYS]) if KEYS else _EMPTY

# odstojnik sme da se spoji sa spoljnim zidom i pregradama; ne sme u svetli deo (difuzor) ni u kutiju za USB-C; upuštena rupa (r 4.3) mora da stane u ploču
tube_ok = SIL.buffer(-4.8).difference(unary_union([p.buffer(LEDGE + 1.5) for p in lits] + [pocket_out.buffer(TUBE_R + 1.0), isl_all.buffer(TUBE_R + 1.0)]))
tube_dark = tube_ok.difference(unary_union([p.buffer(LEDGE + TUBE_R + 0.3) for p in lits]))   # ceo odstojnik u crnom delu (bolje); ostalo zadire ispod difuzora
tube_free = tube_ok.difference(key_zone)
N = int(min(12, max(4, math.ceil(SIL.area / 4000), math.ceil(max(W_MM, H_MM) / 60))))
_man_t = manual(a.tubes)
if _man_t is not None: TUBES = place(_man_t, tube_free, 'odstojnici', 2 * TUBE_R + 3)
else:
    _wire = unary_union([w.buffer(TUBE_R + 2.0) for w in wire_lines])
    TUBES = spread(tube_free, N, 2 * TUBE_R + 3, pref=tube_dark.difference(_wire))   # raspoređeni po celom natpisu, po mogućstvu ceo u crnom delu
    if not TUBES: warn.append('nema mesta za odstojnike: šrafovi nemaju gde da uđu (vidi Plan ploče)')
if 0 < len(TUBES) < 4 and SIL.area > 6000: warn.append('samo %d odstojnika: za ovoliki natpis treba bar 4' % len(TUBES))
print('odstojnika:', len(TUBES), '| ključaonica:', len(KEYS))

# ---------- prednja ploča ----------
face = SIL.difference(openings).difference(isl_all.buffer(0.05))
rings = unary_union([p.buffer(LEDGE + RW).difference(p.buffer(LEDGE)) for p in lits]).intersection(SIL)
outline = SIL.difference(SIL.buffer(-WALL))
walls = outline.difference(openings).difference(pocket_out.buffer(0.3)).difference(isl_all.buffer(0.2))
_dz = unary_union([p.buffer(LEDGE) for p in lits])      # zona difuzora: pregrade ne smeju da uđu u nju
ring_walls = rings.difference(openings).difference(pocket_out.buffer(0.3)).difference(_dz).buffer(0.02).difference(_dz).difference(isl_all.buffer(0.3))
tubes_poly = unary_union([t.buffer(TUBE_R) for t in TUBES]) if TUBES else None
walls = walls.buffer(0.02)
def _cl(g, d):                                              # zatvara tačkaste/linijske dodire poligona (daju neispravan STL) u pravi spoj
    return g.buffer(d, join_style=2).buffer(-d, join_style=2)


def make_shell(d):
    low = _cl(unary_union([g for g in (walls, tubes_poly) if g is not None]), d)
    mid = _cl(unary_union([low, ring_walls]), d)
    if tubes_poly is None or not lits:
        return finish(union(ext(_cl(face, d), Zf, DEPTH), ext(mid, BACK + RGAP, Zf), ext(low, BACK, BACK + RGAP)))
    ZC = Zf - DIFF - 0.3                                     # odstojnik uz svetli deo: gore (gde je difuzor) se odseca, stepenasto pod 45°
    _lz = unary_union(lits)
    hi = _cl(unary_union([walls, ring_walls, tubes_poly.difference(_lz.buffer(LEDGE + 0.2))]), d)
    st = _cl(unary_union([walls, ring_walls, tubes_poly.difference(_lz.buffer(max(LEDGE - 0.8, 0.01)))]), d)
    return finish(union(ext(_cl(face, d), Zf, DEPTH), ext(hi, ZC, Zf), ext(st, ZC - 1.0, ZC), ext(mid, BACK + RGAP, ZC - 1.0), ext(low, BACK, BACK + RGAP)))


def finish(m):
    if TUBES:
        _nut = thread_mesh(S_MAJ + S_CL, S_MIN + S_CL, S_PITCH, BACK - 0.01, BACK + S_LEN + 0.6, zref=BACK)
        for t in TUBES:
            _n = _nut.copy(); _n.apply_translation([t.x, t.y, 0]); m = sub(m, _n)
    return m


def stl_ok(m):                                              # isto što vidi slajser: učitaj nazad iz STL-a (zaokruživanje na float32)
    try: return trimesh.load(io.BytesIO(m.export(file_type='stl')), file_type='stl').is_volume
    except Exception: return False


for _d in (0.03, 0.08, 0.15, 0.3):
    shell = make_shell(_d)
    if stl_ok(shell): break
else: warn.append('PRIKAZ: prednja školjka nije ispravan volumen u STL-u')

# ---------- zadnja ploča ----------
holes = [t.buffer(2.5) for t in TUBES]
plate_poly = sil_in.difference(unary_union(holes + [keyhole(k) for k in KEYS]) if (holes or KEYS) else Point(0, 0).buffer(0))
WIN_W, WIN_H = 7.0, 6.0                                      # prozori u zidu kutije za žice: širina i visina od ploče
_win_polys = [LineString([nodes[i], nodes[j]]).buffer(WIN_W / 2, cap_style=2).intersection(pocket_wall) for i, j in edges if i == 0]
_win_polys = [g for g in _win_polys if not g.is_empty and g.area > 1.0]
if not _win_polys: warn.append('nema prozora za žice u kutiji za USB-C')
pocket_wall_cut = pocket_wall
back = union(ext(plate_poly, 0, BACK), ext(pocket_wall, BACK, Zf - 0.1))
for g in _win_polys:
    _w = ext(g.buffer(0.2), BACK - 0.01, BACK + WIN_H)
    if _w is not None: back = sub(back, _w)
_mark = ring_walls.buffer(0.2).intersection(plate_poly) if ring_walls is not None and not ring_walls.is_empty else None   # utisnuta oznaka gde staju unutrašnji zidovi
if _mark is not None and not _mark.is_empty:
    _g = ext(_mark, BACK - 0.4, BACK + 0.01)
    if _g is not None: back = sub(back, _g)
zc = (BACK + Zf) / 2
hole = trimesh.creation.cylinder(radius=a.hole / 2, height=PW + 6, sections=64)
hole.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [0, 1, 0]))
ang = math.atan2(n[1], n[0]); hole.apply_transform(trimesh.transformations.rotation_matrix(ang, [0, 0, 1]))
hole.apply_translation([P0[0] - n[0] * (PW / 2 - 1.5), P0[1] - n[1] * (PW / 2 - 1.5), zc])
back = sub(back, hole)
for t in TUBES:                                               # upuštene rupe za šrafove
    cone = trimesh.creation.revolve(np.array([[0, -0.01], [4.31, -0.01], [2.49, BACK + 0.01], [0, BACK + 0.01]]), sections=48); cone.apply_translation([t.x, t.y, 0]); back = sub(back, cone)

def _dpoly(p):
    g = p.buffer(LEDGE - TOL).difference(pocket_out.buffer(0.25)).difference(isl_all.buffer(TOL))   # rupa za stubić ostrva
    return max(g.geoms, key=lambda q: q.area) if g.geom_type != 'Polygon' and not g.is_empty else g
diffs = [ext(_dpoly(p), Zf - DIFF, Zf) for p in lits]
_cols = []
for q in ISL:                                               # stubić od ploče do lica natpisa
    c = ext(q, BACK - 0.01, DEPTH)
    if c is None: continue
    for ring in q.interiors:                                # prsten oko ugnježdenog svetlog dela: prozori pri dnu da svetlo uđe
        L = LineString(ring.coords); nw = max(2, int(L.length // 12))
        for k in range(nw):
            w = ext(L.interpolate(k / nw, normalized=True).buffer(2.5).intersection(q.buffer(0.3)), BACK, BACK + RGAP)
            if w is not None: c = sub(c, w)
    _cols.append(c)
if _cols: back = union(back, *_cols)
head = trimesh.creation.revolve(np.array([[0, 0], [4.0, 0], [S_MAJ, BACK], [0, BACK]]), sections=48)
shaft = thread_mesh(S_MAJ, S_MIN, S_PITCH, BACK - 0.4, BACK + S_LEN, taper=1.2, zref=BACK)
screw = union(head, shaft); slot = trimesh.creation.box([8.0, 1.2, 1.4]); slot.apply_translation([0, 0, 0.6]); screw = sub(screw, slot)

# ---------- izlaz ----------
items = []


def save(name, m, kind, color, label):
    m.export(f'{a.out}/preview/{name}'); items.append(dict(file=name, kind=kind, color=color, label=label))


if TUBES: screw.export(f'{a.out}/preview/pregled_sraf.stl')
save('Crno_prednja_skoljka.stl', shell, 'black', '#1b1b1d', 'skoljka_1_')
save('Crno_zadnja_ploca.stl', back, 'black', '#2a2a2e', 'ploca_2_')
for i, p in enumerate(lits):
    save(f'{i+1:02d}_difuzor.stl', diffs[i], 'diffuser', COLORS[i], f'difuzor_{i+1}')
parts = [dict(file='Crno_prednja_skoljka_licem_dole.stl', kind='black', color='#1b1b1d', label='skoljka', flipz=DEPTH), dict(file='Crno_zadnja_ploca.stl', kind='black', color='#2a2a2e', label='ploca', flipz=0)] + [dict(file=f'Difuzor_{i+1}.stl', kind='diffuser', color=items[2 + i]['color'], label=f'difuzor_{i+1}', flipz=0) for i in range(len(lits))]
if TUBES: parts.append(dict(file='pregled_sraf.stl', kind='screw', color='#c9ced6', label='sraf', flipz=0, positions=[[round(t.x, 2), round(t.y, 2)] for t in TUBES]))
json.dump(parts, open(a.out + '/parts.json', 'w'))
json.dump(dict(items=items, size=[round(W_MM, 1), round(H_MM, 1), DEPTH]), open(f'{a.out}/preview/manifest.json', 'w'))

sh = shell.copy(); sh.apply_transform(trimesh.transformations.rotation_matrix(np.pi, [1, 0, 0], [0, 0, DEPTH / 2]))  # rotacija (ne ogledalo): tekst ostaje čitljiv
sh.export(a.out + '/STL/Crno_prednja_skoljka_licem_dole.stl'); back.export(a.out + '/STL/Crno_zadnja_ploca.stl')
for i, d in enumerate(diffs): d.export(f'{a.out}/STL/Difuzor_{i+1}.stl')
if TUBES:
    _row = []
    for k in range(len(TUBES)): _c = screw.copy(); _c.apply_translation([k * 11.0, 0, 0]); _row.append(_c)
    trimesh.util.concatenate(_row).export(f'{a.out}/STL/Plasticni_srafovi_{len(TUBES)}x.stl')
    screw.export(f'{a.out}/STL/pregled_sraf.stl')
# ---------- provera: nijedan deo se ne sme preklapati ni sa jednim drugim ----------
def overlaps():
    named = [('prednja školjka', shell), ('zadnja ploča', back)] + [('difuzor %d' % (i + 1), d) for i, d in enumerate(diffs)]
    for k, t in enumerate(TUBES[:1]): named.append(('šraf', (lambda m: (m.apply_translation([t.x, t.y, 0]), m)[1])(screw.copy())))
    out = []
    for (na, A), (nb, B) in itertools.combinations(named, 2):
        if not (np.all(A.bounds[0] < B.bounds[1] - 1e-6) and np.all(B.bounds[0] < A.bounds[1] - 1e-6)): continue
        try: I = A.intersection(B, engine='manifold', check_volume=False); v = float(abs(I.volume)) if len(I.faces) else 0.0
        except Exception: v = -1.0
        if v > 0.3 or v < 0: out.append((na, nb, round(v, 1)))
    return out


OVL = overlaps()
for na, nb, v in OVL: warn.append('PREKLAPANJE: %s i %s (%.1f mm³)' % (na, nb, v))
print('preklapanja:', OVL)
black = shell.volume + back.volume
strip_m = sum(p.area for p in lits) / (a.strip + 2) / 1000
ok = all(m.is_watertight for m in [shell, back, screw] + diffs) and not OVL
stats = dict(black_cm3=round(black / 1000, 1), black_g=round(black / 1000 * 1.24), strip_m=round(strip_m, 2), spacers=len(TUBES), screws=len(TUBES), keyholes=len(KEYS),
             files=[dict(name=nm, size=[round(float(q), 1) for q in m.extents[:2]], cm3=round(m.volume / 1000, 1)) for nm, m in [('Crno_prednja_skoljka', shell), ('Crno_zadnja_ploca', back)]])
print(stats, 'watertight:', ok, 'upozorenja:', warn)
json.dump(dict(ok=bool(ok), stats=stats, warnings=warn), open(a.out + '/result.json', 'w'), default=float)
with zipfile.ZipFile(a.out + '/Beboteka_STL.zip', 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    for f in os.listdir(a.out + '/STL'): z.write(f'{a.out}/STL/{f}', f)

# ---------- plan zadnje ploče (SVG) ----------
def svg_d(g):
    d = ''
    for q in ([g] if g.geom_type == 'Polygon' else getattr(g, 'geoms', [])):
        if q.geom_type != 'Polygon' or q.is_empty: continue
        for ring in [q.exterior] + list(q.interiors):
            d += 'M' + 'L'.join('%.1f %.1f' % (x, -y) for x, y in ring.coords) + 'Z'
    return d


def svg_path(g, fill, op=1.0, stroke=None):
    d = svg_d(g)
    return '<path d="%s" fill="%s" fill-opacity="%s" fill-rule="evenodd"%s/>' % (d, fill, op, (' stroke="%s" stroke-width="0.6"' % stroke) if stroke else '')


PAD = 40
vb = (minx - PAD, -(maxy + 12), (maxx - minx) + 2 * PAD, (maxy - miny) + 24)
el = [svg_path(sil_in, '#2a2a2e'), svg_path(pocket_out, '#4a4a52'), svg_path(pocket_in, '#2a2a2e')]
el += [svg_path(p, '#facc15', 0.45) for p in lits]
el += [svg_path(g, '#fb923c', 0.9) for g in _win_polys]
el += ['<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#fb923c" stroke-width="0.7" stroke-dasharray="3 2"/>' % (w.coords[0][0], -w.coords[0][1], w.coords[1][0], -w.coords[1][1]) for w in wire_lines]
el.append('<text x="%.1f" y="%.1f" font-size="7" fill="#facc15" font-family="sans-serif">USB-C Ø%.1f</text>' % (P0[0] + (-38 if n[0] < 0 else 6 if n[0] > 0 else -10), -P0[1] - (6 if n[1] == 0 else -12), a.hole))
base = list(el)
el += ['<circle cx="%.1f" cy="%.1f" r="%.1f" fill="#e5e7eb"/><circle cx="%.1f" cy="%.1f" r="%.1f" fill="none" stroke="#9ca3af" stroke-width="0.5"/>' % (t.x, -t.y, 1.7, t.x, -t.y, TUBE_R) for t in TUBES]
el += [svg_path(keyhole(k), '#0b0b0d', 1, '#facc15') for k in KEYS]
json.dump(dict(vb=[round(v, 1) for v in vb], base=''.join(base), tube_r=TUBE_R, kh=[KH_HEAD, KH_SLOT, KH_LEN],
               tube_ok=svg_d(tube_ok.simplify(0.15)), key_ok=svg_d(key_ok.simplify(0.15)),
               tubes=[[round(t.x, 2), round(-t.y, 2)] for t in TUBES], keys=[[round(k.x, 2), round(-k.y, 2)] for k in KEYS],
               manual=dict(tubes=_man_t is not None, keys=_man_k is not None)), open(a.out + '/edit.json', 'w'))
open(a.out + '/plan.svg', 'w').write('<svg xmlns="http://www.w3.org/2000/svg" viewBox="%.1f %.1f %.1f %.1f" style="background:#0b0b0d">%s</svg>' % (*vb, ''.join(el)))
