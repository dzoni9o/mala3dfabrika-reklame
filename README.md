# Mala 3D fabrika · Generator svetlećih reklama

Slika (tamno telo + svetli delovi) -> STL za štampu: zadnja ploča za zid (ključaonice, jedna uzdignuta zona
za USB-C Ø12,1 sa strane, LED traka), prednja ploča sa odstojnicima (cevi sa rupom po sredini, šraf 3x14 sa zadnje strane) i difuzori.
3D prikaz u pregledaču.

- `public/` — sajt (HTML/JS, three.js sa CDN-a)
- `api/generate.py` — Vercel Python funkcija, poziva `core/sign_v3.py` (traje oko 5 s)
- `core/sign_v3.py` — generator (shapely, trimesh, manifold3d, opencv)
- `local/` — stariji pipeline za slova (Beboteka, deli na više komada); radi samo lokalno

CLI: `python core/sign_v3.py slika.png izlaz --max 230 --entry-side left --entry-pos 0.5`

Ograničenja: natpis do 250 mm (stol A1), delovi koji se ne dodiruju još se ne spajaju, nema stalka za sto.
