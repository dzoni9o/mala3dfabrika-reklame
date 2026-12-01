"""Pokreće ceo postupak slika -> STL u radnom folderu posla.
Upotreba:  python pipeline.py slika.jpg radni_folder [config.json]"""
import sys, os, json, shutil, subprocess, time, zipfile
HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = ['sign_letters.py', 'logo_to_stl.py', 'joints.py', 'bulge.py', 'run_joints.py', 'build_3mf_v2.py', 'apply_keyholes.py', 'keyholes2.py',
           'plan_kabl.py', 'build_cable.py', 'export_final.py', 'export_stl_spojevi.py', 'repair.py', 'verify_final.py', 'draw_cable.py', 'make_preview.py']
def run(image, job, cfg=None, log=print):
    os.makedirs(job, exist_ok=True)
    for s in SCRIPTS: shutil.copy(os.path.join(HERE, s), job)
    c = json.load(open(os.path.join(HERE, '..', 'config.default.json'))); c.update(cfg or {})
    json.dump(c, open(os.path.join(job, 'config.json'), 'w'), indent=1)
    shutil.copy(image, os.path.join(job, 'ulaz' + os.path.splitext(image)[1]))
    img = 'ulaz' + os.path.splitext(image)[1]
    steps = [
        ('Slika u delove (slova, ukrasi, difuzori)', ['logo_to_stl.py', img, '--width', str(c['width']), '--round', str(c['round']), '--min-lit', str(c['min_lit']),
            '--depth', str(c['depth']), '--ornament-depth', str(c['ornament_depth']), '--wall', str(c['wall']), '--face', str(c['face']), '--tol', str(c['tol']), '--out', 'out8']),
        ('Podloga i lastini repovi', ['run_joints.py']),
        ('Ključaonice za kačenje', ['keyholes2.py']),
        ('Ključaonice u podlozi', ['apply_keyholes.py']),
        ('Šupljine za LED', ['plan_kabl.py']),
        ('Kablovi, kanali, rupe, izbočina za USB-C', ['build_cable.py']),
        ('Difuzori', ['export_stl_spojevi.py']),
        ('Izvoz STL', ['export_final.py']),
        ('Popravka mreža', ['repair.py']),
        ('Provera', ['verify_final.py']),
        ('Crtež kablova', ['draw_cable.py']),
        ('3D pregled', ['make_preview.py']),
    ]
    ok = True
    for i, (title, cmd) in enumerate(steps, 1):
        log(f'[{i}/{len(steps)}] {title}'); t0 = time.time()
        p = subprocess.run([sys.executable, '-W', 'ignore'] + cmd, cwd=job, capture_output=True, text=True)
        tail = (p.stdout + p.stderr).strip().splitlines()[-6:]
        if title == 'Provera':
            ok = 'SVE U REDU' in p.stdout; log('   ' + ('provera: SVE U REDU' if ok else 'provera: IMA GRESAKA\n' + p.stdout[-1500:]))
        elif p.returncode != 0:
            log('   GRESKA u koraku:\n   ' + '\n   '.join(tail)); return False
        log(f'   gotovo za {time.time()-t0:.0f} s')
    zp = os.path.join(job, 'Beboteka_STL.zip')
    with zipfile.ZipFile(zp, 'w', zipfile.ZIP_DEFLATED) as z:
        for f in sorted(os.listdir(os.path.join(job, 'STL_Beboteka_50_final'))): z.write(os.path.join(job, 'STL_Beboteka_50_final', f), 'STL/' + f)
        if os.path.exists(os.path.join(job, 'kablovi_konacno.png')): z.write(os.path.join(job, 'kablovi_konacno.png'), 'kablovi.png')
    log('Gotovo: ' + zp); return ok
if __name__ == '__main__':
    img, job = sys.argv[1], sys.argv[2]
    cfg = json.load(open(sys.argv[3])) if len(sys.argv) > 3 else None
    sys.exit(0 if run(img, job, cfg) else 1)
