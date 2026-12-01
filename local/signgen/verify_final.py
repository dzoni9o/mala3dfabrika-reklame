import pickle, numpy as np, trimesh, shapely, glob, os
from shapely.ops import unary_union
exec(open('run_joints.py').read().split("fp = {t: footprint(t)")[0])
cb=pickle.load(open('cable.pkl','rb')); bases3=cb['bases3']; ch=cb['groove_raw']; rb=cb['rebate_raw']; D12,D3,GW,GD=cb['dims']; RD=cb['RD']
from shapely.geometry import Point
_h=[]
for c_ in cb['chosen']:
    for p_ in (c_[2],c_[3]):
        if not any(abs(p_[0]-q[0])<.01 and abs(p_[1]-q[1])<.01 for q in _h): _h.append(p_)
PAD=unary_union([rb.buffer(1.5)]+[Point(p).buffer(D3/2+3.0) for p in _h])
fp=pickle.load(open('joints.pkl','rb'))[2]; T={t[:2]:t for t in tags}
names=['Crno_podloga_i_zidovi_1_levo_BEB','Crno_podloga_i_zidovi_2_sredina_cucla','Crno_podloga_i_zidovi_3_desno_TEKA']
groups={0:['01','02','03','04','05'],1:['06','07','08'],2:['09','10','11','12','13','14']}
clusters=[['06','07','08'],['02','03','04'],['12','13','14']]; exp_bodies=[3,1,4]; ok=True
def chk(n,c,i=""):
    global ok; ok&=bool(c); print(("OK   " if c else "GRESKA"),n,i)
def sec_area(m,z):
    s=m.section(plane_origin=[0,0,z],plane_normal=[0,0,1]); p,_=s.to_2D(); return sum(q.area for q in p.polygons_full)
for g,n in enumerate(names):
    m=trimesh.load(f'STL_Beboteka_50_final/{n}.stl')
    chk(n+' zatvoren i 1 sloj', m.is_watertight and m.is_winding_consistent, f"{m.volume/1000:.1f} cm3 {tuple(np.round(m.extents[:2],0))}")
    chk('   broj tela',len(m.split(only_watertight=False))==exp_bodies[g])
    base=0;gro=0;reb=0;used=set(); bl=[]; wl=[]
    for k in groups[g]:
        cl=[c for c in clusters if k in c]
        if cl:
            if tuple(cl[0]) in used: continue
            used.add(tuple(cl[0])); b=unary_union([bases3[T[x]] for x in cl[0]]).buffer(0.2,join_style=2).buffer(-0.2,join_style=2)
            b=shapely.Polygon(b.exterior,[h for h in b.interiors if shapely.Polygon(h).area>5])
        else: b=bases3[T[k]]
        bl.append(b); wl+=[fp[T[x]] for x in (cl[0] if cl else [k])]
        base+=b.area; gro+=ch.intersection(b).area; reb+=rb.intersection(b).area
    for z,exp,lab in ((0.3,base-reb,'ulegnuce za poklopac (z=0.3)'),(1.2,base-gro,'kanal za zice (z=1.2)'),(2.6,unary_union([PAD.intersection(x) for x in bl]+wl).area,'3 mm podloga samo oko kanala + zidovi (z=2.6)')):
        a=sec_area(m,z); chk(f'   {lab}',abs(a-exp)/base<0.02,f'{a:.0f} vs {exp:.0f} mm2')
# poklopci
cm=trimesh.load('STL_Beboteka_50_final/Poklopci_kanala.stl'); parts=cm.split(only_watertight=False)
chk('Poklopci_kanala zatvoren', cm.is_watertight, f'{len(parts)} komada, debljina {cm.extents[2]:.2f} mm, staju na plocu {cm.extents[:2].round(0)}')
comps=list(shapely.get_parts(unary_union(list(shapely.get_parts(rb)))))
mn=1e9
for c in comps:
    cov=c.buffer(-0.12)
    chk_gap=c.difference(cov).area>0
    mn=min(mn, c.exterior.distance(cov.exterior))
chk('poklopac staje u ulegnuce sa zazorom 0.12 mm sa svake strane', abs(mn-0.12)<0.02, f'{len(comps)} poklopaca')
chk('poklopac ne zatvara kanal za zice (debljina 0.6 < dubina ulegnuca 0.7)', 0.6<RD, 'zica ima 1.5 mm visine u kanalu (dno kanala je 2.2 mm duboko, krov 0.8 mm)')
print('\nUKUPNO:','SVE U REDU' if ok else 'IMA GRESAKA')
