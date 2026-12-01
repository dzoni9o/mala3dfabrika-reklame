"""Sklopljeni 3D pregled: crni delovi na stvarnim pozicijama + difuzori po bojama + manifest.json."""
import json, glob, os, shutil, re, numpy as np, trimesh
CFG = json.load(open('config.json')); man = json.load(open('manifest_black.json')); BASE_T = man['base_t']
PAL = {'plava': '#3fa7f5', 'zuta': '#ffc928', 'roze': '#f27cae', 'ljubicasta': '#9b7ac8', 'narandzasta': '#ff9f45', 'zelena': '#4fc4a3'}
out = 'preview'; shutil.rmtree(out, ignore_errors=True); os.makedirs(out)
items = []
for name, off in man['black'].items():
    m = trimesh.load('STL_Beboteka_50_final/' + name); m.apply_translation(off); m.export(f'{out}/{name}')
    items.append(dict(file=name, kind='black', color='#1b1b1d', label=name.replace('Crno_podloga_i_zidovi_', '').replace('.stl', '')))
for f in sorted(glob.glob('out8/*_lice.stl')):
    tag = os.path.basename(f)[:-9]; col = tag.split('_', 1)[1]
    telo = trimesh.load(f'out8/{tag}_telo.stl'); lice = trimesh.load(f)
    lice.apply_translation([0, 0, BASE_T + telo.bounds[1][2] - lice.bounds[1][2]])
    lice.export(f'{out}/{tag}_difuzor.stl')
    items.append(dict(file=f'{tag}_difuzor.stl', kind='diffuser', color=PAL.get(col, '#ffffff'), label=tag))
json.dump(dict(items=items, size=[float(x) for x in trimesh.util.concatenate([trimesh.load(f'{out}/{i["file"]}') for i in items]).extents]), open(f'{out}/manifest.json', 'w'))
print('pregled:', len(items), 'stavki')
