"""Mappa del mondo della pagina About: i posti in cui ho fotografato.

Da dove vengono i luoghi:
  - places/foto_geo.sqlite (lo crea places/foto_geo.py dalla libreria Foto): resta solo sul Mac, non va su GitHub;
  - le coordinate GPS delle foto degli album.
Privacy: le coordinate esatte non finiscono mai nella pagina. Ogni luogo viene prima arrotondato al centro della sua
cella di una griglia di GRID_KM km e le date non si usano. Il risultato va in about/places.json, pubblicato: se il
database non c'è (per esempio su un altro computer), la build usa quello.

Disegno, nello stesso stile della mappa del percorso degli album: le coste come linee bianche sottili, e un punto
bianco pieno per ogni posto. Dove i luoghi sono fitti diventano un punto solo (entro GROUP unità del disegno), posato
su un luogo vero del gruppo, mai in mare. Due punti non si toccano mai (tra due punti resta almeno mezzo raggio, GAP): se sono troppo vicini, resta
quello con il nome o il più fotografato, e vale sia per i punti del computer sia per quelli, più grandi, del telefono. Alcuni punti hanno il nome, scritto in about/place-names.json: lì si
correggono i nomi e si sceglie quali mostrare ("show"). I punti nuovi si aggiungono da soli al file, con un nome
proposto in automatico (città importante più vicina, altrimenti la regione: servono i pacchetti reverse_geocoder e
geonamescache, altrimenti il nome resta da scrivere). I nomi si dispongono da soli senza sovrapporsi.
All'inizio è tutto nero: un'onda invisibile parte da Roma (ORIGIN) e scopre la mappa.
La mappa mostra solo l'area dei luoghi, che stanno sempre nella parte nitida (fuori dalle sfumature dei bordi):
aggiungendo luoghi si allarga da sola.
La terra viene da common/world.json (Natural Earth 1:50m, pubblico dominio, semplificata), in proiezione Natural Earth."""
import hashlib, io, json, math, os, sqlite3
from html import escape
from PIL import Image, ImageChops, ImageDraw

GRID_KM = 10                      # arrotondamento dei luoghi (privacy)
DLAT = GRID_KM / 111.32
W = 1600                          # larghezza del disegno (unità SVG)
PAD_DEG = 4                       # aria attorno ai luoghi più estremi, in gradi
CLEAR = 0.75                      # i luoghi estremi stanno dove la sfumatura dei bordi è già oltre il 75% (quasi nitida)
EDGE_X, EDGE_Y = 0.16, 0.3          # quanto sfumano i bordi (frazione di larghezza e di altezza)
SIZES = (800, 1200, 1600, 2000, 2400, 2880, 3200)   # larghezze dell'immagine della mappa, in pixel (le più comuni degli schermi)
COAST = (236, 231, 223)           # colore delle coste (--ink di style.css)
COAST_SIMPLE = 0.7                # semplificazione delle coste (unità del disegno, largo W)
GAP = 0.5                         # vuoto minimo tra due punti, in raggi del punto
DOT = 1.9                         # raggio dei punti su schermi larghi (unità del disegno; a 1440 px ~1.7 px)
DOT_PHONE = 0.65                  # raggio dei punti sul telefono, in px (mappa larga ~390 px)
GROUP = (2 + GAP) * DOT           # luoghi più vicini di così (unità del disegno, largo W) diventano un punto solo
LABELS = 16                       # quanti punti hanno il nome, di partenza (i più fotografati); poi decide place-names.json
NAMES = 'about/place-names.json'
ORIGIN = (12.4964, 41.9028)       # Roma (lon, lat): da qui parte l'onda che scopre la mappa


def project(lon, lat):
    """Proiezione Natural Earth I (Šavrič et al.), in radianti."""
    l, p = math.radians(lon), math.radians(lat)
    p2 = p * p; p4 = p2 * p2
    x = l * (0.870700 - 0.131979 * p2 - 0.013791 * p4 + 0.003971 * p4 * p4 * p2 - 0.001529 * p4 * p4 * p4)
    y = p * (1.007226 + 0.015085 * p2 - 0.044475 * p4 * p2 + 0.028874 * p4 * p4 - 0.005916 * p4 * p4 * p2)
    return x, y


def cell(lat, lon):
    """Centro della cella di griglia (circa GRID_KM × GRID_KM km) che contiene il punto."""
    i = math.floor(lat / DLAT)
    clat = (i + 0.5) * DLAT
    dlon = DLAT / max(math.cos(math.radians(clat)), 0.05)
    j = math.floor(lon / dlon)
    return round(clat, 3), round((j + 0.5) * dlon, 3)


def load_places(root, db_rel, out_rel, extra=()):
    """Luoghi da disegnare: [(lat, lon)], già arrotondati. Aggiorna about/places.json."""
    db, out = os.path.join(root, db_rel), os.path.join(root, out_rel)
    if os.path.exists(db):
        con = sqlite3.connect(f'file:{db}?mode=ro', uri=True)
        rows = con.execute('SELECT lat, lon FROM luoghi WHERE rimossa = 0').fetchall()
        con.close()
        pts = [(la, lo) for la, lo in rows if la is not None and lo is not None and not (la == 0 and lo == 0)]
        cells = sorted({cell(la, lo) for la, lo in pts + list(extra)})
        txt = json.dumps({'grid_km': GRID_KM, 'places': [list(c) for c in cells]}, separators=(',', ':'))
        os.makedirs(os.path.dirname(out), exist_ok=True)
        if not os.path.exists(out) or open(out).read() != txt:
            open(out, 'w').write(txt)
        return cells
    if os.path.exists(out):
        data = json.load(open(out))
        return sorted({tuple(c) for c in data['places']} | {cell(la, lo) for la, lo in extra})
    return sorted({cell(la, lo) for la, lo in extra})


def _rdp(p, e):
    """Semplifica una linea (Ramer-Douglas-Peucker): toglie i punti che si discostano meno di e."""
    if len(p) < 3:
        return p
    (ax, ay), (bx, by) = p[0], p[-1]
    L = math.hypot(bx - ax, by - ay) or 1e-9
    i, dm = 0, 0
    for j in range(1, len(p) - 1):
        d = abs((by - ay) * (p[j][0] - ax) - (bx - ax) * (p[j][1] - ay)) / L
        if d > dm:
            i, dm = j, d
    return [p[0], p[-1]] if dm < e else _rdp(p[:i + 1], e)[:-1] + _rdp(p[i:], e)


def _simplify_ring(q, e):
    """Anello chiuso: si spezza nel punto più lontano dal primo, altrimenti la semplificazione lo annullerebbe."""
    m = max(range(len(q)), key=lambda i: (q[i][0] - q[0][0]) ** 2 + (q[i][1] - q[0][1]) ** 2)
    return _rdp(q[:m + 1], e)[:-1] + _rdp(q[m:] + [q[0]], e)[:-1]


def photo_counts(root, db_rel):
    """Quante foto per cella (solo dal database sul Mac; non viene pubblicato): serve a scegliere i nomi da mostrare."""
    db = os.path.join(root, db_rel)
    if not os.path.exists(db):
        return {}
    con = sqlite3.connect(f'file:{db}?mode=ro', uri=True)
    rows = con.execute('SELECT lat, lon FROM luoghi WHERE rimossa = 0').fetchall()
    con.close()
    out = {}
    for la, lo in rows:
        if la is not None and lo is not None and not (la == 0 and lo == 0):
            c = cell(la, lo)
            out[c] = out.get(c, 0) + 1
    return out


def _groups(pts, weight):
    """Luoghi vicini -> un punto solo. pts: [((x, y), (lat, lon))]. Si parte dalle zone più fitte; il punto del gruppo
    è il luogo più vicino al suo baricentro (così sta sempre su un posto vero, mai in mare)."""
    r2 = GROUP * GROUP
    near = lambda p, q: (p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 < r2
    dens = {i: sum(weight(t[1]) for t in pts if near(t[0], p[0])) for i, p in enumerate(pts)}
    left = sorted(range(len(pts)), key=lambda i: (-dens[i], pts[i][1]))
    out = []
    while left:
        c = pts[left[0]][0]
        mem = [i for i in left if near(pts[i][0], c)]
        left = [i for i in left if i not in mem]
        w = sum(weight(pts[i][1]) for i in mem)
        cx = sum(pts[i][0][0] * weight(pts[i][1]) for i in mem) / w
        cy = sum(pts[i][0][1] * weight(pts[i][1]) for i in mem) / w
        rep = min(mem, key=lambda i: ((pts[i][0][0] - cx) ** 2 + (pts[i][0][1] - cy) ** 2, pts[i][1]))
        out.append({'xy': pts[rep][0], 'll': pts[rep][1], 'w': w})
    return out


def _auto_names(lls):
    """Nome proposto per ogni punto: la città importante più vicina, altrimenti la regione (pacchetti facoltativi)."""
    try:
        import reverse_geocoder, geonamescache
    except ImportError:
        print('  per proporre i nomi dei luoghi: pip3 install reverse_geocoder geonamescache (oppure scrivili a mano in ' + NAMES + ')')
        return [''] * len(lls)
    regions = reverse_geocoder.search(lls, verbose=False)
    cities = list(geonamescache.GeonamesCache().get_cities().values())
    def km(a, b):
        la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
        return 6371 * 2 * math.asin(math.sqrt(math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2))
    out = []
    for (la, lo), reg in zip(lls, regions):
        near = [(c, km((la, lo), (c['latitude'], c['longitude']))) for c in cities
                if abs(c['latitude'] - la) < 1 and abs(c['longitude'] - lo) < 1.5]
        big = [(c, d) for c, d in near if d < 60 and c['population'] >= 300000]
        town = [(c, d) for c, d in near if d < 25 and c['population'] >= 50000]
        pick = big or town
        out.append(max(pick, key=lambda cd: cd[0]['population'] / (1 + cd[1] / 30))[0]['name'] if pick else reg['admin1'])
    return out


def _read_names(root):
    path = os.path.join(root, NAMES)
    return json.load(open(path, encoding='utf-8'))['places'] if os.path.exists(path) else None


def _write_names(root, entries):
    path = os.path.join(root, NAMES)
    txt = json.dumps({'_note': 'Punti della mappa del mondo. Quelli con "show": true sono fissi: stanno in lat/lon, mostrano '
                               '"name" e raccolgono i luoghi attorno. Gli altri si formano da soli dove ci sono luoghi '
                               '(arrotondati a 10 km), senza nome: per mostrarne uno metti "show": true e scrivi il nome. '
                               'Un nome fisso si può aggiungere a mano: nome, latitudine e longitudine del posto.',
                      'places': sorted(entries, key=lambda e: (not e['show'], e['name']))}, ensure_ascii=False, indent=1)
    if not os.path.exists(path) or open(path, encoding='utf-8').read() != txt:
        open(path, 'w', encoding='utf-8').write(txt)

def _labels(dots, names, fs, ls, bounds, r, near_only=False):
    """Nomi attorno ai punti: per ognuno si provano sedici posizioni e si sceglie quella che non tocca altri nomi
    né altri punti né il bordo; se non c'è posto, quel nome non si mostra."""
    ov = lambda a, b: max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
    boxes, out = [], []
    for i, name in names:
        w, h = len(name) * fs * .56 + len(name) * ls, fs * 1.1      # nomi in maiuscolo e minuscolo
        nx, ny = dots[i]
        best = None
        for g in ((r + fs * .55,) if near_only else (r + fs * .55, (r + fs * .55) * 2)):
            for pref, (x, y) in enumerate([(nx + g, ny - h / 2), (nx - g - w, ny - h / 2), (nx - w / 2, ny - g - h), (nx - w / 2, ny + g),
                                           (nx + g * .7, ny - g * .7 - h), (nx + g * .7, ny + g * .7), (nx - g * .7 - w, ny - g * .7 - h), (nx - g * .7 - w, ny + g * .7)]):
                b = (x - fs * .2, y - fs * .1, x + w + fs * .2, y + h + fs * .1)
                sc = pref * 2 + sum(ov(b, o) for o in boxes) * 50
                sc += sum(ov(b, (dx - r - 2, dy - r - 2, dx + r + 2, dy + r + 2)) for j, (dx, dy) in enumerate(dots) if j != i) * 50
                if b[0] < bounds[0] or b[2] > bounds[2] or b[1] < bounds[1] or b[3] > bounds[3]:
                    sc += 1e6
                if best is None or sc < best[0]:
                    best = (sc, x, y, b)
        if best[0] > 40:             # niente posto libero: il nome non si mostra
            continue
        boxes.append(best[3])
        out.append(f'<text x="{best[1]:.1f}" y="{best[2] + fs * .85:.1f}" font-size="{fs:.1f}" letter-spacing="{ls:.2f}">{escape(name)}</text>')
    return ''.join(out)


def svg(root, places, label='', up='', counts=None):
    """La mappa: coste in un'immagine PNG già pronta, punti e nomi in un disegno SVG sopra (testo nitido)."""
    rings = json.load(open(os.path.join(root, 'common', 'world.json')))['rings']
    # area da mostrare: i luoghi, con un po' d'aria, devono stare nella parte nitida della mappa, cioè fuori dalle
    # fasce sfumate dei bordi (EDGE_X, EDGE_Y); la mappa si allarga quanto serve attorno a loro
    ps = [project(lo, la) for la, lo in places]
    pad = math.radians(PAD_DEG)
    ix0, ix1 = min(p[0] for p in ps) - pad, max(p[0] for p in ps) + pad
    iy0, iy1 = min(p[1] for p in ps) - pad, max(p[1] for p in ps) + pad
    tw = (ix1 - ix0) / (1 - 2 * EDGE_X * CLEAR)
    th = (iy1 - iy0) / (1 - 2 * EDGE_Y * CLEAR)
    X0, X1 = (ix0 + ix1 - tw) / 2, (ix0 + ix1 + tw) / 2
    Y0, Y1 = (iy0 + iy1 - th) / 2, (iy0 + iy1 + th) / 2
    k = W / (X1 - X0)
    H = (Y1 - Y0) * k
    pt = lambda lo, la: (lambda x, y: ((x - X0) * k, (Y1 - y) * k))(*project(lo, la))
    polys = [q for q in ([pt(r[i], r[i + 1]) for i in range(0, len(r), 2)] for r in rings)
             if max(p[0] for p in q) >= 0 and min(p[0] for p in q) <= W and max(p[1] for p in q) >= 0 and min(p[1] for p in q) <= H]
    polys = [q for q in (_simplify_ring(q, COAST_SIMPLE) for q in polys) if len(q) > 2]       # coste un po' semplificate

    # punti. Prima quelli fissi con un nome (about/place-names.json, "show": true): ognuno raccoglie i luoghi entro
    # GROUP unità; poi i luoghi rimasti, dove sono fitti, diventano un punto solo, senza nome
    counts = counts or {}
    pts = [(pt(lo, la), (la, lo)) for la, lo in places]
    d2 = lambda p, q: (p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2
    old = _read_names(root)
    fresh = old is None
    old = old or []
    pinned = [dict(e, xy=pt(e['lon'], e['lat'])) for e in old if e.get('show') and e.get('name')]
    owner = {}
    for i, (p, _) in enumerate(pts):
        best = min(range(len(pinned)), key=lambda j: d2(p, pinned[j]['xy']), default=None)
        if best is not None and d2(p, pinned[best]['xy']) < GROUP * GROUP:
            owner[i] = best
    used = sorted(set(owner.values()))
    for j in range(len(pinned)):
        if j not in used:
            print(f'  mappa del mondo: "{pinned[j]["name"]}" non ha luoghi vicini, non si mostra')
    rest = [t for i, t in enumerate(pts) if i not in owner]
    groups = _groups(rest, lambda ll: counts.get(ll, 1))
    weight = lambda cells: sum(counts.get(c, 1) for c in cells)
    for g in groups:
        g['cells'] = [ll for p, ll in rest if d2(p, g['xy']) < GROUP * GROUP]
    # i punti senza nome ritrovano la loro voce nel file se restano nella stessa zona (entro ~50 km)
    autos = [e for e in old if not (e.get('show') and e.get('name'))]
    entries = [{k: e[k] for k in ('lat', 'lon', 'name', 'show')} for e in pinned]
    new = []
    for g in groups:
        la, lo = g['ll']
        prev = min(autos, key=lambda e: (e['lat'] - la) ** 2 + (e['lon'] - lo) ** 2, default=None)
        if prev and (prev['lat'] - la) ** 2 + (prev['lon'] - lo) ** 2 < 0.5 ** 2:
            entries.append({'lat': la, 'lon': lo, 'name': prev['name'], 'show': False})
        else:
            entries.append({'lat': la, 'lon': lo, 'name': '', 'show': False}); new.append(len(entries) - 1)
    if new:
        for j, n in zip(new, _auto_names([(entries[j]['lat'], entries[j]['lon']) for j in new])):
            entries[j]['name'] = n
        if fresh:                    # file nuovo: si mostrano i nomi dei punti più fotografati (diventano fissi)
            top = sorted(range(len(groups)), key=lambda i: -weight(groups[i]['cells']))[:LABELS]
            seen = set()
            for i in top:
                e = entries[len(pinned) + i]
                if e['name'] and e['name'] not in seen:
                    e['show'] = True; seen.add(e['name'])
        print(f'  mappa del mondo: {len(new)} punti nuovi in {NAMES}')
    _write_names(root, entries)
    dots = [pinned[j]['xy'] for j in used] + [g['xy'] for g in groups]
    shown = sorted(((k, pinned[j]['name']) for k, j in enumerate(used)),
                   key=lambda t: -weight([pts[i][1] for i, o in owner.items() if o == used[t[0]]]))   # i più fotografati per primi
    clear = (W * EDGE_X * .25, H * EDGE_Y * .35, W * (1 - EDGE_X * .25), H * (1 - EDGE_Y * .35))   # i nomi non vanno nelle sfumature
    # due punti non si toccano mai: tra due punti resta sempre almeno GAP volte il raggio di vuoto (punti tangenti, così
    # piccoli, sembrano uno solo). Per ogni grandezza dei punti (computer e telefono) si tengono prima quelli con il
    # nome, poi i più fotografati; un punto troppo vicino a uno già tenuto non si disegna
    heavy = [weight([pts[i][1] for i, o in owner.items() if o == j]) for j in used] + [weight(g['cells']) for g in groups]
    order = list(range(len(used))) + sorted(range(len(used), len(dots)), key=lambda i: -heavy[i])

    def layer(cls, r, names, fs, ls, near_only=False):
        keep = []
        for i in order:
            if all(d2(dots[i], dots[j]) >= ((2 + GAP) * r) ** 2 - 1e-6 for j in keep):
                keep.append(i)
            elif i < len(used):
                print(f'  mappa del mondo ({cls}): "{pinned[used[i]]["name"]}" tocca un altro punto con il nome, non si mostra')
        keep.sort()
        ds = [dots[i] for i in keep]
        nm = [(keep.index(k), n) for k, n in names if k in keep]
        cs = ''.join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.2f}"/>' for x, y in ds)
        return (f'<svg class="{cls}" viewBox="0 0 {W} {H:.0f}" aria-hidden="true">{cs}'
                f'{_labels(ds, nm, fs, ls, clear, r, near_only=near_only)}</svg>')
    # schermi larghi (a 1440 px un'unità vale 0.9 px): punti da ~3.4 px, nomi a ~10 px
    wide = layer('wm-d', DOT, shown, 11, .2)
    # telefono (mappa larga ~390 px, un'unità vale ~0.24 px): punti piccoli, nomi più grandi nel disegno, meno nomi e
    # solo vicini al loro punto
    s = 390 / W
    mob = layer('wm-m', DOT_PHONE / s, shown[:6], 8 / s, .1 / s, near_only=True)
    # comparsa: dal nero, un'onda parte da Roma (dove sono nato) e scopre la mappa allargandosi. Il disegno resta
    # fermo; sopra c'è un velo nero con un buco morbido centrato su Roma, e si anima solo l'ingrandimento del velo
    # (style.css). --rx e --ry dicono dove sta Roma nel disegno
    rx, ry = pt(*ORIGIN)

    # le coste sono un'immagine PNG già pronta, in più larghezze (SIZES), ognuna alla sua grandezza vera: il browser
    # sceglie quella adatta allo schermo. Linee sottili (circa mezzo pixel), bordi della mappa sfumati nel nero
    def ramp(n, edge):                                 # bordi sfumati nel nero della pagina (curva "smoothstep")
        out = []
        for i in range(n):
            t = min(1.0, min(i, n - 1 - i) / max(1, (n - 1) * edge))
            out.append(round(255 * t * t * (3 - 2 * t)))
        return out
    SS = 4                                             # sovracampionamento: linee morbide e sottili
    files, data_all = [], b''
    for wpx in SIZES:
        sc = wpx / W
        hpx = round(H * sc)
        big = Image.new('RGB', (wpx * SS, hpx * SS), '#000')
        dr = ImageDraw.Draw(big)
        f = sc * SS
        for q in polys:
            dr.line([(x * f, y * f) for x, y in q] + [(q[0][0] * f, q[0][1] * f)], fill=COAST, width=2, joint='curve')
        pic = big.resize((wpx, hpx), Image.LANCZOS)
        mx = Image.new('L', (wpx, 1)); mx.putdata(ramp(wpx, EDGE_X)); mx = mx.resize(pic.size, Image.NEAREST)
        my = Image.new('L', (1, hpx)); my.putdata(ramp(hpx, EDGE_Y)); my = my.resize(pic.size, Image.NEAREST)
        pic = Image.composite(pic, Image.new('RGB', pic.size, '#000'), ImageChops.multiply(mx, my)).convert('L')
        buf = io.BytesIO(); pic.save(buf, 'PNG', optimize=True); data = buf.getvalue()
        out = os.path.join(root, 'about', f'world-{wpx}.png')
        if not os.path.exists(out) or open(out, 'rb').read() != data:
            open(out, 'wb').write(data)
        files.append((wpx, f'about/world-{wpx}.png')); data_all += data
    ver = hashlib.md5(data_all).hexdigest()[:8]
    srcset = ', '.join(f'{up}{f}?v={ver} {w}w' for w, f in files)
    return (f'<div class="world-inner" style="--ar:{W / H:.4f};--rx:{rx / W * 100:.2f}%;--ry:{ry / H * 100:.2f}%">'
            f'<img class="world-svg" src="{up}{files[-1][1]}?v={ver}" srcset="{srcset}" sizes="(max-width: 1800px) 100vw, 1800px" '
            f'width="{W}" height="{H:.0f}" alt="{label}" '
            f'loading="lazy" decoding="async">{wide}{mob}'
            f'<span class="world-veil" aria-hidden="true"></span></div>')
