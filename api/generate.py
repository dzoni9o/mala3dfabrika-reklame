"""POST /api/generate  {image: dataURL/base64, params: {...}}  ->  JSON sa STL zip-om (base64), planom (SVG) i statistikom."""
import base64, json, os, subprocess, sys, tempfile
from http.server import BaseHTTPRequestHandler

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, 'core', 'sign_v3.py')
LIMITS = {'max': (60, 250), 'strip': (4, 20), 'hole': (6, 20), 'depth': (14, 40), 'entry_pos': (0.1, 0.9), 'wall': (0.8, 3.0), 'ring_wall': (0.6, 2.0), 'pocket_wall': (1.0, 3.0), 'face': (1.0, 3.0), 'back': (1.2, 4.0), 'backer_margin': (4.0, 30.0)}


def clamp(v, lo, hi, default):
    try: return min(max(float(v), lo), hi)
    except Exception: return default


class handler(BaseHTTPRequestHandler):
    def _send(self, code, obj):
        raw = json.dumps(obj).encode()
        self.send_response(code); self.send_header('Content-Type', 'application/json'); self.send_header('Content-Length', str(len(raw))); self.end_headers(); self.wfile.write(raw)

    def do_POST(self):
        try:
            n = int(self.headers.get('content-length', 0))
            if n <= 0 or n > 4_000_000: return self._send(413, {'error': 'slika je prevelika (najviše 4 MB)'})
            body = json.loads(self.rfile.read(n)); p = body.get('params', {})
            img = base64.b64decode(body['image'].split(',')[-1])
            side = p.get('entry_side', 'left'); side = side if side in ('left', 'right', 'bottom') else 'left'
            with tempfile.TemporaryDirectory() as d:
                src = os.path.join(d, 'in.png'); mpath = os.path.join(d, 'mask.png'); out = os.path.join(d, 'out'); open(src, 'wb').write(img)
                cmd = [sys.executable, SCRIPT, src, out,
                       '--max', str(clamp(p.get('max'), *LIMITS['max'], 230)), '--strip', str(clamp(p.get('strip'), *LIMITS['strip'], 10)),
                       '--hole', str(clamp(p.get('hole'), *LIMITS['hole'], 12.1)), '--depth', str(clamp(p.get('depth'), *LIMITS['depth'], 20)),
                       '--entry-side', side, '--lit-mode', (p.get('lit_mode') if p.get('lit_mode') in ('auto', 'bright', 'color', 'dark', 'features') else 'auto'), '--entry-pos', str(clamp(p.get('entry_pos'), *LIMITS['entry_pos'], 0.5)),
                       '--wall', str(clamp(p.get('wall'), *LIMITS['wall'], 1.2)), '--ring-wall', str(clamp(p.get('ring_wall'), *LIMITS['ring_wall'], 0.8)), '--pocket-wall', str(clamp(p.get('pocket_wall'), *LIMITS['pocket_wall'], 1.2)),
                       '--face', str(clamp(p.get('face'), *LIMITS['face'], 1.6)), '--back', str(clamp(p.get('back'), *LIMITS['back'], 2.0)),
                       '--backer', p.get('backer') if p.get('backer') in ('auto', 'none', 'contour', 'rect') else 'auto', '--backer-margin', str(clamp(p.get('backer_margin'), *LIMITS['backer_margin'], 12.0))]
                env = dict(os.environ, PYTHONPATH=os.pathsep.join(q for q in sys.path if q))
                lay = body.get('layout') if isinstance(body.get('layout'), dict) else {}
                for key, flag in (('tubes', '--tubes'), ('keys', '--keys')):   # ručni raspored sa Plana ploče, u mm
                    v = lay.get(key)
                    if isinstance(v, list):
                        try: cmd += [flag, json.dumps([[round(float(x), 2), round(float(y), 2)] for x, y in v[:40]])]
                        except (TypeError, ValueError): pass
                if body.get('mask'):
                    open(mpath, 'wb').write(base64.b64decode(body['mask'].split(',')[-1])); cmd += ['--lit-mask', mpath]
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=55, env=env)
                if r.returncode != 0:
                    last = ((r.stderr or r.stdout).strip().splitlines() or ['greška'])[-1][-300:]
                    friendly = last if not any(k in last for k in ('Error', 'Exception', 'Traceback')) else 'Ovu sliku generator nije mogao da obradi (%s). Probaj drugi režim „Šta svetli“ ili drugu sliku.' % last
                    return self._send(422, {'error': friendly})
                res = json.load(open(out + '/result.json'))
                self._send(200, {'ok': res['ok'], 'stats': res['stats'], 'warnings': res.get('warnings', []),
                                 'plan_svg': open(out + '/plan.svg').read(), 'edit': json.load(open(out + '/edit.json')), 'parts': json.load(open(out + '/parts.json')),
                                 'zip': base64.b64encode(open(out + '/Beboteka_STL.zip', 'rb').read()).decode()})
        except Exception as e:  # noqa: BLE001
            self._send(500, {'error': 'greška: %s' % e})
