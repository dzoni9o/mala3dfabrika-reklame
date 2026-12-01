"""Popravlja sitne otvorene ivice (sliveri) u crnim STL fajlovima posle izvoza."""
import glob, numpy as np, trimesh
for f in sorted(glob.glob('STL_Beboteka_50_final/Crno*.stl')):
    m = trimesh.load(f)
    if m.is_watertight and m.is_winding_consistent:
        print('OK        ', f.split('/')[-1]); continue
    for _ in range(8):
        r = trimesh.grouping.group_rows(m.edges_sorted, require_count=1)
        if len(r) == 0: break
        vs = sorted(set(m.edges_sorted[r].ravel().tolist())); tgt = vs[0]
        for v in vs[1:]:
            if np.linalg.norm(m.vertices[v] - m.vertices[tgt]) < 0.3: m.faces[m.faces == v] = tgt
        m.update_faces(m.nondegenerate_faces()); m.remove_unreferenced_vertices()
    trimesh.repair.fix_normals(m)
    if m.is_watertight and m.is_winding_consistent: m.export(f)
    print('POPRAVLJEN' if m.is_watertight else 'NIJE ZATVOREN', f.split('/')[-1])
