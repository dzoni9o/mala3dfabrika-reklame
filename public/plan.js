// Plan ploče: ručno postavljanje odstojnika (šrafova) i ključaonica.
// Dodir na zeleno polje = dodaj, prevuci = pomeri, dodir na postojeći = skloni, dva prsta / točkić = zum, prevlačenje praznog mesta = pomeranje plana.
const NS = 'http://www.w3.org/2000/svg';
const $ = (s) => document.querySelector(s);

let E = null;              // podaci sa servera (osnova plana, dozvoljene zone, položaji)
let svg = null, zoneT = null, zoneK = null, marks = null;
let vb = null;             // trenutni viewBox [x, y, w, h] (ista razmera kao element)
let mode = 'tube';
let T = [], K = [];        // položaji u koordinatama plana (x, -y u mm)
let manual = false, layMax = null, hist = [];
let onApply = () => {};
const ptrs = new Map();
let drag = null, pan = null, pinch = null, gesture = false;

const el = (n, a = {}) => { const e = document.createElementNS(NS, n); for (const k in a) e.setAttribute(k, a[k]); return e; };
const R = () => E.tube_r;
const [KH, KS, KL] = [0, 1, 2];

export function initPlan(opts) {
  onApply = opts.onApply || onApply;
  document.querySelectorAll('#pmode button').forEach((b) => b.onclick = () => {
    mode = b.dataset.m; document.querySelectorAll('#pmode button').forEach((x) => x.classList.toggle('on', x === b)); draw();
  });
  $('#pundo').onclick = () => { if (!hist.length) return; const h = hist.pop(); T = h.T; K = h.K; manual = h.manual; draw(); };
  $('#pauto').onclick = () => { snap(); manual = false; T = []; K = []; draw(); hint('Raspored bira program. Pritisni „Generiši“.'); };
  $('#pzin').onclick = () => zoomAt(0.7);
  $('#pzout').onclick = () => zoomAt(1 / 0.7);
  $('#pfit').onclick = () => { vb = null; fit(); };
  $('#papply').onclick = () => { hint('Generišem…'); onApply(); };
  new ResizeObserver(() => fit(true)).observe($('#plansvg'));
  build();
}

// novi rezultat sa servera (max = dužina natpisa za koju su položaji izračunati)
export function showPlan(edit, max) {
  const keepView = E && vb && max === layMax;
  E = edit; layMax = max; T = edit.tubes.map((p) => p.slice()); K = edit.keys.map((p) => p.slice());
  manual = !!(edit.manual && (edit.manual.tubes || edit.manual.keys)); hist = [];
  const old = vb; build(); if (keepView) { vb = old; setVB(); } draw();
}

// ručni raspored za server (u mm), ili null ako bira program
export function planLayout(curMax) {
  if (!manual || !E) return null;
  const k = layMax ? curMax / layMax : 1;            // promenjena veličina natpisa: koordinate se skaliraju
  return { tubes: T.map(([x, y]) => [x * k, -y * k]), keys: K.map(([x, y]) => [x * k, -y * k]) };
}

export function planMsg(t) { hint(t, true); }

export function resetPlan() { E = null; T = []; K = []; manual = false; hist = []; vb = null; build(); }

function hint(t, err = false) { const h = $('#phint'); h.textContent = t; h.classList.toggle('err', err); }
function snap() { hist.push({ T: T.map((p) => p.slice()), K: K.map((p) => p.slice()), manual }); if (hist.length > 50) hist.shift(); }

function build() {
  const host = $('#plansvg'); host.innerHTML = ''; svg = null;
  const has = !!E; document.querySelectorAll('#plan .pbar button').forEach((b) => { b.disabled = !has; });
  if (!E) { host.innerHTML = '<div class="pempty">Plan se pojavljuje posle prvog generisanja.</div>'; hint(''); return; }
  svg = el('svg'); const base = el('g'); base.innerHTML = E.base;
  zoneT = el('path', { d: E.tube_ok || 'M0 0', fill: '#22c55e', 'fill-opacity': '0.35', 'fill-rule': 'evenodd' });
  zoneK = el('path', { d: E.key_ok || 'M0 0', fill: '#22c55e', 'fill-opacity': '0.35', 'fill-rule': 'evenodd' });
  zoneT._rings = rings(E.tube_ok); zoneK._rings = rings(E.key_ok);
  marks = el('g'); svg.append(base, zoneT, zoneK, marks); host.append(svg);
  svg.addEventListener('pointerdown', down); svg.addEventListener('pointermove', move);
  svg.addEventListener('pointerup', up); svg.addEventListener('pointercancel', up);
  svg.addEventListener('wheel', (e) => { e.preventDefault(); zoomAt(e.deltaY > 0 ? 1.15 : 1 / 1.15, e.clientX, e.clientY); }, { passive: false });
  vb = null; fit(); draw();
}

// ---------- pogled: viewBox uvek iste razmere kao element, pa je 1 px = u mm ----------
function box() { const r = svg.getBoundingClientRect(); return { w: r.width, h: r.height, l: r.left, t: r.top }; }
function fit(keep = false) {
  if (!svg) return; const b = box(); if (b.w < 10 || b.h < 10) return;
  if (keep && vb) { const u = vb[2] / (svg._w || b.w), cx = vb[0] + vb[2] / 2, cy = vb[1] + vb[3] / 2; vb = [cx - b.w * u / 2, cy - b.h * u / 2, b.w * u, b.h * u]; }
  else { const [x, y, w, h] = E.vb, u = Math.max(w / b.w, h / b.h); vb = [x + w / 2 - b.w * u / 2, y + h / 2 - b.h * u / 2, b.w * u, b.h * u]; }
  svg._w = b.w; setVB();
}
function setVB() { if (svg && vb) svg.setAttribute('viewBox', vb.map((v) => v.toFixed(2)).join(' ')); }
function upx() { return vb[2] / box().w; }
function toPlan(cx, cy) { const b = box(), u = upx(); return [vb[0] + (cx - b.l) * u, vb[1] + (cy - b.t) * u]; }
function zoomAt(k, cx, cy) {
  if (!vb) return; const b = box(); if (cx === undefined) { cx = b.l + b.w / 2; cy = b.t + b.h / 2; }
  const u0 = upx(), uFit = Math.max(E.vb[2] / b.w, E.vb[3] / b.h), u = Math.min(Math.max(u0 * k, uFit / 15), uFit * 1.5);
  const [px, py] = toPlan(cx, cy); vb = [px - (cx - b.l) * u, py - (cy - b.t) * u, b.w * u, b.h * u]; setVB(); draw();
}

// ---------- provera mesta (ista pravila kao server, pa server samo potvrđuje) ----------
function rings(d) {                        // "M x yLx y…Z…" -> prstenovi [[x,y],…] sa okvirom (radi i kad plan nije prikazan)
  return (d || '').split('M').filter((r) => r.trim()).map((r) => {
    const pts = r.replace(/Z/g, '').split('L').map((q) => q.trim().split(/\s+/).map(Number));
    const xs = pts.map((q) => q[0]), ys = pts.map((q) => q[1]);
    return { pts, x0: Math.min(...xs), x1: Math.max(...xs), y0: Math.min(...ys), y1: Math.max(...ys) };
  });
}
function inZone(z, x, y) {                  // parno-neparno pravilo, isto kao fill-rule="evenodd"
  let c = false;
  for (const r of z._rings || []) {
    if (x < r.x0 || x > r.x1 || y < r.y0 || y > r.y1) continue;
    const P = r.pts;
    for (let i = 0, j = P.length - 1; i < P.length; j = i++) {
      if ((P[i][1] > y) !== (P[j][1] > y) && x < (P[j][0] - P[i][0]) * (y - P[i][1]) / (P[j][1] - P[i][1]) + P[i][0]) c = !c;
    }
  }
  return c;
}
function keyDist([kx, ky], x, y) {          // rastojanje od ivice ključaonice (glava + prorez na gore)
  const [h, s, l] = E.kh, yy = Math.min(Math.max(y, ky - l), ky);
  return Math.min(Math.hypot(x - kx, y - ky) - h, Math.hypot(x - kx, y - yy) - s);
}
function tubeOk(i) {
  const [x, y] = T[i]; if (!inZone(zoneT, x, y)) return false;
  if (T.some((q, j) => j !== i && Math.hypot(q[0] - x, q[1] - y) < 2 * R() + 3)) return false;
  return K.every((k) => keyDist(k, x, y) >= R() + 2.5);
}
function keyOk(i) {
  const [x, y] = K[i]; if (!inZone(zoneK, x, y)) return false;
  if (K.some((q, j) => j !== i && Math.hypot(q[0] - x, q[1] - y) < 2 * E.kh[KH] + 6)) return false;
  return T.every((t) => keyDist(K[i], t[0], t[1]) >= R() + 2.5);
}

// ---------- crtanje ----------
function draw() {
  if (!svg) return;
  zoneT.style.display = mode === 'tube' ? '' : 'none'; zoneK.style.display = mode === 'key' ? '' : 'none';
  marks.innerHTML = ''; let bad = 0;
  T.forEach(([x, y], i) => {
    const ok = tubeOk(i); bad += !ok; const g = el('g', { opacity: mode === 'tube' ? 1 : 0.55 });
    g.append(el('circle', { cx: x, cy: y, r: R(), fill: ok ? '#e5e7eb' : '#fca5a5', 'fill-opacity': 0.9, stroke: ok ? '#16a34a' : '#dc2626', 'stroke-width': 0.8 }),
      el('circle', { cx: x, cy: y, r: 1.7, fill: '#0b0b0d' }));
    marks.append(g);
  });
  const [h, s, l] = E.kh;
  K.forEach(([x, y], i) => {
    const ok = keyOk(i); bad += !ok; const c = ok ? '#facc15' : '#dc2626', g = el('g', { opacity: mode === 'key' ? 1 : 0.55 });
    g.append(el('line', { x1: x, y1: y, x2: x, y2: y - l, stroke: c, 'stroke-width': 2 * s + 1.2, 'stroke-linecap': 'round' }),
      el('circle', { cx: x, cy: y, r: h + 0.6, fill: c }),
      el('line', { x1: x, y1: y, x2: x, y2: y - l, stroke: '#0b0b0d', 'stroke-width': 2 * s, 'stroke-linecap': 'round' }),
      el('circle', { cx: x, cy: y, r: h, fill: '#0b0b0d' }));
    marks.append(g);
  });
  const what = mode === 'tube' ? 'odstojnik (šraf)' : 'ključaonicu';
  const zEmpty = !(mode === 'tube' ? E.tube_ok : E.key_ok);
  hint(`Odstojnika: ${T.length} · Ključaonica: ${K.length} · ${manual ? 'ručno' : 'automatski'}` +
    (bad ? ` · ${bad} na lošem mestu (crveno)` : '') +
    (zEmpty ? ` — na ovom natpisu nema mesta za ${what}` : ` — dodirni zeleno polje da dodaš ${what}`), !!bad || zEmpty);
}

// ---------- dodir / miš ----------
function hit(cx, cy) {
  const [x, y] = toPlan(cx, cy), tol = 14 * upx();
  if (mode === 'tube') { let bi = -1, bd = 1e9; T.forEach((p, i) => { const d = Math.hypot(p[0] - x, p[1] - y); if (d < bd) { bd = d; bi = i; } }); return bd <= Math.max(R() + 1, tol) ? bi : -1; }
  let bi = -1, bd = 1e9; K.forEach((p, i) => { const d = keyDist(p, x, y); if (d < bd) { bd = d; bi = i; } }); return bd <= Math.max(1, tol - E.kh[KH]) ? bi : -1;
}
function down(e) {
  svg.setPointerCapture(e.pointerId); ptrs.set(e.pointerId, [e.clientX, e.clientY]);
  if (ptrs.size === 2) {               // drugi prst: zum, prekida pomeranje
    if (drag) { const h = hist.pop(); if (h && drag.moved) { T = h.T; K = h.K; manual = h.manual; } }
    drag = null; pan = null; gesture = true;
    const [a, b] = [...ptrs.values()]; pinch = { d: Math.hypot(a[0] - b[0], a[1] - b[1]), m: [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2], vb: vb.slice() }; draw(); return;
  }
  if (ptrs.size > 2 || gesture) return;
  const i = hit(e.clientX, e.clientY), [x, y] = toPlan(e.clientX, e.clientY);
  if (i >= 0) { const arr = mode === 'tube' ? T : K; snap(); drag = { arr, i, sx: e.clientX, sy: e.clientY, ox: arr[i][0] - x, oy: arr[i][1] - y, moved: false }; }
  else pan = { sx: e.clientX, sy: e.clientY, vb: vb.slice(), x, y, moved: false };
}
function move(e) {
  if (!ptrs.has(e.pointerId)) return; ptrs.set(e.pointerId, [e.clientX, e.clientY]);
  if (pinch && ptrs.size === 2) {
    const [a, b] = [...ptrs.values()], d = Math.hypot(a[0] - b[0], a[1] - b[1]), m = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2], bx = box();
    const uFit = Math.max(E.vb[2] / bx.w, E.vb[3] / bx.h), u0 = pinch.vb[2] / bx.w, u = Math.min(Math.max(u0 * pinch.d / Math.max(d, 1), uFit / 15), uFit * 1.5);
    const px = pinch.vb[0] + (pinch.m[0] - bx.l) * u0, py = pinch.vb[1] + (pinch.m[1] - bx.t) * u0;
    vb = [px - (m[0] - bx.l) * u, py - (m[1] - bx.t) * u, bx.w * u, bx.h * u]; setVB(); return;
  }
  if (drag) {
    if (Math.hypot(e.clientX - drag.sx, e.clientY - drag.sy) > 6) drag.moved = true;
    if (drag.moved) { const [x, y] = toPlan(e.clientX, e.clientY); drag.arr[drag.i] = [x + drag.ox, y + drag.oy]; manual = true; draw(); }
  } else if (pan) {
    const dx = e.clientX - pan.sx, dy = e.clientY - pan.sy; if (Math.hypot(dx, dy) > 6) pan.moved = true;
    if (pan.moved) { const u = pan.vb[2] / box().w; vb = [pan.vb[0] - dx * u, pan.vb[1] - dy * u, pan.vb[2], pan.vb[3]]; setVB(); }
  }
}
function up(e) {
  ptrs.delete(e.pointerId);
  if (gesture) { if (!ptrs.size) { gesture = false; pinch = null; } return; }
  if (drag) {
    if (!drag.moved) { drag.arr.splice(drag.i, 1); manual = true; }       // dodir na postojeći = skloni
    const bad = drag.moved && !(mode === 'tube' ? tubeOk(drag.i) : keyOk(drag.i));
    drag = null; draw(); if (bad) hint('Ovo mesto ne valja (crveno): pomeri ga u zeleno polje ili ga skloni dodirom.', true); return;
  }
  if (pan && !pan.moved) {             // dodir na prazno = dodaj
    const { x, y } = pan, arr = mode === 'tube' ? T : K, z = mode === 'tube' ? zoneT : zoneK;
    if (!inZone(z, x, y)) hint(mode === 'tube' ? 'Odstojnik može samo u zeleno polje (crni deo, dalje od svetlih delova i USB-C kutije).' : 'Ključaonica može samo u zeleno polje.', true);
    else { snap(); arr.push([x, y]); manual = true; draw(); }
  }
  pan = null;
}
