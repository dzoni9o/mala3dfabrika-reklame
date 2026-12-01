#!/usr/bin/env python3
"""
Generator 3D štampanih svetlećih slova (unutrašnja reklama, LED traka pozadinski).

Za svako slovo pravi 2 dela:
  <n>_<slovo>_telo.stl    zidovi kutije, otvorena pozadina (tu ide LED traka), ivica za prednju ploču
  <n>_<slovo>_lice.stl    prednja ploča (štampaj u beloj/prozirnoj ili u boji slova)

Primer:
  python3 sign_letters.py --text BEBOTEKA --height 120 --depth 30 --out izlaz
Kasnije se umesto fonta mogu koristiti konture iz SVG-a klijenta (vidi --svg).
"""
import argparse
import os
import re
import sys

import numpy as np
import trimesh
from matplotlib.font_manager import FontProperties
from matplotlib.textpath import TextPath
from shapely.geometry import Polygon, box
from shapely.ops import unary_union

RING = 0.8   # debljina gornjeg prstena ležišta; oslonac difuzora = wall - RING - tol
DEFAULT_FONT = "/usr/share/fonts/truetype/google-fonts/Poppins-Bold.ttf"


def glyph_polygon(char, font_path):
    """Kontura jednog slova kao shapely poligon (sa rupama), u jedinicama fonta."""
    fp = FontProperties(fname=font_path)
    tp = TextPath((0, 0), char, size=100, prop=fp)
    rings = [Polygon(p) for p in tp.to_polygons(closed_only=True) if len(p) >= 3]
    rings = [r.buffer(0) for r in rings if r.area > 1e-6]
    shape = Polygon()
    # XOR prstenova: spoljna kontura minus kontrapovršine (O, B, A...) minus ostrva u njima
    for r in sorted(rings, key=lambda g: -g.area):
        shape = shape.symmetric_difference(r)
    return shape


def cap_height(font_path):
    return glyph_polygon("H", font_path).bounds[3]


def smooth(poly, radius):
    """Zaobljava uglove (spoljašnje i unutrašnje)."""
    if radius <= 0:
        return poly
    p = poly.buffer(radius, join_style=1).buffer(-2 * radius, join_style=1).buffer(radius, join_style=1)
    return p


def to_poly_list(geom):
    if geom.is_empty:
        return []
    return list(geom.geoms) if geom.geom_type == "MultiPolygon" else [geom]


def extrude(geom, z0, height):
    import shapely
    geom = shapely.set_precision(geom, 0.001)      # mreža tačaka 1 µm: bez sitnih sliver trouglova u STL-u
    meshes = []
    for p in to_poly_list(geom):
        if p.area < 0.5:
            continue
        m = trimesh.creation.extrude_polygon(p, height)
        m.apply_translation([0, 0, z0])
        meshes.append(m)
    if not meshes:
        return None
    return meshes[0] if len(meshes) == 1 else trimesh.util.concatenate(meshes)


def union(a, b):
    if a is None:
        return b
    if b is None:
        return a
    return trimesh.boolean.union([a, b], engine="manifold")


def build_letter(outline, depth, wall, face_t, tol, slot_w, slot_h):
    """Vraća (telo, lice, upozorenja)."""
    warnings = []
    cavity = outline.buffer(-wall, join_style=1)
    if cavity.is_empty:
        warnings.append("zid je predebeo za ovo slovo, nema šupljine za LED")
    ledge = outline.buffer(-RING, join_style=1)

    low = outline.difference(cavity)                      # z: 0 .. depth-face_t
    high = outline.difference(ledge)                      # z: depth-face_t .. depth
    body = union(extrude(low, 0, depth - face_t), extrude(high, depth - face_t, face_t))

    # slot za kabl na zadnjoj ivici, na najnižoj tački slova
    minx, miny, maxx, maxy = outline.bounds
    low_pts = [c for p in to_poly_list(outline) for c in p.exterior.coords if c[1] < miny + 0.5]
    cx = float(np.mean([c[0] for c in low_pts])) if low_pts else (minx + maxx) / 2
    if slot_w > 0:
        cutter = trimesh.creation.box(extents=[slot_w, wall * 3, slot_h])
        cutter.apply_translation([round(cx, 3), round(miny + wall * 0.5, 3), slot_h / 2 - 0.01])
        body = trimesh.boolean.difference([body, cutter], engine="manifold")

    face_poly = outline.buffer(-RING - tol, join_style=1)
    face = extrude(face_poly, 0, face_t)

    thinnest = 2 * (cavity.area / max(cavity.length, 1e-6)) if not cavity.is_empty else 0
    if 0 < thinnest < 11:
        warnings.append(f"šupljina je uska (~{thinnest:.0f} mm), traka od 10 mm jedva staje, "
                        "razmisli o --wall 2.0 ili većoj visini slova")
    return body, face, warnings


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--text", default="BEBOTEKA")
    ap.add_argument("--font", default=DEFAULT_FONT)
    ap.add_argument("--height", type=float, default=120, help="visina velikih slova, mm")
    ap.add_argument("--depth", type=float, default=30, help="dubina kutije, mm")
    ap.add_argument("--wall", type=float, default=2.4, help="debljina zida, mm")
    ap.add_argument("--face", type=float, default=1.2, help="debljina prednje ploče, mm")
    ap.add_argument("--tol", type=float, default=0.25, help="zazor lica u ležištu, mm")
    ap.add_argument("--round", type=float, default=3.0, help="radijus zaobljenja uglova, mm")
    ap.add_argument("--slot-w", type=float, default=8.0, help="širina otvora za kabl, mm")
    ap.add_argument("--slot-h", type=float, default=5.0, help="visina otvora za kabl, mm")
    ap.add_argument("--out", default="izlaz")
    a = ap.parse_args()

    os.makedirs(a.out, exist_ok=True)
    scale = a.height / cap_height(a.font)
    from shapely import affinity

    report, previews = [], []
    n = 0
    for ch in a.text:
        if ch.isspace():
            continue
        n += 1
        g = glyph_polygon(ch, a.font)
        g = affinity.scale(g, scale, scale, origin=(0, 0))
        g = smooth(g, a.round)
        body, face, warns = build_letter(g, a.depth, a.wall, a.face, a.tol, a.slot_w, a.slot_h)
        safe = re.sub(r"[^A-Za-z0-9]", "_", ch)
        body.export(os.path.join(a.out, f"{n:02d}_{safe}_telo.stl"))
        face.export(os.path.join(a.out, f"{n:02d}_{safe}_lice.stl"))
        minx, miny, maxx, maxy = g.bounds
        report.append((n, ch, maxx - minx, maxy - miny, warns, body.is_watertight, face.is_watertight))
        previews.append((ch, g))

    # pregled rasporeda (slova jedno do drugog, razmak 8 mm)
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(12, 3.2))
    x = 0.0
    for ch, g in previews:
        minx, miny, maxx, maxy = g.bounds
        for p in to_poly_list(g):
            xs, ys = p.exterior.xy
            ax.fill(np.array(xs) - minx + x, ys, color="#EAFF00", ec="#0A0A0A")
            for h in p.interiors:
                hx, hy = h.xy
                ax.fill(np.array(hx) - minx + x, hy, color="white", ec="#0A0A0A")
        x += (maxx - minx) + 8
    ax.set_aspect("equal")
    ax.set_title(f"Raspored: ukupna širina ~{x - 8:.0f} mm, visina {a.height:.0f} mm")
    ax.axis("off")
    fig.savefig(os.path.join(a.out, "raspored.png"), dpi=130, bbox_inches="tight")

    total = x - 8
    print(f"Ukupna širina natpisa (razmak 8 mm): {total:.0f} mm")
    for n, ch, w, h, warns, wb, wf in report:
        flag = "" if (wb and wf) else "  !! mreža nije zatvorena"
        print(f"{n:02d} {ch}: {w:.0f} x {h:.0f} mm{flag}")
        for w_ in warns:
            print(f"    UPOZORENJE: {w_}")


if __name__ == "__main__":
    sys.exit(main())
