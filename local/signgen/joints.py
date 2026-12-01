"""Lastin rep spojevi izmedju susednih postolja. joints(bases, fp, tags, fused) -> bases2, tabs"""
import numpy as np, shapely
from shapely.geometry import Polygon, LineString, Point, MultiLineString
from shapely.ops import unary_union
from shapely import affinity

import json as _j
TOL = _j.load(open('config.json'))['dovetail_tol']                      # zazor zlebu po strani
PRESETS = [(8, 12.5, 7), (7, 11, 6), (6, 9, 5), (5, 8, 4.5), (4, 6.5, 4), (3.2, 5, 3), (2.8, 4.4, 2.5)]   # vrat, glava, dubina
WALL_CLR = 1.2                  # min. razmak zleba od zida
EDGE_CLR = 1.2                  # min. rub baze oko zleba
SPACING = 18.0
GAP = 0.3
LEVELS = [(1.2, 1.2), (0.9, 1.0), (0.7, 0.8), (0.55, 0.7)]


def tab_poly(p, t, n, wn, wh, d):
    """p=tacka na rubu izvora, t=tangenta, n=normala ka prijemniku"""
    def P(u, v): return (p[0] + t[0] * u + n[0] * v, p[1] + t[1] * u + n[1] * v)
    return Polygon([P(-wn / 2, -1.0), P(wn / 2, -1.0), P(wn / 2, 0.0), P(wh / 2, d), P(-wh / 2, d), P(-wn / 2, 0.0)])


def seam_points(A, B, step=1.0):
    line = A.exterior.intersection(B.buffer(0.65))
    if line.is_empty: return []
    lines = [line] if line.geom_type == 'LineString' else [g for g in getattr(line, 'geoms', []) if g.geom_type == 'LineString']
    pts = []
    for ln in lines:
        L = ln.length
        for s in np.arange(1.0, L - 1.0, step) if L > 2.5 else []:
            p = ln.interpolate(s); a = ln.interpolate(max(s - 0.6, 0)); b = ln.interpolate(min(s + 0.6, L))
            t = np.array([b.x - a.x, b.y - a.y]); nt = np.hypot(*t)
            if nt < 1e-6: continue
            t /= nt
            for n in (np.array([-t[1], t[0]]), np.array([t[1], -t[0]])):
                if B.contains(Point(p.x + n[0] * 1.2, p.y + n[1] * 1.2)) and not A.contains(Point(p.x + n[0] * 1.2, p.y + n[1] * 1.2)):
                    pts.append(((p.x, p.y), t, n))
    return pts


def feasible(S, R, tab, others, fpR, wall_clr=WALL_CLR, edge_clr=EDGE_CLR, tol=TOL):
    sock = tab.buffer(tol, join_style=2, mitre_limit=3)
    cut = sock.intersection(R)
    if cut.area < 1.0: return None
    # glava (v>=1) mora u celosti biti u prijemniku, a ne sme izaci van spoja
    if sock.difference(R.union(S).buffer(GAP + 0.3)).area > 0.02: return None
    # ne sme dirati zid prijemnika
    s1 = cut.distance(fpR) if not fpR.is_empty else 9
    if s1 < wall_clr: return None
    # rub baze prijemnika oko zleba (osim strane prema izvoru)
    free = R.exterior.difference(S.buffer(GAP + 0.5))
    s2 = cut.distance(free) if not free.is_empty else 9
    if s2 < edge_clr: return None
    # ne sme dirati ostale baze
    for o in others:
        if sock.buffer(0.3).intersects(o): return None
    # koren jezicka mora lezati u izvoru
    c = list(tab.exterior.coords); root = Polygon([c[0], c[1], c[2], c[5]])
    if root.difference(S.buffer(0.02)).area > 0.8: return None
    return min(s1, 6.0) + min(s2, 6.0)


def joints(bases, fp, tags, fused=()):
    cur = dict(bases)
    tabs = []          # (src, dst, poly, preset)
    report = []
    pairs = []
    for i, a in enumerate(tags):
        for b in tags[i + 1:]:
            if frozenset((a, b)) in fused: continue
            if bases[a].distance(bases[b]) <= 0.65 and bases[a].intersection(bases[b]).area < 0.05:
                pairs.append((a, b))
    for a, b in pairs:
        L = bases[a].exterior.intersection(bases[b].buffer(0.65)).length
        want = 1 if L < 40 else (2 if L < 110 else 3)
        chosen = []
        for (wc, ec) in LEVELS:
            for pi, (wn, wh, d) in enumerate(PRESETS):
                cands = []
                for (S, R) in ((a, b), (b, a)):
                    for (p, t, n) in seam_points(cur[S], cur[R]):
                        tab = tab_poly(p, t, n, wn, wh, d)
                        others = [cur[o] for o in tags if o not in (a, b)]
                        sc = feasible(cur[S], cur[R], tab, others, fp[R], wc, ec)
                        if sc is not None: cands.append((sc + (0.4 if S == a else 0), S, R, p, tab))
                cands.sort(key=lambda c: -c[0])
                sel = []
                for c in cands:
                    if len(sel) >= want: break
                    if all(np.hypot(c[3][0] - s_[3][0], c[3][1] - s_[3][1]) >= SPACING for s_ in sel) and \
                       all(not c[4].buffer(TOL + 0.3).intersects(s_[4]) for s_ in sel):
                        sel.append(c)
                if len(sel) >= want:
                    chosen = [(c, pi) for c in sel]; break
                if len(sel) > len(chosen): chosen = [(c, pi) for c in sel]
            if len(chosen) >= want: break
        for (c, pi) in chosen:
            _, S, R, p, tab = c
            cur[S] = unary_union([cur[S], tab]).buffer(0)
            cur[R] = cur[R].difference(tab.buffer(TOL, join_style=2, mitre_limit=3))
            tabs.append((S, R, tab, PRESETS[pi]))
        report.append((a, b, round(L, 1), want, len(chosen), [PRESETS[pi] for _, pi in chosen]))
    for t in tags:
        g = cur[t]
        if g.geom_type == 'MultiPolygon': cur[t] = max(g.geoms, key=lambda q: q.area)
    return cur, tabs, report
