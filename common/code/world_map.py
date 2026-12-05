"""Mappa del mondo della home: i posti in cui ho fotografato, su una mappa a puntini.

Da dove vengono i luoghi:
  - places/foto_geo.sqlite (lo crea places/foto_geo.py dalla libreria Foto): resta solo sul Mac, non va su GitHub;
  - le coordinate GPS delle foto degli album.
Privacy: le coordinate esatte non finiscono mai nella pagina. Ogni luogo viene prima arrotondato al centro della sua
cella di una griglia di GRID_KM km (non si vede: i puntini sono molto più radi) e le date non si usano.
Il risultato va in home/places.json, l'unico file pubblicato: se il database non c'è (per esempio su un altro
computer), la build usa quello.

Disegno: la terra è fatta di puntini grigi su una griglia regolare (righe sfalsate, un puntino ogni DOT_KM km circa).
Si accendono in ocra i puntini entro LIT_KM km da un luogo. All'inizio è tutto nero: un'onda invisibile parte da Roma (ORIGIN) e scopre la mappa; ogni luogo accende comunque almeno il puntino della
griglia più vicino, anche dove la terra è troppo stretta per avere puntini suoi (isole piccole, coste frastagliate).
La mappa mostra solo l'area dei luoghi, che stanno sempre nella parte nitida (fuori dalle sfumature dei bordi):
aggiungendo luoghi si allarga da sola.
La terra viene da common/world.json (Natural Earth 1:50m, pubblico dominio, semplificata), in proiezione Natural Earth."""
import hashlib, io, json, math, os, sqlite3
from PIL import Image, ImageChops, ImageDraw

GRID_KM = 10                      # arrotondamento dei luoghi (privacy)
DOT_KM = 85                       # distanza tra i puntini della griglia
LIT_KM = 80                       # un puntino si accende se c'è un luogo entro questa distanza
DLAT = GRID_KM / 111.32
W = 1600                          # larghezza del disegno (unità SVG)
PAD_DEG = 4                       # aria attorno ai luoghi più estremi, in gradi
CLEAR = 0.75                      # i luoghi estremi stanno dove la sfumatura dei bordi è già oltre il 75% (quasi nitida)
EDGE_X, EDGE_Y = 0.16, 0.3          # quanto sfumano i bordi (frazione di larghezza e di altezza)
SIZES = (800, 1200, 1600, 2000, 2400, 2880, 3200)   # larghezze dell'immagine della mappa, in pixel (le più comuni degli schermi)
GREY, ACCENT = '#3a3632', '#c6a473'   # colori dei puntini (gli stessi di style.css: --accent)
ORIGIN = (12.4964, 41.9028)       # Roma (lon, lat): da qui parte l'animazione dei puntini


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
    """Luoghi da disegnare: [(lat, lon)], già arrotondati. Aggiorna home/places.json."""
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


def _inside(x, y, poly):
    """Il punto è dentro il poligono (lista di (x, y))?"""
    c, j = False, len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]; xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            c = not c
        j = i
    return c


def svg(root, places, label='', up=''):
    """La mappa (un solo disegno: su telefono è più alta e si scorre di lato, vedi style.css)."""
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
    km = k / 6371 * 0.95                 # unità del disegno per km (circa, alle latitudini dei luoghi)

    # terra in unità del disegno, solo gli anelli che toccano l'area mostrata
    polys = [q for q in ([pt(r[i], r[i + 1]) for i in range(0, len(r), 2)] for r in rings)
             if max(p[0] for p in q) >= 0 and min(p[0] for p in q) <= W and max(p[1] for p in q) >= 0 and min(p[1] for p in q) <= H]
    pboxes = [(min(p[0] for p in q), max(p[0] for p in q), min(p[1] for p in q), max(p[1] for p in q)) for q in polys]
    on_land = lambda x, y: any(b[0] <= x <= b[1] and b[2] <= y <= b[3] and _inside(x, y, q) for b, q in zip(pboxes, polys))

    # griglia di puntini a righe sfalsate
    step = DOT_KM * km
    dy = step * math.sqrt(3) / 2
    node = lambda i, j: (j * step + (i % 2) * step / 2, i * dy)
    grid = [(i, j) for i in range(int(H / dy) + 1) for j in range(int(W / step) + 1)]
    land = {g for g in grid if on_land(*node(*g))}
    P = [pt(lo, la) for la, lo in places]
    lit, rl = set(), (LIT_KM * km) ** 2
    for x, y in P:
        near = [g for g in land if (node(*g)[0] - x) ** 2 + (node(*g)[1] - y) ** 2 < rl]
        if near:
            lit.update(near)
        else:                            # terra troppo stretta per la griglia: si accende il puntino più vicino
            i = round(y / dy)
            j = round((x - (i % 2) * step / 2) / step)
            lit.add(min(((a, b) for a in (i - 1, i, i + 1) for b in (j - 1, j, j + 1)),
                        key=lambda g: (node(*g)[0] - x) ** 2 + (node(*g)[1] - y) ** 2))
    # comparsa: dal nero, un'onda parte da Roma (dove sono nato) e scopre la mappa allargandosi. Il disegno resta
    # fermo; sopra c'è un velo nero con un buco morbido centrato su Roma, e si anima solo l'ingrandimento del velo
    # (style.css): il browser lo fa con la scheda grafica, senza ridisegnare la mappa, e l'onda è fluida.
    # --rx e --ry dicono dove sta Roma nel disegno
    rx, ry = pt(*ORIGIN)

    # il disegno è un'immagine PNG già pronta (home/world.png), generata qui con Pillow a doppia risoluzione.
    # Un'immagine normale il browser la prepara in parallelo (un SVG con migliaia di puntini Safari lo disegnerebbe
    # nello stesso filo delle animazioni, bloccandole) e scorrendo resta ferma, senza puntini che "vibrano".
    # La mappa si disegna in più larghezze (SIZES), ognuna alla sua grandezza vera: il browser sceglie quella adatta
    # allo schermo e la mostra quasi pixel per pixel. Rimpicciolire una sola immagine grande creerebbe righe e
    # tremolii sulla griglia di puntini (puntini più piccoli di un pixel non si possono ridurre bene).
    def ramp(n, edge):                                 # bordi sfumati nel nero della pagina (curva "smoothstep")
        out = []
        for i in range(n):
            t = min(1.0, min(i, n - 1 - i) / max(1, (n - 1) * edge))
            out.append(round(255 * t * t * (3 - 2 * t)))
        return out
    SS = 3                                             # sovracampionamento: puntini dai bordi morbidi
    files, data_all = [], b''
    for wpx in SIZES:
        sc = wpx / W
        hpx = round(H * sc)
        big = Image.new('RGB', (wpx * SS, hpx * SS), '#000')
        dr = ImageDraw.Draw(big)
        f = sc * SS
        for g, col, rad in [(g, GREY, step * 0.25) for g in sorted(land - lit)] + [(g, ACCENT, step * 0.3) for g in sorted(lit)]:
            x, y = node(*g)
            dr.ellipse([(x - rad) * f, (y - rad) * f, (x + rad) * f, (y + rad) * f], fill=col)
        pic = big.resize((wpx, hpx), Image.LANCZOS)
        mx = Image.new('L', (wpx, 1)); mx.putdata(ramp(wpx, EDGE_X)); mx = mx.resize(pic.size, Image.NEAREST)
        my = Image.new('L', (1, hpx)); my.putdata(ramp(hpx, EDGE_Y)); my = my.resize(pic.size, Image.NEAREST)
        pic = Image.composite(pic, Image.new('RGB', pic.size, '#000'), ImageChops.multiply(mx, my))
        # 64 colori bastano (grigi, ocra e le loro sfumature): il file pesa meno della metà, a occhio identico
        pic = pic.quantize(colors=64, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
        buf = io.BytesIO(); pic.save(buf, 'PNG', optimize=True); data = buf.getvalue()
        out = os.path.join(root, 'home', f'world-{wpx}.png')
        if not os.path.exists(out) or open(out, 'rb').read() != data:
            open(out, 'wb').write(data)
        files.append((wpx, f'home/world-{wpx}.png')); data_all += data
    for old in ('world.svg', 'world.png'):              # versioni precedenti, non servono più
        if os.path.exists(os.path.join(root, 'home', old)):
            try: os.remove(os.path.join(root, 'home', old))
            except OSError: pass
    ver = hashlib.md5(data_all).hexdigest()[:8]
    srcset = ', '.join(f'{up}{f}?v={ver} {w}w' for w, f in files)
    return (f'<div class="world-inner" style="--ar:{W / H:.4f};--rx:{rx / W * 100:.2f}%;--ry:{ry / H * 100:.2f}%">'
            f'<img class="world-svg" src="{up}{files[-1][1]}?v={ver}" srcset="{srcset}" sizes="(max-width: 1800px) 100vw, 1800px" '
            f'width="{W}" height="{H:.0f}" alt="{label}" '
            f'loading="lazy" decoding="async">'
            f'<span class="world-veil" aria-hidden="true"></span></div>')
