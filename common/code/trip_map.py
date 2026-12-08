"""Mappa del percorso di un album: la strada percorsa disegnata sopra una foto a tutta larghezza.
Dati nella cartella map/ dell'album:
  *.gpx        la strada (per esempio esportata da GraphHopper); se ce ne sono più d'uno si usa il più recente
  stops.json   le tappe da segnare: nome, latitudine, longitudine, in ordine di viaggio
In structure.json: "map_photo" (la foto di sfondo, con molto cielo calmo in alto; non compare tra le foto dei capitoli)
e, solo se serve, "map_box" (dove sta il percorso nella foto: [sinistra, alto, destra, basso] in frazioni; di solito BOX).
La strada si disegna dal primo all'ultimo punto del .gpx; ogni tappa compare quando la linea ci passa la prima volta.
Due disegni: uno per schermi larghi e uno per il telefono, dove si vede solo la parte della foto attorno al percorso
e i nomi sono più grandi. I nomi si dispongono da soli attorno ai punti senza sovrapporsi."""
import glob, json, math, os, re
from html import escape

VW = 1600            # larghezza di riferimento del disegno (unità dello SVG)
BOX = [0.14, 0.06, 0.86, 0.62]   # riquadro del percorso nella foto, se structure.json non ha "map_box"
FILL = 0.88          # il percorso occupa l'88% del riquadro (un po' d'aria attorno)


def _rdp(p, e):
    """Semplifica la linea (Ramer-Douglas-Peucker) togliendo i punti che si discostano meno di e."""
    if len(p) < 3:
        return p
    a, b = p[0], p[-1]
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = math.hypot(dx, dy) or 1e-9
    i, dm = 0, 0
    for j in range(1, len(p) - 1):
        d = abs(dy * (p[j][0] - a[0]) - dx * (p[j][1] - a[1])) / L
        if d > dm:
            i, dm = j, d
    if dm < e:
        return [a, b]
    return _rdp(p[:i + 1], e)[:-1] + _rdp(p[i:], e)


def _simplify(p, e):
    # un giro chiuso (partenza = arrivo) va spezzato nel punto più lontano, altrimenti la semplificazione lo annulla
    m = max(range(len(p)), key=lambda i: (p[i][0] - p[0][0]) ** 2 + (p[i][1] - p[0][1]) ** 2)
    return _rdp(p[:m + 1], e)[:-1] + _rdp(p[m:], e)


class TripMap:
    def __init__(self, mapdir, box):
        gpx = sorted(glob.glob(os.path.join(mapdir, '*.gpx')), key=os.path.getmtime)
        assert gpx, f'{mapdir}: manca il file .gpx con la strada'
        text = open(gpx[-1], encoding='utf-8').read()
        self.track = [(float(a), float(b)) for a, b in
                      re.findall(r'<(?:trkpt|rtept)[^>]*lat="([-\d.]+)"[^>]*lon="([-\d.]+)"', text)]
        assert self.track, f'{gpx[-1]}: nessun punto nel tracciato'
        self.stops = json.load(open(os.path.join(mapdir, 'stops.json'), encoding='utf-8'))['stops']
        self.box = box or BOX

    def _project(self, H):
        """Coordinate del disegno: la strada occupa il riquadro map_box della foto (larga VW, alta H)."""
        lat0 = sum(la for la, _ in self.track) / len(self.track)
        k = math.cos(math.radians(lat0))
        P = [(lo * k, -la) for la, lo in self.track]
        x0, y0, x1, y1 = self.box[0] * VW, self.box[1] * H, self.box[2] * VW, self.box[3] * H
        xs, ys = [p[0] for p in P], [p[1] for p in P]
        sc = FILL * min((x1 - x0) / (max(xs) - min(xs)), (y1 - y0) / (max(ys) - min(ys)))
        ox = x0 + ((x1 - x0) - (max(xs) - min(xs)) * sc) / 2 - min(xs) * sc
        oy = y0 + ((y1 - y0) - (max(ys) - min(ys)) * sc) / 2 - min(ys) * sc
        T = lambda la, lo: (lo * k * sc + ox, -la * sc + oy)
        Q = [T(la, lo) for la, lo in self.track]
        # ogni tappa sta sulla strada, nel punto più vicino, cercato dopo la tappa precedente (il giro può ripassare)
        diag = math.hypot(max(p[0] for p in Q) - min(p[0] for p in Q), max(p[1] for p in Q) - min(p[1] for p in Q))
        dots = []
        for s in self.stops:
            p = T(s['lat'], s['lon'])
            d2 = [(q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2 for q in Q]
            near = min(range(len(Q)), key=d2.__getitem__)
            # primo passaggio vicino alla tappa (entro poco più della distanza minima): è lì che la linea la raggiunge
            lim = (math.sqrt(d2[near]) + diag * .006) ** 2
            first = next(i for i in range(len(Q)) if d2[i] <= lim)
            dots.append((Q[near], first))
        return Q, dots

    def crop(self, H, portrait=.6):
        """Parte della foto mostrata sul telefono (frazioni della foto): in verticale, tutta l'altezza della foto
        e, in larghezza, il percorso con un po' di margine per i nomi. Il riquadro non è mai più stretto di
        `portrait` (larghezza / altezza), così sul telefono non diventa più alto dello schermo."""
        Q, _ = self._project(H)
        xs = [p[0] / VW for p in Q]
        rw = max(xs) - min(xs)
        x0, x1 = max(0, min(xs) - .1 * rw), min(1, max(xs) + .1 * rw)
        least = portrait * H / VW                   # larghezza minima, in frazione della foto
        if x1 - x0 < least:
            c = (x0 + x1) / 2
            x0 = min(max(0, c - least / 2), 1 - least); x1 = x0 + least
        return x0, 0, x1, 1

    def svg(self, H, cls, fs, ls, r, stroke, bounds, cw=.56):
        """Disegno completo (strada, punti, nomi). fs, ls, r, stroke in unità del disegno; bounds: dove possono stare i nomi."""
        Q, dots = self._project(H)
        q = _simplify(Q, .6)
        d = 'M' + ' L'.join(f'{x:.1f},{y:.1f}' for x, y in q)
        # t: a che punto della linea disegnata (da 0 a 1, in lunghezza) la linea passa per la prima volta dalla tappa
        cum = [0.0]
        for a, b in zip(q, q[1:]):
            cum.append(cum[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
        length = cum[-1]
        diag = math.hypot(max(p[0] for p in q) - min(p[0] for p in q), max(p[1] for p in q) - min(p[1] for p in q))

        def first_pass(pt):
            d2 = [(x - pt[0]) ** 2 + (y - pt[1]) ** 2 for x, y in q]
            lim = (math.sqrt(min(d2)) + diag * .006) ** 2
            return next(i for i in range(len(q)) if d2[i] <= lim)
        dots = [(pt, cum[first_pass(pt)] / length) for pt, _ in dots]
        # nomi: per ogni tappa si provano otto posizioni attorno al punto e si sceglie quella che non tocca
        # altri nomi, altri punti, il bordo e (se possibile) la strada; a parità, a destra del punto
        ov = lambda a, b: max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
        rad = [r * 1.4 if i == 0 else r for i in range(len(dots))]
        order = sorted(range(len(dots)), key=lambda i: min(
            [(dots[i][0][0] - dots[j][0][0]) ** 2 + (dots[i][0][1] - dots[j][0][1]) ** 2 for j in range(len(dots)) if j != i] or [0]))
        placed = {}
        sample = Q[::3]
        bx0, by0, bx1, by1 = bounds

        def best_for(i):
            name = self.stops[i]['name']
            w, h = len(name) * fs * cw + len(name) * ls, fs * 1.1   # cw: larghezza media di una lettera (maiuscole e minuscole)
            (nx, ny), g0 = dots[i][0], rad[i] + fs * .55
            cands = []
            for g in (g0, g0 * 2.2):          # vicino al punto e, se serve, un po' più lontano
                cands += [(nx + g, ny - h / 2), (nx - g - w, ny - h / 2), (nx - w / 2, ny - g - h), (nx - w / 2, ny + g),
                          (nx + g * .7, ny - g * .7 - h), (nx + g * .7, ny + g * .7), (nx - g * .7 - w, ny - g * .7 - h), (nx - g * .7 - w, ny + g * .7)]
            others = [v[3] for j, v in placed.items() if j != i]
            best = None
            for pref, (x, y) in enumerate(cands):
                b = (x - fs * .15, y - fs * .1, x + w + fs * .15, y + h + fs * .1)
                sc = pref * 2
                sc += sum(ov(b, o) for o in others) * 50
                sc += sum(ov(b, (dx - rr - 3, dy - rr - 3, dx + rr + 3, dy + rr + 3))
                          for j, (((dx, dy), _), rr) in enumerate(zip(dots, rad)) if j != i) * 50
                sc += sum(1 for p in sample if b[0] < p[0] < b[2] and b[1] < p[1] < b[3]) * 400
                if b[0] < bx0 or b[2] > bx1 or b[1] < by0 or b[3] > by1:
                    sc += 1e6
                if best is None or sc < best[0]:
                    best = (sc, x, y, b)
            return best

        # prima sistemazione, poi qualche giro di aggiustamenti: ogni nome cerca di nuovo il posto migliore
        # tenendo conto degli altri (così un nome può spostarsi per lasciare spazio a un vicino)
        for i in order:
            placed[i] = best_for(i)
        for _ in range(6):
            moved = False
            for i in order:
                b = best_for(i)
                if b[1:3] != placed[i][1:3]:
                    moved = True
                placed[i] = b
            if not moved:
                break
        out = [f'<svg class="{cls}" viewBox="0 0 {VW} {H:.0f}" preserveAspectRatio="xMidYMin slice" aria-hidden="true">',
               f'<path class="trip-road" d="{d}" stroke-width="{stroke:.2f}"/>']
        for i, s in enumerate(self.stops):
            (nx, ny), t = dots[i]
            _, x, y, _ = placed[i]
            out.append(f'<g class="trip-stop" style="--t:{t:.3f}"><circle cx="{nx:.1f}" cy="{ny:.1f}" r="{rad[i]:.1f}"/>'
                       f'<text x="{x:.1f}" y="{y + fs * .85:.1f}" font-size="{fs:.1f}" letter-spacing="{ls:.2f}">{escape(s["name"])}</text></g>')
        out.append('</svg>')
        return ''.join(out)

    def html(self, W0, H0, img_attrs, label):
        """Figura a tutta larghezza: foto, disegno per schermi larghi e disegno per il telefono."""
        H = VW * H0 / W0
        cx0, cy0, cx1, cy1 = self.crop(H)
        cw, ch = cx1 - cx0, cy1 - cy0
        # schermi larghi: foto intera larga quanto la finestra (a 1440 px un'unità del disegno vale 0.9 px)
        wide = self.svg(H, 'trip-d', fs=17, ls=.2, r=5, stroke=1.9, bounds=(0, 0, VW, H))
        # telefono (circa 390 px): si vede il ritaglio, ingrandito; nomi a ~10 px, linea a ~1.4 px
        s = (390 / cw) / VW                      # px per unità del disegno sul telefono
        mob = self.svg(H, 'trip-m', fs=11 / s, ls=.1 / s, r=3.2 / s, stroke=1.4 / s,
                       bounds=(cx0 * VW, cy0 * H, cx1 * VW, cy1 * H))
        style = (f'--ar:{W0}/{H0};--hv:{100 * H0 / W0:.3f}vw;--car:{cw * W0:.0f}/{ch * H0:.0f};--mw:{100 / cw:.3f}%;'
                 f'--ml:{-100 * cx0 / cw:.3f}%;--mt:{-100 * cy0 / cw * H0 / W0:.3f}%')
        return (f'<figure class="trip" style="{style}" aria-label="{escape(label)}"><div class="trip-in">'
                f'<img {img_attrs} alt="" loading="lazy" decoding="async">{wide}{mob}</div></figure>')
