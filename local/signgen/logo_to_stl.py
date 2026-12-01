#!/usr/bin/env python3
"""Pretvara priloženi logo (PNG/JPG) u STL delove: po jedna svetleća kutija (telo + lice) za svaki obojeni deo."""
import argparse, os, re, sys
import numpy as np, cv2, trimesh
from shapely.geometry import Polygon
from shapely import affinity
import sign_letters as s

PALETTE = {  # ime: RGB
    "zuta": (251, 188, 71), "zelena": (85, 193, 172), "roze": (238, 127, 162),
    "ljubicasta": (151, 127, 183), "plava": (80, 185, 237), "narandzasta": (250, 165, 85),
}

def classify(img):
    lab = cv2.cvtColor(img, cv2.COLOR_RGB2LAB).astype(float)
    pal = np.array([PALETTE[k] for k in PALETTE], np.uint8)[None]
    plab = cv2.cvtColor(pal, cv2.COLOR_RGB2LAB).astype(float)[0]
    d = ((lab[:, :, None, :] - plab[None, None]) ** 2).sum(-1)
    idx = d.argmin(-1)
    dark = img.max(-1) < 85
    return idx, dark

def components(mask, min_area, hole_area):
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    cnts, hier = cv2.findContours(mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    out = []
    if hier is None: return out
    hier = hier[0]
    for i, c in enumerate(cnts):
        if hier[i][3] != -1: continue                      # samo spoljne
        if cv2.contourArea(c) < min_area: continue
        holes = []
        j = hier[i][2]
        while j != -1:
            if cv2.contourArea(cnts[j]) >= hole_area and len(cnts[j]) >= 4:
                holes.append(cnts[j][:, 0, :])
            j = hier[j][0]
        out.append(Polygon(c[:, 0, :], holes).buffer(0))
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image"); ap.add_argument("--width", type=float, default=800, help="ukupna širina natpisa, mm")
    ap.add_argument("--depth", type=float, default=30); ap.add_argument("--wall", type=float, default=2.4)
    ap.add_argument("--face", type=float, default=1.2); ap.add_argument("--tol", type=float, default=0.25)
    ap.add_argument("--round", type=float, default=2.0); ap.add_argument("--min-lit", type=float, default=13.0,
        help="najmanja širina dela (mm) da dobije LED kutiju, manji su ravne ploče")
    ap.add_argument("--flat", type=float, default=4.0, help="debljina ravnih ukrasa, mm")
    ap.add_argument("--gap", type=float, default=0.4, help="razmak između delova koji se preklapaju, mm"); ap.add_argument("--ornament-depth", type=float, default=14); ap.add_argument("--out", default="logo_izlaz")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    img = cv2.imread(a.image)[:, :, ::-1].copy()
    idx, dark = classify(img)
    colored = ~dark
    ys, xs = np.where(cv2.morphologyEx(colored.astype(np.uint8), cv2.MORPH_OPEN, np.ones((5, 5), np.uint8)) > 0)
    x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
    mm = a.width / (x1 - x0)
    print(f"Slika {img.shape[1]}x{img.shape[0]} px, natpis {a.width:.0f} x {(y1-y0)*mm:.0f} mm, {mm:.3f} mm/px")

    pieces = []
    for ci, name in enumerate(PALETTE):
        m = ((idx == ci) & colored).astype(np.uint8) * 255
        for poly in components(m, min_area=120, hole_area=250):
            pieces.append((name, poly))
    # spoji sitne fragmente (senke, odsjaji) u veći deo čiji okvir ih sadrži
    pieces.sort(key=lambda p: -p[1].area)
    kept = []
    for name, poly in pieces:
        bx0, by0, bx1, by1 = poly.bounds
        host = None
        if poly.area < 15000 and min(bx1 - bx0, by1 - by0) * mm < 60:
            best = 1e9
            for i, (n2, p2) in enumerate(kept):
                d = p2.distance(poly)
                if d < 12 and d < best and p2.area > poly.area * 3:
                    host, best = i, d
        if host is None: kept.append((name, poly))
        else: kept[host] = (kept[host][0], kept[host][1].union(poly).buffer(8).buffer(-8).buffer(-6).buffer(6))
    pieces = sorted(kept, key=lambda p: p[1].centroid.x)
    rows, manifest = [], []
    # 1) u milimetre + zaobljenje
    items = []
    for name, poly in pieces:
        g = affinity.scale(poly, mm, -mm, origin=(0, 0))           # y gore
        g = affinity.translate(g, -(x0 * mm), (y1 * mm))
        g = s.smooth(g, a.round)
        if not g.is_empty: items.append([name, g])
    # 2) preklapanja: veći deo ustupa mesto manjem (sijalica preko štita, štit preko prstena...)
    for i in range(len(items)):
        for j in range(len(items)):
            if i != j and items[i][1].area > items[j][1].area and items[i][1].intersection(items[j][1]).area > 1.0:
                items[i][1] = items[i][1].difference(items[j][1].buffer(a.gap))
                if items[i][1].geom_type == "MultiPolygon":
                    items[i][1] = max(items[i][1].geoms, key=lambda q: q.area)
    n = 0
    for name, g in items:
        if g.is_empty: continue
        cav = g.buffer(-a.wall - (2 if max(g.bounds[2]-g.bounds[0], g.bounds[3]-g.bounds[1]) < 60 else a.min_lit / 2), join_style=1)
        n += 1
        minx, miny, maxx, maxy = g.bounds
        tag = f"{n:02d}_{name}"
        if cav.is_empty:
            f = s.extrude(g, 0, a.flat); f.export(os.path.join(a.out, f"{tag}_ravno.stl"))
            kind = "ravna ploča"
        else:
            ukras = max(maxx - minx, maxy - miny) < 60       # zvezdice/srca: plića kutija, jedna LED
            depth = a.ornament_depth if ukras else a.depth
            body, face, w = s.build_letter(g, depth, a.wall, a.face, a.tol, 0, 5)
            body.export(os.path.join(a.out, f"{tag}_telo.stl")); face.export(os.path.join(a.out, f"{tag}_lice.stl"))
            kind = "ukras (1 LED, plića kutija)" if ukras else "LED kutija"
        manifest.append((tag, kind, maxx - minx, maxy - miny, g))
        print(f"{tag}: {kind}, {maxx-minx:.0f} x {maxy-miny:.0f} mm")

    # pregled
    import matplotlib; matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(14, 6))
    for tag, kind, w, h, g in manifest:
        col = np.array(PALETTE[tag.split("_", 1)[1]]) / 255
        for p in s.to_poly_list(g):
            ax.fill(*p.exterior.xy, color=col, ec="black", lw=1.6)
            for hh in p.interiors: ax.fill(*hh.xy, color="white", ec="black", lw=1.2)
        c = g.centroid; ax.text(c.x, c.y, tag.split("_")[0], fontsize=6, ha="center", va="center")
    ax.set_aspect("equal"); ax.axis("off")
    fig.savefig(os.path.join(a.out, "delovi.png"), dpi=130, bbox_inches="tight")
    import pickle; pickle.dump([(t, k, g.wkb_hex if hasattr(g,'wkb_hex') else g.wkt) for t,k,_,_,g in manifest], open(os.path.join(a.out, "manifest.pkl"), "wb"))

if __name__ == "__main__":
    sys.exit(main())
