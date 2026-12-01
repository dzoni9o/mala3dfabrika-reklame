import numpy as np, trimesh, pickle, shapely
from shapely.geometry import Polygon, Point, LineString, box
from shapely.ops import unary_union
exec(open('run_joints.py').read().split("fp = {t: footprint(t)")[0])   # ns, bases, tags, SRC, footprint()
bases2, tabs_raw, fp_old = pickle.load(open('joints.pkl','rb'))
fp = {t: footprint(t) for t in tags}                                    # novi zidovi, bez otvora za kabl
pickle.dump((bases2, tabs_raw, fp), open('joints.pkl','wb'))
for t in tags:
    over = fp[t].difference(bases2[t].buffer(0.01))
    if over.area > 0:
        ext = fp[t].buffer(0.4)
        for o in tags:
            if o != t: bases2[o] = bases2[o].difference(ext.buffer(0.3)) if bases2[o].intersects(ext.buffer(0.3)) else bases2[o]
        bases2[t] = shapely.set_precision(unary_union([bases2[t], ext.intersection(over.buffer(1.5))]).buffer(0.02).buffer(-0.02), 0.001)
        print('korigovana baza', t[:2], 'preostalo van baze %.3f mm2'%fp[t].difference(bases2[t].buffer(0.01)).area)
cav, mic = pickle.load(open('cav.pkl','rb'))
rows, bb, kh = pickle.load(open('screws.pkl','rb'))
def keyhole(x,y,dh,ws,ls): return Point(x,y).buffer(dh/2,64).union(box(x-ws/2,y,x+ws/2,y+ls).union(Point(x,y+ls).buffer(ws/2,32)))
KH = unary_union([keyhole(x,y,*pr) for g,x,y,pr in kh]).buffer(1.0)
TABS = unary_union([Polygon(c).buffer(0.12+0.3) for s,r,c,p in tabs_raw])
T = {t[:2]: t for t in tags}
D12, D3, GW, GD = 12.2, 3.2, 3.5, 2.2
RW, RD = 4.9, 0.7        # ulegnuce za poklopac: sirina, dubina       # precnici rupa (sa tolerancijom), sirina i dubina kanala
HUB=CFG['entry']['hub']
ENTRY_P = np.array([CFG['entry']['x'], CFG['entry']['y']]); ENTRY_N = np.array([CFG['entry']['nx'], CFG['entry']['ny']]); ENTRY_N /= np.hypot(*ENTRY_N)   # bocni ulaz USB-C kabla, desno dole (slovo A)
c12 = Point(*(ENTRY_P - ENTRY_N*7.0))            # tacka u supljini, 7 mm iza zida (samo za razmak rupa 3 mm)
r_sh = 6.1
H12 = Point(c12).buffer(D12/2, 64)
BASEU = unary_union(list(bases2.values())).buffer(0.4)
edges = [('07','06'),('07','08'),('07','05'),('07','09'),('04','02'),('13','12'),('05','03'),('03','01'),[('03','04'),('03','02'),('01','02'),('01','04')],('09','10'),('10','11'),('11','14'),[('14','13'),('14','12'),('11','12'),('11','13')]]
chosen = []            # (a,b,pa,pb,line)
holes = []             # (tag, Point)
def cands(tag, other, n=45):
    ex=[h[1] for h in holes if h[0]==tag]
    if ex and cav[T[tag]].area<400: return [ex[0]]
    reg = cav[T[tag]].buffer(-(D3/2 + 0.5))
    if reg.is_empty: reg = cav[T[tag]].buffer(-(D3/2 + 0.2))
    minx,miny,maxx,maxy = reg.bounds; pts=[]
    for x in np.arange(minx, maxx, 1.2):
        for y in np.arange(miny, maxy, 1.2):
            p = Point(x,y)
            if not reg.contains(p): continue
            if tag==HUB and p.distance(H12) < 3.2+1.6+1.0: continue
            if any(h[0]==tag and h[1].distance(p) < 5.0 for h in holes): continue
            pts.append(p)
    oc = cav[T[other]]
    pts.sort(key=lambda p: p.distance(oc)); return pts[:n]
def free_region(shared=()):
    F = BASEU.buffer(-(RW/2 + 0.05)).difference(TABS.buffer(RW/2 + 0.1)).difference(KH.buffer(RW/2 + 0.2)).difference(H12.buffer(RW/2 + 0.8))
    for c in chosen: F = F.difference(c[4].buffer(RW + 0.5))
    for p in shared: F = F.union(p.buffer(RW*1.2).intersection(BASEU.buffer(-(RW/2+0.05))))
    return F
def try_edge(a, b):
    PA, PB = cands(a, b, 12), cands(b, a, 12)
    sh=[p for p in PA+PB if any(h[1].equals(p) for h in holes)]
    F = free_region(sh); best = None
    for pa in PA:
        for pb in PB:
            L = LineString([pa, pb])
            if L.length < 40 and L.within(F):
                if best is None or L.length < best[0]: best = (L.length, pa, pb, L)
    if best: return best
    # jedan prelom
    for pa in PA[:8]:
        for pb in PB[:8]:
            mid = Point((pa.x+pb.x)/2, (pa.y+pb.y)/2)
            for dx in np.arange(-16, 16.1, 2.0):
                for dy in np.arange(-16, 16.1, 2.0):
                    w = Point(mid.x+dx, mid.y+dy)
                    if not F.contains(w): continue
                    L = LineString([pa, w, pb])
                    if L.length < 60 and L.within(F) and (best is None or L.length < best[0]): best = (L.length, pa, pb, L)
    if best: return best
    # BFS po resetci kroz slobodnu zonu F
    from collections import deque
    from shapely import prepared
    for pa in PA[:6]:
        for pb in PB[:6]:
            minx=min(pa.x,pb.x)-25; maxx=max(pa.x,pb.x)+25; miny=min(pa.y,pb.y)-25; maxy=max(pa.y,pb.y)+25
            st=0.5; nx=int((maxx-minx)/st); ny=int((maxy-miny)/st)
            Fp=prepared.prep(F)
            ok=np.zeros((ny,nx),bool)
            xs=minx+(np.arange(nx)+.5)*st; ys=miny+(np.arange(ny)+.5)*st
            import shapely as _sh
            XX,YY=np.meshgrid(xs,ys); ok=_sh.contains_xy(F,XX,YY)
            def cell(p): return (int((p.y-miny)/st), int((p.x-minx)/st))
            s0,t0=cell(pa),cell(pb)
            ok[s0]=True; ok[t0]=True
            dist=np.full((ny,nx),-1,int); prev={}
            dq=deque([s0]); dist[s0]=0
            while dq:
                c=dq.popleft()
                if c==t0: break
                for dy,dx in ((1,0),(-1,0),(0,1),(0,-1),(1,1),(1,-1),(-1,1),(-1,-1)):
                    n=(c[0]+dy,c[1]+dx)
                    if 0<=n[0]<ny and 0<=n[1]<nx and ok[n] and dist[n]<0:
                        dist[n]=dist[c]+1; prev[n]=c; dq.append(n)
            if dist[t0]<0: continue
            path=[t0]
            while path[-1]!=s0: path.append(prev[path[-1]])
            pts=[(minx+(c[1]+.5)*st, miny+(c[0]+.5)*st) for c in path[::-1]]; pts[0]=(pa.x,pa.y); pts[-1]=(pb.x,pb.y)
            L=LineString(pts)
            for tol in (1.5,1.0,0.6,0.3):
                Ls=L.simplify(tol)
                if Ls.within(F): L=Ls; break
            if best is None or L.length<best[0]: best=(L.length,pa,pb,L)
    return best
for e in edges:
    opts = e if isinstance(e, list) else [e]
    best = None
    for a, b in opts:
        best = try_edge(a, b)
        if best: break
        print('  nema puta', a, b)
    if not best: print('NEMA PUTA ni za jednu opciju', opts); continue
    _, pa, pb, L = best; chosen.append((a,b,pa,pb,L)); holes += [(a,pa),(b,pb)]
    print(f"{a}-{b}: kanal {L.length:.1f} mm {'(sa prelomom)' if len(L.coords)>2 else ''} rupe ({pa.x-bb[0]:.0f},{pa.y-bb[1]:.0f}) i ({pb.x-bb[0]:.0f},{pb.y-bb[1]:.0f})")
# primeni na baze
bases3 = dict(bases2)
cuts = [Point(p).buffer(D3/2, 32) for _, p in holes]
CUT = unary_union(cuts)
for t in tags:
    g = bases3[t].difference(CUT)
    bases3[t] = max([q for q in shapely.get_parts(g) if q.geom_type=='Polygon'], key=lambda q: q.area)
    assert bases3[t].geom_type == 'Polygon', (t, bases3[t].geom_type)
    assert fp[t].difference(bases3[t].buffer(0.01)).area == 0, t
# --- smanji podlogu: samo oko slova (LIP), oko spojeva, kontri i kanala
LIP = CFG['lip']
G = unary_union(list(ns['geoms'].values()))
_ext = unary_union([Polygon(p.exterior) for p in shapely.get_parts(G.buffer(0.01))])
_cnt = [h for h in shapely.get_parts(_ext.difference(G)) if h.area < 600]
_Z = [Polygon(tb[2]).buffer(5.0, join_style=1) for tb in tabs_raw]
_kh = pickle.load(open('screws.pkl','rb'))[2]
def _keyhole(x,y,dh,ws,ls): return Point(x,y).buffer(dh/2,64).union(box(x-ws/2,y,x+ws/2,y+ls).union(Point(x,y+ls).buffer(ws/2,32)))
_K = [_keyhole(x,y,*pr).buffer(3.0) for (gi,x,y,pr) in _kh]
_C = [c[4].buffer(RW/2 + 1.3, cap_style=1) for c in chosen] + [Point(p).buffer(D3/2 + 3.0) for _, p in holes]
MASK = unary_union([G.buffer(LIP, join_style=1)] + _cnt + _Z + _K + _C)
for t in tags:
    g = bases3[t].intersection(MASK)
    ps = [q for q in shapely.get_parts(g) if q.geom_type == 'Polygon' and q.area > 5]
    main = max(ps, key=lambda q: q.area)
    rest = [q for q in ps if q is not main and q.buffer(0.3).intersects(main)]
    bases3[t] = shapely.set_precision(unary_union([main] + rest).buffer(0.05).buffer(-0.05), 0.001)
    assert bases3[t].geom_type == 'Polygon', (t, bases3[t].geom_type, [round(q.area) for q in shapely.get_parts(bases3[t])])
    assert fp[t].difference(bases3[t].buffer(0.01)).area == 0, t
import bulge
BUL = bulge.make(ENTRY_P, ENTRY_N)
bases3[T['14']] = shapely.set_precision(unary_union([bases3[T['14']], BUL['base']]).buffer(0.02).buffer(-0.02), 0.001)
assert bases3[T['14']].geom_type == 'Polygon'
groove = unary_union([c[4].buffer(GW/2, cap_style=1) for c in chosen])
grooves = {t: shapely.set_precision(groove.intersection(bases3[t]), 0.001) for t in tags}
pickle.dump(dict(bases3=bases3, grooves=grooves, c12=(c12.x if hasattr(c12,'x') else c12[0], c12.y if hasattr(c12,'y') else c12[1]), chosen=[(a,b,(pa.x,pa.y),(pb.x,pb.y)) for a,b,pa,pb,L in chosen], dims=(D12,D3,GW,GD), entry=(ENTRY_P.tolist(), ENTRY_N.tolist()), bulge=BUL, bb=bb, groove_raw=groove, rebate_raw=unary_union([c[4].buffer(RW/2, cap_style=1) for c in chosen]), RW=RW, RD=RD), open('cable.pkl','wb'))
print('ukupno rupa 3 mm:', len(holes), ' kanala:', len(chosen), ' ukupna duzina kanala %.0f mm'%sum(c[4].length for c in chosen))
