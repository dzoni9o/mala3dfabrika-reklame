"""Zaobljena izbocina za USB-C konektor (dubok ~15 mm) na desnom zidu slova A."""
import numpy as np, shapely
from shapely.geometry import Polygon, box
from shapely import affinity
PW   = 14.0    # unutrasnja sirina dzepa
PD   = 15.5    # unutrasnja dubina dzepa, od spoljne ivice zida
WALL = 2.6     # zid izbocine
R_OUT= 7.0     # zaobljenje spolja
BASE_M = 3.5   # podloga oko izbocine
import json as _j
_C = _j.load(open('config.json'))
Z_FLOOR = _C['base_t']; Z_TOP_POCKET = _C['base_t'] + _C['depth'] - 1.6   # dzep od poda do 18 mm (iznad ostaje krov 3 mm)
Z_HOLE = (Z_FLOOR + Z_TOP_POCKET)/2  # osa rupe 12,2 mm
def frame(P, N, geom):
    """lokalno (u napred = N, v bocno) -> globalne koordinate"""
    ang = np.degrees(np.arctan2(N[1], N[0]))
    g = affinity.rotate(geom, ang, origin=(0, 0))
    return affinity.translate(g, P[0], P[1])
def make(P, N):
    P = np.array(P, float); N = np.array(N, float); N /= np.hypot(*N)
    half = PW/2 + WALL
    shell  = box(-0.8, -half, PD + WALL, half).buffer(-R_OUT).buffer(R_OUT)
    shell  = shell.union(box(-0.8, -half, 6, half))     # koren ostaje ravan (u zidu slova)
    shell  = shell.union(Polygon([(-0.8, -half-5), (-0.8, half+5), (7, half), (7, -half)]))   # ojacanje: izbocina se siri prema slovu
    shell  = shell.buffer(2.0).buffer(-2.0)           # zaobljeni prelazi
    pocket = box(-4.0, -PW/2, PD, PW/2).buffer(-4.2).buffer(4.2).union(box(-4.0, -PW/2, 6, PW/2))
    base   = shell.buffer(BASE_M)
    return dict(shell=frame(P, N, shell), pocket=frame(P, N, pocket), base=frame(P, N, base),
                hole_p0=P + N*(PD - 1.0), N=N)
