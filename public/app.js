import * as THREE from 'three';
import { STLLoader } from 'three/addons/loaders/STLLoader.js';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { unzipSync } from 'fflate';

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
  items.forEach((it) => { it.mesh.position.z = it.kind === 'diffuser' ? 30 * t : it.label === 'ploca' ? -55 * t : 0; });
}
function vis() { items.forEach((it) => { it.mesh.visible = it.kind !== 'diffuser' || $('#df').classList.contains('on'); }); }

function flipZ(geo, depth) {   // ogledalo po z + obrnut redosled temena
  const p = geo.attributes.position.array;
  for (let i = 0; i < p.length; i += 9) {
    for (let k = 0; k < 3; k++) { const a = p[i + 3 + k]; p[i + 3 + k] = p[i + 6 + k]; p[i + 6 + k] = a; }
  }
  for (let i = 2; i < p.length; i += 3) p[i] = depth - p[i];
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
    const mesh = new THREE.Mesh(geo, mat); group.add(mesh); items.push({ mesh, kind: p.kind, color: p.color, label: p.label.replace(/_\d+$/, '') });
  }
  box.getCenter(center); box.getSize(size); $('#empty').style.display = 'none';
  resize(); view('front'); look(); vis(); explode();
}

// ---------- UI ----------
function setImage(src, name) { imageData = src; $('#fname').textContent = name; $('#run').disabled = false; $('#msg').textContent = ''; }
function fileToPng(f) {   // smanji na 1400 px i zadrži providnost
  return new Promise((res, rej) => {
    const img = new Image(); img.onload = () => {
      const k = Math.min(1, 1400 / Math.max(img.width, img.height)), c = document.createElement('canvas');
      c.width = Math.round(img.width * k); c.height = Math.round(img.height * k); c.getContext('2d').drawImage(img, 0, 0, c.width, c.height); res(c.toDataURL('image/png'));
    }; img.onerror = rej; img.src = URL.createObjectURL(f);
  });
}
$('#file').onchange = async (e) => { const f = e.target.files[0]; if (f) setImage(await fileToPng(f), f.name); };
const drop = $('#drop');
['dragover', 'dragenter'].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add('on'); }));
['dragleave', 'drop'].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove('on'); }));
drop.addEventListener('drop', async (e) => { const f = e.dataTransfer.files[0]; if (f) setImage(await fileToPng(f), f.name); });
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
  const params = { max: $('#max').value, strip: $('#strip').value, hole: $('#hole').value, depth: $('#depth').value, entry_side: side, entry_pos: $('#pos').value };
  try {
    const r = await fetch('/api/generate', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ image: imageData, params }) });
    const j = await r.json().catch(() => ({ error: 'server nije odgovorio' }));
    if (!r.ok) throw new Error(j.error || 'greška');
    const zip = b64(j.zip); showModel(j.parts, zip, +params.depth);
    $('#plansvg').innerHTML = j.plan_svg;
    if (zipUrl) URL.revokeObjectURL(zipUrl); zipUrl = URL.createObjectURL(new Blob([zip], { type: 'application/zip' }));
    const s = j.stats, rows = s.files.map((f) => `<tr><td>${f.name}</td><td>${f.size[0]} × ${f.size[1]} mm</td><td>${f.cm3} cm³</td></tr>`).join('');
    $('#infotxt').innerHTML = `<a class="dl" href="${zipUrl}" download="mala3dfabrika_reklama.zip">Preuzmi STL (zip)</a>
      ${(j.warnings || []).map((w) => `<div class="warn">${w}</div>`).join('')}
      <p>Crnog materijala: <b>${s.black_cm3} cm³ ≈ ${s.black_g} g</b> PLA · LED trake treba oko <b>${s.strip_m} m</b> · odstojnika: <b>${s.spacers}</b> (šraf 3×14 mm sa zadnje strane) · ključaonica: <b>${s.keyholes}</b></p>
      <table>${rows}</table>
      <p class="hint">Prednja školjka se štampa licem na stolu (fajl „licem_dole“). Difuzori se štampaju ravno, u beloj ili providnoj boji.</p>`;
    $('#msg').innerHTML = (j.ok ? 'Gotovo: svi delovi su zatvoreni i spremni za štampu.' : 'Pažnja: provera mreže nije prošla.') + ' <a href="#" id="toinfo">Preuzmi</a>';
    $('#toinfo').onclick = (e) => { e.preventDefault(); document.querySelector('[data-t=info]').click(); };
  } catch (e) { $('#msg').textContent = 'Greška: ' + e.message; }
  $('#run').disabled = false;
};
resize();
