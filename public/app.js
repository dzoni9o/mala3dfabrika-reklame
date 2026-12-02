import * as THREE from 'three';
import { STLLoader } from 'three/addons/loaders/STLLoader.js';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { unzipSync, zipSync } from 'fflate';
import { initPlan, showPlan, planLayout, resetPlan, planMsg } from './plan.js?v=8';

const $ = (s) => document.querySelector(s);
let imageData = null, side = 'left', lit = false, items = [], center = new THREE.Vector3(), size = new THREE.Vector3(200, 200, 20), zipUrl = null;

// ---------- 3D ----------
const cv = $('#cv');
const renderer = new THREE.WebGLRenderer({ canvas: cv, antialias: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
const scene = new THREE.Scene(); scene.background = new THREE.Color(0xe9ebf1);
const camera = new THREE.PerspectiveCamera(32, 1, 1, 5000);
const controls = new OrbitControls(camera, cv); controls.enableDamping = true;
scene.add(new THREE.HemisphereLight(0xffffff, 0x8a8f99, 1.0));
const key = new THREE.DirectionalLight(0xffffff, 1.5); key.position.set(-300, 400, 700); scene.add(key);
const group = new THREE.Group(); scene.add(group);
function resize() { const r = cv.parentElement.getBoundingClientRect(); if (!r.width) return; renderer.setSize(r.width, r.height, false); camera.aspect = r.width / r.height; camera.updateProjectionMatrix(); }
addEventListener('resize', resize);
(function loop() { requestAnimationFrame(loop); controls.update(); renderer.render(scene, camera); })();

function view(name) {
  const d = Math.max(size.x / camera.aspect, size.y) * 1.2 / Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)) / 2 + 40;
  const v = { front: [0, 0, 1], back: [0, 0, -1], iso: [-0.55, 0.45, 0.8] }[name];
  camera.position.copy(center).addScaledVector(new THREE.Vector3(...v).normalize(), d); controls.target.copy(center); camera.up.set(0, 1, 0); camera.lookAt(center);
}
function look() {
  scene.background.set(lit ? 0x050506 : 0xe9ebf1); key.intensity = lit ? 0.3 : 1.5;
  for (const it of items) {
    const m = it.mesh.material;
    if (it.kind === 'diffuser') { m.emissive.set(lit ? it.color : 0x000000); m.emissiveIntensity = lit ? 1.1 : 0; }
    else m.color.set(lit ? 0x111113 : it.color);
  }
  $('#lit').classList.toggle('on', lit);
}
function explode() {
  const t = +$('#exp').value / 100;
  items.forEach((it) => { it.mesh.position.z = it.kind === 'diffuser' ? 30 * t : it.label === 'ploca' ? -55 * t : it.label === 'sraf' ? -85 * t : 0; });
}
function vis() { items.forEach((it) => { it.mesh.visible = it.kind !== 'diffuser' || $('#df').classList.contains('on'); }); }

function flipZ(geo, depth) {   // vraća rotaciju od 180° oko x ose (y i z menjaju znak), orijentacija trouglova ostaje
  const p = geo.attributes.position.array;
  for (let i = 0; i < p.length; i += 3) { p[i + 1] = -p[i + 1]; p[i + 2] = depth - p[i + 2]; }
  geo.attributes.position.needsUpdate = true;
}
function showModel(parts, zipBytes, depth) {
  items.forEach((it) => { group.remove(it.mesh); it.mesh.geometry.dispose(); }); items = [];
  const files = unzipSync(zipBytes), loader = new STLLoader(), box = new THREE.Box3();
  for (const p of parts) {
    const geo = loader.parse(files[p.file].buffer.slice(files[p.file].byteOffset, files[p.file].byteOffset + files[p.file].byteLength));
    if (p.flipz) flipZ(geo, p.flipz);
    geo.computeVertexNormals(); geo.computeBoundingBox(); box.union(geo.boundingBox);
    const mat = new THREE.MeshStandardMaterial({ color: p.color, roughness: p.kind === 'diffuser' ? 0.35 : 0.6, metalness: 0.05 });
    for (const pos of (p.positions || [null])) {   // šrafovi: jedan model postavljen na svako mesto odstojnika
      const mesh = new THREE.Mesh(geo, mat.clone()); if (pos) mesh.position.set(pos[0], pos[1], 0);
      group.add(mesh); items.push({ mesh, kind: p.kind, color: p.color, label: p.label.replace(/_\d+$/, '') });
    }
  }
  box.getCenter(center); box.getSize(size); $('#empty').style.display = 'none';
  resize(); view('front'); look(); vis(); explode();
}

// ---------- ručno označavanje šta svetli ----------
const mk = $('#mk'), mkc = mk.getContext('2d');
function initMarks(src) {
  const im = new Image(); im.onload = () => {
    mkW = mk.width = im.width; mkH = mk.height = im.height; mkc.clearRect(0, 0, mkW, mkH); mkc.drawImage(im, 0, 0);
    mkImg = mkc.getImageData(0, 0, mkW, mkH); mkMask = new Uint8Array(mkW * mkH); drawMarks();
  }; im.src = src;
}
function drawMarks() {
  if (!mkImg) return; const out = new ImageData(new Uint8ClampedArray(mkImg.data), mkW, mkH), d = out.data;
  for (let i = 0; i < mkMask.length; i++) if (mkMask[i]) { d[i * 4] = d[i * 4] * 0.4 + 255 * 0.6; d[i * 4 + 1] = d[i * 4 + 1] * 0.4 + 140 * 0.6; d[i * 4 + 2] = d[i * 4 + 2] * 0.4; d[i * 4 + 3] = 255; }
  mkc.putImageData(out, 0, 0);
}
mk.addEventListener('click', (e) => {
  if (!mkImg) return; const r = mk.getBoundingClientRect(), x = Math.floor((e.clientX - r.left) * mkW / r.width), y = Math.floor((e.clientY - r.top) * mkH / r.height);
  const D = mkImg.data, p0 = (y * mkW + x) * 4; if (D[p0 + 3] < 128) return;
  const sr = D[p0], sg = D[p0 + 1], sb = D[p0 + 2], on = !mkMask[y * mkW + x], seen = new Uint8Array(mkW * mkH), st = [y * mkW + x]; seen[st[0]] = 1;
  while (st.length) {   // popuna oblasti slične boje (povezane)
    const i = st.pop(); mkMask[i] = on ? 1 : 0; const px = i % mkW, py = (i / mkW) | 0;
    for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
      const nx = px + dx, ny = py + dy; if (nx < 0 || ny < 0 || nx >= mkW || ny >= mkH) continue; const j = ny * mkW + nx; if (seen[j]) continue; seen[j] = 1;
      const q = j * 4; if (D[q + 3] < 128 || Math.max(Math.abs(D[q] - sr), Math.abs(D[q + 1] - sg), Math.abs(D[q + 2] - sb)) > 60) continue; st.push(j);
    }
  }
  drawMarks();
});
$('#mkclear').onclick = () => { if (mkMask) { mkMask.fill(0); drawMarks(); } };
function maskPng() {
  if (!mkMask || !mkMask.some((v) => v)) return null; const c = document.createElement('canvas'); c.width = mkW; c.height = mkH; const x = c.getContext('2d'), o = x.createImageData(mkW, mkH);
  for (let i = 0; i < mkMask.length; i++) { const v = mkMask[i] ? 255 : 0; o.data[i * 4] = o.data[i * 4 + 1] = o.data[i * 4 + 2] = v; o.data[i * 4 + 3] = 255; }
  x.putImageData(o, 0, 0); return c.toDataURL('image/png');
}

// ---------- kvalitet štampe ----------
const PRESETS = { brzo: [1.2, 0.8, 1.2, 1.2, 1.6], std: [1.2, 0.8, 1.2, 1.6, 2.0], cvrsto: [1.6, 1.0, 1.8, 1.6, 2.0] };
const QIDS = ['#q_wall', '#q_ring', '#q_pocket', '#q_face', '#q_back'];
function applyPreset() { const v = PRESETS[$('#preset').value]; if (v) QIDS.forEach((id, i) => { $(id).value = v[i]; }); }
$('#preset').onchange = applyPreset;
QIDS.forEach((id) => { $(id).addEventListener('input', () => { $('#preset').value = 'custom'; }); });
applyPreset();

// ---------- UI ----------
let mkW = 0, mkH = 0, mkImg = null, mkMask = null;
function setImage(src, name) { imageData = src; initMarks(src); resetPlan(); $('#fname').textContent = name; $('#run').disabled = false; $('#msg').textContent = ''; }
function drawToPng(img, w, h) {   // smanji na 1400 px i zadrži providnost
  const k = Math.min(1, 1400 / Math.max(w, h)), c = document.createElement('canvas');
  c.width = Math.max(1, Math.round(w * k)); c.height = Math.max(1, Math.round(h * k));
  c.getContext('2d').drawImage(img, 0, 0, c.width, c.height); return c.toDataURL('image/png');
}
function loadImg(url) { return new Promise((res, rej) => { const im = new Image(); im.onload = () => res(im); im.onerror = () => rej(new Error('slika se ne može učitati')); im.src = url; }); }
async function svgToPng(f) {   // SVG: čitaj dimenzije iz viewBox-a, pa nacrtaj u velikoj rezoluciji
  let txt = await f.text();
  const doc = new DOMParser().parseFromString(txt, 'image/svg+xml'), root = doc.documentElement, vb = (root.getAttribute('viewBox') || '').split(/[\s,]+/).map(Number);
  let w = vb.length === 4 ? vb[2] : parseFloat(root.getAttribute('width')), h = vb.length === 4 ? vb[3] : parseFloat(root.getAttribute('height'));
  if (!(w > 0 && h > 0)) { w = 1000; h = 1000; }
  const k = 1400 / Math.max(w, h); root.setAttribute('width', Math.round(w * k)); root.setAttribute('height', Math.round(h * k));
  if (!root.getAttribute('viewBox')) root.setAttribute('viewBox', `0 0 ${w} ${h}`);
  const url = URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(root)], { type: 'image/svg+xml' }));
  const im = await loadImg(url); return drawToPng(im, im.width, im.height);
}
async function pdfToPng(f) {   // PDF: prva strana preko pdf.js
  const pdfjs = await import('https://esm.sh/pdfjs-dist@4.4.168/build/pdf.min.mjs');
  pdfjs.GlobalWorkerOptions.workerSrc = 'https://esm.sh/pdfjs-dist@4.4.168/build/pdf.worker.min.mjs';
  const pdf = await pdfjs.getDocument({ data: new Uint8Array(await f.arrayBuffer()) }).promise, page = await pdf.getPage(1);
  const v0 = page.getViewport({ scale: 1 }), v = page.getViewport({ scale: 1400 / Math.max(v0.width, v0.height) }), c = document.createElement('canvas');
  c.width = Math.round(v.width); c.height = Math.round(v.height); await page.render({ canvasContext: c.getContext('2d'), viewport: v }).promise;
  return c.toDataURL('image/png');   // PDF nema providnost: bela pozadina se tretira kao prazno
}
async function fileToPng(f) {
  const n = f.name.toLowerCase();
  if (f.type === 'image/svg+xml' || n.endsWith('.svg')) return svgToPng(f);
  if (f.type === 'application/pdf' || n.endsWith('.pdf')) return pdfToPng(f);
  const im = await loadImg(URL.createObjectURL(f)); return drawToPng(im, im.width, im.height);
}
async function pick(f) { if (!f) return; $('#msg').textContent = 'Učitavam…'; try { setImage(await fileToPng(f), f.name); } catch (e) { $('#msg').textContent = 'Greška: ' + e.message; } }
$('#file').onchange = (e) => pick(e.target.files[0]);
const drop = $('#drop');
['dragover', 'dragenter'].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add('on'); }));
['dragleave', 'drop'].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove('on'); }));
drop.addEventListener('drop', (e) => pick(e.dataTransfer.files[0]));
function samplePlug() {   // primer: utikač nacrtan na platnu (providna pozadina)
  const c = document.createElement('canvas'); c.width = 600; c.height = 700; const x = c.getContext('2d');
  x.fillStyle = '#111'; x.fillRect(190, 20, 70, 160); x.fillRect(340, 20, 70, 160);
  x.beginPath(); x.roundRect(60, 160, 480, 500, 110); x.fill();
  x.fillStyle = '#ffd400'; x.beginPath(); x.ellipse(205, 340, 50, 70, 0, 0, 7); x.fill(); x.beginPath(); x.ellipse(395, 340, 50, 70, 0, 0, 7); x.fill();
  x.strokeStyle = '#ffd400'; x.lineWidth = 36; x.lineCap = 'round'; x.beginPath(); x.arc(300, 440, 100, 0.25 * Math.PI, 0.75 * Math.PI); x.stroke();
  return c.toDataURL('image/png');
}
$('#sample').onclick = () => setImage(samplePlug(), 'primer (utikač)');
document.querySelectorAll('#side button').forEach((b) => b.onclick = () => { side = b.dataset.s; document.querySelectorAll('#side button').forEach((x) => x.classList.toggle('on', x === b)); });
document.querySelectorAll('.tabs button').forEach((b) => b.onclick = () => {
  document.querySelectorAll('.tabs button').forEach((x) => x.classList.toggle('on', x === b));
  document.querySelectorAll('.pane').forEach((p) => p.classList.toggle('on', p.id === b.dataset.t)); resize();
});
$('#lit').onclick = () => { lit = !lit; look(); };
$('#df').onclick = () => { $('#df').classList.toggle('on'); vis(); };
$('#exp').oninput = explode;
document.querySelectorAll('[data-v]').forEach((b) => b.onclick = () => view(b.dataset.v));

function b64(s) { const bin = atob(s), u = new Uint8Array(bin.length); for (let i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i); return u; }
$('#run').onclick = async () => {
  $('#run').disabled = true; $('#msg').textContent = 'Generišem… (oko 5 sekundi)';
  const params = { max: $('#max').value, strip: $('#strip').value, hole: $('#hole').value, depth: $('#depth').value, entry_side: side, entry_pos: $('#pos').value, lit_mode: $('#litmode').value, backer: $('#backer').value, backer_margin: $('#bmargin').value,
    wall: $('#q_wall').value, ring_wall: $('#q_ring').value, pocket_wall: $('#q_pocket').value, face: $('#q_face').value, back: $('#q_back').value };
  try {
    const r = await fetch('/api/generate', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ image: imageData, mask: maskPng(), layout: planLayout(+params.max), params }) });
    const j = await r.json().catch(() => ({ error: 'server nije odgovorio' }));
    if (!r.ok) throw new Error(j.error || 'greška');
    const zip = b64(j.zip); showModel(j.parts, zip, +params.depth);
    showPlan(j.edit, +params.max);
    const all = unzipSync(zip), keep = {}; for (const k in all) if (!k.startsWith('pregled_')) keep[k] = all[k];   // pregledni fajlovi ne idu u preuzimanje
    if (zipUrl) URL.revokeObjectURL(zipUrl); zipUrl = URL.createObjectURL(new Blob([zipSync(keep)], { type: 'application/zip' }));
    const s = j.stats, rows = s.files.map((f) => `<tr><td>${f.name}</td><td>${f.size[0]} × ${f.size[1]} mm</td><td>${f.cm3} cm³</td></tr>`).join('');
    $('#infotxt').innerHTML = `<a class="dl" href="${zipUrl}" download="mala3dfabrika_reklama.zip">Preuzmi STL (zip)</a>
      ${(j.warnings || []).map((w) => `<div class="warn">${w}</div>`).join('')}
      <p>Crnog materijala: <b>${s.black_cm3} cm³ ≈ ${s.black_g} g</b> PLA · LED trake treba oko <b>${s.strip_m} m</b> · odstojnika: <b>${s.spacers}</b> (plastični šrafovi sa navojem su u fajlu Plasticni_srafovi_${s.screws}x.stl, ulaze sa zadnje strane odvijačem) · ključaonica: <b>${s.keyholes}</b></p>
      <table>${rows}</table>
      <p class="hint">Prednja školjka se štampa licem na stolu (fajl „licem_dole“). Difuzori se štampaju ravno, u beloj ili providnoj boji.</p>`;
    $('#msg').innerHTML = (j.ok ? 'Gotovo: svi delovi su zatvoreni i spremni za štampu.' : 'Pažnja: provera mreže nije prošla.') + ' <a href="#" id="toinfo">Preuzmi</a>';
    $('#toinfo').onclick = (e) => { e.preventDefault(); document.querySelector('[data-t=info]').click(); };
  } catch (e) { $('#msg').textContent = 'Greška: ' + e.message; planMsg('Greška: ' + e.message); }
  $('#run').disabled = false;
};
initPlan({ onApply: () => $('#run').click() });
resize();
