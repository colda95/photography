"""Genera tutte le pagine del sito in tutte le lingue: la home e una pagina per ogni album.

Il codice non contiene testi né dati. Struttura (vedi common/README.md):
  index.html                     home nella lingua principale (deve stare qui: è la pagina d'ingresso del sito)
  home/en/index.html             home nelle altre lingue;  home/texts/<lingua>.json  i suoi testi
  <album>/index.html             album nella lingua principale;  <album>/en/index.html  nelle altre lingue
  <album>/photos/<n>-<nome>/    foto originali (JPEG da 2880 px), una cartella per capitolo: 1-grand-canyon, 2-…
  <album>/photos/web/           copie leggere in più misure, generate dalla build (common/code/images.py)
  <album>/texts/<lingua>.json    testi dell'album;  <album>/structure.json  copertina, anteprima e impaginazione (facoltativa)
  <album>/map/                   mappa del percorso (facoltativa): strada .gpx e tappe stops.json (trip_map.py)
  common/                        stile, script, config.json, testi comuni (texts/<lingua>.json) e questo codice (code/)

Uso, dalla cartella principale del repository:  python3 common/code/build_site.py"""
import datetime, hashlib, html, json, math, os, re, sys
from urllib.parse import quote
from concurrent.futures import ThreadPoolExecutor
from PIL import Image, ImageOps

HERE = os.path.dirname(os.path.abspath(__file__))
COMMON = os.path.dirname(HERE)                 # cartella common/
ROOT = os.path.dirname(COMMON)                 # cartella principale del repository
OUT = os.environ.get('OUT', ROOT)              # dove scrivere le pagine (di default: il repository)
ALBUM_DIR = 'album'                            # cartella che contiene tutti gli album
CHAPTER_DIR = re.compile(r'^(\d+)(?:[-_ ].*)?$')  # cartella di un capitolo: numero, poi un nome a piacere

def chapter_id(ch):
    """Indirizzo del capitolo nella pagina (…/album/x/#grand-canyon): il nome della cartella senza il numero."""
    slug = re.sub(r'[^a-z0-9]+', '-', ch['dir'][len(CHAPTER_DIR.match(ch['dir']).group(1)):].lower()).strip('-')
    return slug or f'chapter-{ch["num"]}'
sys.path.insert(0, HERE)
from trip_map import TripMap
import images, world_map


ROMAN = {'I': 1, 'V': 5, 'X': 10, 'L': 50, 'C': 100}

def arabic(num):
    """Numero del capitolo: 'VII' -> '7' (i capitoli possono essere scritti in numeri romani)."""
    if num.isdigit() or not all(c in ROMAN for c in num.upper()):
        return num
    v = [ROMAN[c] for c in num.upper()]
    return str(sum(-a if a < b else a for a, b in zip(v, v[1:] + [0])))

def read_json(*path):
    return json.load(open(os.path.join(*path), encoding='utf-8'))

CONFIG = read_json(COMMON, 'config.json')
AUTHOR = CONFIG['author']
SITE_URL = CONFIG['site_url']
LANGS = tuple(CONFIG['languages'])             # la prima è la lingua principale (pagine nella radice)
MAIN = LANGS[0]
UI = {l: read_json(COMMON, 'texts', f'{l}.json') for l in LANGS}                          # testi comuni
HOME_UI = {l: {**UI[l], **read_json(ROOT, 'home', 'texts', f'{l}.json')} for l in LANGS}    # + testi della home
ABOUT_UI = {l: {**UI[l], **read_json(ROOT, 'about', 'texts', f'{l}.json')} for l in LANGS}  # + testi della pagina About
CONTACT_UI = {l: {**UI[l], **read_json(ROOT, 'contact', 'texts', f'{l}.json')} for l in LANGS}  # + testi della pagina Contact
esc = html.escape
_said = set()
def warn(msg):
    """Avviso per chi pubblica: stampato una volta sola anche se la pagina è generata più volte."""
    if msg not in _said:
        _said.add(msg); print('ATTENZIONE: ' + msg)


# ---------- album ----------
def blocks_photos(b):
    """Le foto di un blocco, in ordine."""
    if b[0] in ('note', 'note-before'): return []
    if b[0] in ('full', 'wide', 'bleed'): return [b[1]]
    if b[0] in ('group', 'row'): return list(b[1])
    if b[0] == 'offset': return [b[1], b[2]]
    raise ValueError(b[0])

def auto_layout(names, ratio):
    """Impaginazione automatica di una serie di foto in ordine di scatto, con un ritmo che alterna:
    orizzontale a tutta larghezza, poi due orizzontali affiancate, poi di nuovo una grande;
    due verticali vicine affiancate; una verticale sola accanto all'orizzontale vicina."""
    blocks, i, pair = [], 0, False
    wide = lambda n: ratio(n) >= 1
    while i < len(names):
        n = names[i]
        nxt = names[i + 1] if i + 1 < len(names) else None
        if wide(n):
            if pair and nxt and wide(nxt) and (i + 2 >= len(names) or wide(names[i + 2])):
                blocks.append(['group', [n, nxt]]); i += 2
            else:
                blocks.append(['wide', n]); i += 1
            pair = not pair
        elif nxt and not wide(nxt):
            blocks.append(['group', [n, nxt]]); i += 2
        elif nxt:
            blocks.append(['offset', nxt, n, True]); i += 2      # verticale a sinistra: viene prima nel tempo
        elif blocks and blocks[-1][0] == 'wide':
            blocks.append(['offset', blocks.pop()[1], n, False]); i += 1
        else:
            blocks.append(['group', [n]]); i += 1
    return blocks

def rows_layout(names, ratio, target=3.4, most=3, first=2.4):
    """Impaginazione compatta (di default; "compact": false in structure.json per quella classica):
    righe di 2-3 foto alla stessa altezza, ognuna larga in proporzione al suo formato (style.css: .group.rows).
    Una riga si chiude quando le foto bastano a riempirla (somma dei formati >= target) o quando sono `most`.
    La prima riga del capitolo ha foto più grandi (target `first`, al massimo 2). Un panorama può stare da solo.
    Tutte le foto restano visibili: la pagina si accorcia perché le foto stanno affiancate."""
    blocks, row = [], []
    for n in names:
        row.append(n)
        t, m = (first, 2) if not blocks else (target, most)
        if sum(ratio(x) for x in row) >= t or len(row) == m:
            blocks.append(['row', row]); row = []
    if row:
        if len(row) == 1 and blocks and len(blocks[-1][1]) < most + 1 and ratio(row[0]) < 2:
            blocks[-1][1].append(row[0])       # una foto rimasta sola si aggiunge alla riga prima
        else:
            blocks.append(['row', row])
    return blocks

def editorial_layout(names, ratio, pano=1.95, shift=2):
    """Impaginazione editoriale (di default; "gallery" in structure.json: "editorial", "compact" o "classic").
    Regola: orizzontali due per riga, verticali tre per riga, foto dal formato 2:1 in su (>= `pano`) da sole.
    Le foto seguono l'ordine di scatto, ma per completare una riga una foto può essere anticipata
    al massimo di `shift` posti. Se una riga resta incompleta: due verticali stanno insieme, una verticale sola
    accanto a una riga di tre diventa 2 + 2, una verticale sola accanto a una coppia di orizzontali si prende
    l'orizzontale più vicina (l'altra resta sola), un'orizzontale e una verticale sole e vicine si affiancano;
    altrimenti la foto sta da sola. Sul telefono una foto per riga."""
    kind = lambda n: 'p' if ratio(n) >= pano else 'h' if ratio(n) >= 1 else 'v'
    want = {'p': 1, 'h': 2, 'v': 3}
    orig = {n: i for i, n in enumerate(names)}
    rest, rows, placed = list(names), [], 0
    while rest:
        k = kind(rest[0]); row = [rest[0]]
        for x in rest[1:]:
            if len(row) == want[k]: break
            if orig[x] - (placed + len(row)) > shift: break      # più avanti di così non si anticipa
            if kind(x) == k: row.append(x)
        for x in row: rest.remove(x)
        placed += len(row); rows.append(row)
    for i in range(len(rows) - 1):                 # 3 + 1 (o 1 + 3) verticali: meglio 2 + 2
        r, q = rows[i], rows[i + 1]
        if all(kind(x) == 'v' for x in r + q) and {len(r), len(q)} == {1, 3}:
            both = r + q; rows[i], rows[i + 1] = both[:2], both[2:]
    for i in range(len(rows)):                      # verticale sola accanto a una coppia di orizzontali:
        r = rows[i]                                 # l'orizzontale più vicina va con la verticale, l'altra resta sola
        if len(r) != 1 or kind(r[0]) != 'v': continue
        prev = rows[i - 1] if i > 0 else None
        nxt = rows[i + 1] if i + 1 < len(rows) else None
        if prev and len(prev) == 2 and all(kind(x) == 'h' for x in prev):
            rows[i - 1], rows[i] = [prev[0]], [prev[1], r[0]]
        elif nxt and len(nxt) == 2 and all(kind(x) == 'h' for x in nxt):
            rows[i], rows[i + 1] = [r[0], nxt[0]], [nxt[1]]
    out = []                                        # un'orizzontale e una verticale rimaste sole, vicine: stessa riga
    for r in rows:
        if (out and len(r) == 1 and len(out[-1]) == 1
                and {kind(r[0]), kind(out[-1][0])} == {'h', 'v'}):
            out[-1] = out[-1] + r
        else:
            out.append(r)
    return [['row', r] for r in out]

class Album:
    """Un album: tutto sta nella sua cartella <slug>/ (struttura, testi, foto, mappa).

    I capitoli sono le cartelle in <slug>/photos/ che iniziano con un numero (1-grand-canyon, 2-page, …):
    il numero dà l'ordine e collega il capitolo ai suoi testi; dentro, le foto vanno in ordine di scatto.
    L'impaginazione di un capitolo si può scrivere in structure.json ("layout"); se manca, la fa arrange()."""
    def __init__(self, name):
        # self.slug è il percorso dell'album nel sito (album/<nome>): cartella, indirizzo della pagina, foto
        self.name = name.split('/')[-1]
        self.slug = f'{ALBUM_DIR}/{self.name}'
        slug = self.slug
        self.folder = os.path.join(ROOT, slug)
        st = read_json(self.folder, 'structure.json')
        self.info = st
        # stile della galleria: "editorial" (di default), "compact" (righe fitte) o "classic" (il "layout" scritto a mano)
        self.gallery = st.get('gallery', 'classic' if st.get('compact') is False else 'editorial')
        self.notime = set(st.get('no_time', []))
        # foto con contenuto sensibile ("sensitive" in structure.json): sfocate, si vedono solo dopo averlo accettato
        self.sensitive = set(st.get('sensitive', []))
        main_texts = read_json(os.path.join(self.folder, 'texts'), f'{MAIN}.json')
        self.notes = main_texts.get('notes', {})                  # testi sfusi dopo una foto
        self.notes_before = main_texts.get('notes_before', {})    # testi sfusi prima di una foto
        self.gps = {k: (tuple(v) if v else None) for k, v in st.get('gps', {}).items()}
        pdir = os.path.join(self.folder, 'photos')
        self.where, self.chapters = {}, []
        found = sorted((int(m.group(1)), d) for d in os.listdir(pdir)
                       if os.path.isdir(os.path.join(pdir, d)) and (m := CHAPTER_DIR.match(d)))
        nums = [n for n, _ in found]
        assert len(nums) == len(set(nums)), f'{slug}/photos: due cartelle con lo stesso numero di capitolo: {found}'
        for d in sorted(os.listdir(pdir)):
            if os.path.isdir(os.path.join(pdir, d)) and d != 'web' and not CHAPTER_DIR.match(d):
                warn(f'{slug}/photos/{d} non inizia con un numero: non è un capitolo, le sue foto non compaiono')
        for n, d in found:
            files = sorted(os.listdir(os.path.join(pdir, d)))
            for f in files:
                stem, ext = os.path.splitext(f)
                if ext.lower() in ('.jpeg', '.png', '.tif', '.tiff', '.heic') or ext == '.JPG':
                    warn(f'{slug}/photos/{d}/{f} ignorata: servono JPEG con estensione .jpg')
                if ext != '.jpg':
                    continue
                assert stem not in self.where, f'{slug}: la foto {stem} è in due capitoli ({self.where.get(stem)} e {d})'
                self.where[stem] = d
            self.chapters.append({'num': str(n), 'dir': d, 'photos': [f[:-4] for f in files if f.endswith('.jpg')],
                                  'blocks': st.get('layout', {}).get(str(n))})
        self.names = list(self.where)          # tutte le foto; arrange() le mette nell'ordine della pagina
        # mappa del percorso (facoltativa): strada (.gpx) e tappe (stops.json) in map/, foto di sfondo in structure.json
        mapdir = os.path.join(self.folder, 'map')
        self.map = (TripMap(mapdir, st.get('map_box')) if st.get('map_photo')
                    and os.path.exists(os.path.join(mapdir, 'stops.json')) else None)
        self.check()

    def photo(self, name):
        """Percorso dell'originale, relativo alla radice del sito."""
        return f'{self.slug}/photos/{self.where[name]}/{name}.jpg'

    def check(self):
        assert self.chapters, f'{self.slug}/photos: nessuna cartella di capitolo (1-…, 2-…)'
        for k in ('hero', 'preview', 'map_photo', 'og'):
            n = self.info.get(k, self.info['hero'])
            assert n in self.where, f'{self.slug}/structure.json: la foto "{k}" ({n}) non è in nessuna cartella di capitolo'

    def arrange(self, meta):
        """Ordina le foto di ogni capitolo per ora di scatto e completa l'impaginazione.
        Un capitolo senza "layout" in structure.json viene impaginato da solo; se il layout c'è ma nella cartella
        ci sono foto in più, queste si aggiungono in fondo al capitolo (così una foto aggiunta compare sempre)."""
        info = lambda n: meta[self.photo(n)]
        # "dates" in structure.json: data e ora corrette a mano, per le foto con i dati di scatto sbagliati
        # (es. un'unione di più scatti esportata il giorno dopo): {"nome-foto": "2026-08-11 22:59"}
        for n, v in self.info.get('dates', {}).items():
            assert n in self.where, f'{self.slug}/structure.json, "dates": la foto {n} non è in nessuna cartella di capitolo'
            d, t = v.split()
            info(n)['date'], info(n)['time'] = d.replace('-', ':'), t
        when = lambda n: (info(n)['date'], info(n)['time'], n)
        for ch in self.chapters:
            photos = sorted(ch['photos'], key=when)
            # "last" in structure.json: foto da mettere in fondo al loro capitolo, nell'ordine scritto (es. le lune dopo i lupi)
            last = [n for n in self.info.get('last', []) if n in photos]
            photos = [n for n in photos if n not in last] + last
            given = ch['blocks'] or []
            used = [n for b in given for n in blocks_photos(b)]
            wrong = [n for n in used if self.where.get(n) != ch['dir']]
            assert not wrong, f'{self.slug}/structure.json, capitolo {ch["num"]}: {wrong} non sono nella cartella {ch["dir"]}'
            # la foto di sfondo della mappa del percorso ("map_photo" in structure.json) non compare tra le foto dei capitoli
            extra = [n for n in photos if n not in used and n != self.info.get('map_photo')]
            if given and extra:
                print(f'{self.slug}, capitolo {ch["num"]}: impaginate in automatico in fondo al capitolo: {", ".join(extra)}')
            ch['blocks'] = given + auto_layout(extra, lambda n: info(n)['w'] / info(n)['h'])
            names, ratio = [n for b in ch['blocks'] for n in blocks_photos(b)], lambda n: info(n)['w'] / info(n)['h']
            # testi sfusi nei testi dell'album: stanno tra le righe, dopo ("notes") o prima ("notes_before") della foto indicata
            notes = [x for x in names if x in self.notes]
            before = [x for x in names if x in self.notes_before]
            if self.gallery in ('editorial', 'compact'):
                lay = editorial_layout if self.gallery == 'editorial' else rows_layout
                ch['blocks'], seg = [], []
                for x in names:              # la riga si chiude dove c'è un testo, che non resta mai tra due foto
                    if x in before:
                        if seg: ch['blocks'] += lay(seg, ratio)
                        ch['blocks'].append(['note-before', x]); seg = []
                    seg.append(x)
                    if x in notes:
                        ch['blocks'] += lay(seg, ratio) + [['note', x]]; seg = []
                if seg: ch['blocks'] += lay(seg, ratio)
            else:
                for x in notes:
                    k = next(i for i, b in enumerate(ch['blocks']) if x in blocks_photos(b))
                    ch['blocks'].insert(k + 1, ['note', x])
                for x in before:
                    k = next(i for i, b in enumerate(ch['blocks']) if x in blocks_photos(b))
                    ch['blocks'].insert(k, ['note-before', x])
        self.names = [n for ch in self.chapters for b in ch['blocks'] for n in blocks_photos(b)]

    def texts(self, lang):
        """Testi dell'album nella lingua data. Se manca qualcosa, usa la lingua principale e lo segnala."""
        main = json.load(open(os.path.join(self.folder, 'texts', f'{MAIN}.json'), encoding='utf-8'))
        if lang == MAIN:
            t = main
        else:
            t = json.load(open(os.path.join(self.folder, 'texts', f'{lang}.json'), encoding='utf-8'))
            missing = [k for k in main if k not in t]
            missing += [f'capitolo {n}' for n in main['chapters'] if n not in t.get('chapters', {})]
            missing += [n for n in main.get('captions', {}) if n not in t.get('captions', {})]
            missing += [f'testo dopo {n}' for n in main.get('notes', {}) if n not in t.get('notes', {})]
            if missing:
                print(f'ATTENZIONE: in {self.slug}/texts/{lang}.json mancano (uso {MAIN}):', ', '.join(missing))
            t = {**main, **t, 'chapters': {**main['chapters'], **t.get('chapters', {})},
                 'captions': {**main.get('captions', {}), **t.get('captions', {})},
                 'notes': {**main.get('notes', {}), **t.get('notes', {})},
                 'notes_before': {**main.get('notes_before', {}), **t.get('notes_before', {})},
                 'alts': {**main.get('alts', {}), **t.get('alts', {})}}
        t.setdefault('captions', {}); t.setdefault('notes', {}); t.setdefault('notes_before', {}); t.setdefault('alts', {})
        # titolo e didascalia sono facoltativi: una foto senza testi mostra solo data e "More"
        for k in ('captions', 'notes', 'notes_before', 'alts'):
            unknown = [n for n in t[k] if n not in self.where]
            if unknown:
                warn(f'{self.slug}/texts/{lang}.json, "{k}": foto che non esistono: {", ".join(unknown)}')
        for ch in self.chapters:              # capitolo senza testi: titolo dal nome della cartella
            if ch['num'] not in t['chapters']:
                warn(f'capitolo {ch["num"]} senza testi in {self.slug}/texts/{lang}.json')
                name = CHAPTER_DIR.sub(lambda m: ch['dir'][len(m.group(1)):], ch['dir']).strip('-_ ').replace('-', ' ')
                t['chapters'][ch['num']] = {'title': name[:1].upper() + name[1:], 'intro': ''}
        return t


# ---------- foto ----------
def process(path):
    """Legge dal file a piena risoluzione i dati di scatto, le dimensioni e la posizione GPS.
    Se qualche dato manca (foto unite, scansioni, telefono…) mostra solo quelli che ci sono."""
    im = Image.open(os.path.join(ROOT, path))
    ex = im.getexif(); sub = ex.get_ifd(0x8769)
    parts = []
    if 37386 in sub: parts.append(f'{float(sub[37386]):g} mm')
    if 33437 in sub: parts.append(f'f/{float(sub[33437]):g}')
    if 33434 in sub:
        t = float(sub[33434]); parts.append(f'1/{round(1/t)} s' if t < 1 else f'{t:g} s')
    if 34855 in sub: parts.append(f'ISO {sub[34855]}')
    info = dict(
        exif=' · '.join(parts),
        date=sub.get(36867, '')[:10], time=sub.get(36867, '')[11:16], lens=sub.get(42036), camera=ex.get(272, ''), gps=None)
    g = ex.get_ifd(0x8825)
    if g and 2 in g:
        dm = lambda v, r: (float(v[0]) + float(v[1]) / 60 + float(v[2]) / 3600) * (-1 if r in ('S', 'W') else 1)
        info['gps'] = (dm(g[2], g[1]), dm(g[4], g[3]))
    info['w'], info['h'] = ImageOps.exif_transpose(im).size
    return path, info


def fmt_date(d, T):
    """'2026:04:05' -> '2026-04-05' (o '5 aprile 2026', 'April 5, 2026'...), secondo date_format nei testi comuni:
    {y} anno, {mm} e {dd} mese e giorno a due cifre, {m} nome del mese, {d} giorno senza zero."""
    y, mo, dd = d.split(':')
    return T['date_format'].format(d=int(dd), dd=dd, mm=mo, m=T['months'][int(mo) - 1], y=y)

def fmt_time(t, T):
    """'18:34' -> '18:34' oppure '6:34 pm' se la lingua usa le 12 ore (time_12h nei testi comuni)."""
    h, mi = map(int, t.split(':'))
    if not T.get('time_12h'):
        return f'{h:02d}:{mi:02d}'
    return f'{(h - 1) % 12 + 1}:{mi:02d} {"am" if h < 12 else "pm"}'


# ---------- lingue ----------
HOME = 'home'
ABOUT = 'about'                       # pagina About: qualche riga su di me e la mappa dei luoghi
CONTACT = 'contact'                   # pagina Contact: come contattarmi

def page_path(page, lang):
    """Percorso di una pagina (relativo alla radice del sito). page = HOME oppure il nome di un album.
    Home: index.html nella radice per la lingua principale, home/<lingua>/ per le altre.
    Album: <album>/ per la lingua principale, <album>/<lingua>/ per le altre."""
    if page == HOME:
        return '' if lang == MAIN else f'{HOME}/{lang}/'
    return f'{page}/' if lang == MAIN else f'{page}/{lang}/'

def href(page, lang, up):
    return (up + page_path(page, lang)) or './'

def lang_switch(lang, page, up):
    if len(LANGS) == 1:                                  # una sola lingua: niente selettore
        return ''
    links = []
    for l in LANGS:
        cur = ' aria-current="page"' if l == lang else ''
        links.append(f'<a href="{href(page, l, up)}" lang="{l}" hreflang="{l}" data-lang="{l}"{cur}>{l.upper()}</a>')
    return f'<div class="lang" role="group" aria-label="{UI[lang]["lang_nav"]}">' + '<span aria-hidden="true">/</span>'.join(links) + '</div>'

def lang_script(lang, page, up):
    """Lingua automatica. Se il visitatore ha già scelto una lingua con il selettore, vale quella (salvata nel browser).
    Altrimenti, solo sulle pagine della lingua principale: se il browser non la indica tra le lingue preferite,
    si passa alla seconda lingua. I motori di ricerca non vengono reindirizzati: trovano le versioni grazie a hreflang."""
    if len(LANGS) == 1:                                  # una sola lingua: serve solo il segnale per le animazioni
        return '<script>document.documentElement.className+=" js"</script>'
    alt = {l: href(page, l, up) for l in LANGS}
    fallback = LANGS[1] if len(LANGS) > 1 else MAIN
    return ('<script>document.documentElement.className+=" js";(function(){var L=%s,M=%s,F=%s,A=%s,s=null;try{s=localStorage.getItem("lang")}catch(e){}'
            'var t=s;if(!t&&L===M&&!/bot|crawl|spider|slurp|preview|lighthouse/i.test(navigator.userAgent)){'
            'var ls=navigator.languages&&navigator.languages.length?navigator.languages:[navigator.language||""];'
            'if(!ls.some(function(x){return new RegExp("^"+M+"\\\\b","i").test(x)}))t=F;}'
            'if(t&&t!==L&&A[t])location.replace(A[t]+location.hash);'
            'document.addEventListener("click",function(e){var a=e.target.closest&&e.target.closest("a[data-lang]");if(!a)return;'
            'try{localStorage.setItem("lang",a.getAttribute("data-lang"))}catch(_){}if(location.hash)a.href=a.href.split("#")[0]+location.hash;});'
            '})();</script>') % (json.dumps(lang), json.dumps(MAIN), json.dumps(fallback), json.dumps(alt))


# ---------- parti comuni ----------
def page_head(lang, title, desc, page, up, ver, year, og=None):
    """og: (percorso, testo alternativo) dell'immagine di anteprima quando il link si condivide; senza, quella di config.json."""
    T = UI[lang]
    og_path, og_alt = og or (CONFIG['og_image'], CONFIG.get('og_alt', AUTHOR))
    og_url = f'{SITE_URL}{url(og_path)}?v={file_hash(og_path)}'
    alternates = ''.join(f'<link rel="alternate" hreflang="{l}" href="{SITE_URL}{page_path(page, l)}">\n' for l in LANGS)
    if len(LANGS) > 1:
        alternates += f'<link rel="alternate" hreflang="x-default" href="{SITE_URL}{page_path(page, LANGS[1])}">\n'
    other = ''.join(f'<meta property="og:locale:alternate" content="{UI[l]["locale"]}">\n' for l in LANGS if l != lang)
    # dati strutturati (schema.org) per i motori di ricerca: chi è l'autore e, negli album, che è una galleria di foto
    me = {'@type': 'Person', 'name': AUTHOR, 'url': SITE_URL}
    if page == HOME:
        ld = {'@context': 'https://schema.org', '@type': 'WebSite', 'name': f'{AUTHOR} · {T.get("home_title", "Photography")}',
              'url': SITE_URL, 'inLanguage': T['html_lang'], 'author': me}
    elif page in (ABOUT, CONTACT):
        ld = {'@context': 'https://schema.org', '@type': 'ProfilePage' if page == ABOUT else 'ContactPage',
              'url': f'{SITE_URL}{page_path(page, lang)}', 'mainEntity': me}
    else:
        ld = {'@context': 'https://schema.org', '@type': 'ImageGallery', 'name': title, 'description': desc,
              'url': f'{SITE_URL}{page_path(page, lang)}', 'image': og_url, 'inLanguage': T['html_lang'],
              'author': me, 'copyrightHolder': me, 'copyrightYear': year}
    ld = json.dumps(ld, ensure_ascii=False).replace('</', '<\\/')
    # statistiche di visita, facoltative: con "goatcounter" in config.json (il nome scelto su goatcounter.com)
    gc = CONFIG.get('goatcounter')
    stats = (f'<script data-goatcounter="https://{gc}.goatcounter.com/count" async src="//gc.zgo.at/count.js"></script>\n'
             if gc else '')
    return f'''<!doctype html>
<html lang="{T["html_lang"]}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#000000">
{lang_script(lang, page, up)}
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta name="author" content="{AUTHOR}">
<meta name="copyright" content="© {year} {AUTHOR}. {T["rights"]}">
<meta name="robots" content="noai, noimageai">
<link rel="canonical" href="{SITE_URL}{page_path(page, lang)}">
{alternates}<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:type" content="website">
<meta property="og:url" content="{SITE_URL}{page_path(page, lang)}">
<meta property="og:image" content="{og_url}">
<meta property="og:image:type" content="image/jpeg">
<meta property="og:image:width" content="{OG_W}">
<meta property="og:image:height" content="{OG_H}">
<meta property="og:image:alt" content="{esc(og_alt)}">
<meta property="og:locale" content="{T["locale"]}">
{other}<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:image" content="{og_url}">
<meta name="twitter:image:alt" content="{esc(og_alt)}">
{"".join(f'<link rel="preload" href="{up}common/fonts/{f}" as="font" type="font/woff2" crossorigin>{chr(10)}' for f in FONTS)}<link rel="stylesheet" href="{up}common/style.css?v={ver}">
<script src="{up}common/site.js?v={ver}" defer></script>
<script type="application/ld+json">{ld}</script>
{stats}</head>
<body class="{'home' if page == HOME else 'about' if page == ABOUT else 'contact' if page == CONTACT else 'album'}">
'''

def gnav(lang, page, up, extra=''):
    """Barra in alto, uguale su tutti gli schermi: a sinistra il pulsante del menu (due linee che diventano una X).
    Aperto, mostra in fila Home, Albums, About, Contact (e il selettore di lingua, se ci sono più lingue).
    extra: la fila dei capitoli degli album, che sta nello stesso posto e viene coperta dal menu quando è aperto."""
    T = UI[lang]; home = href(HOME, lang, up); about = href(ABOUT, lang, up)
    targets = {'home': (home, page == HOME), 'albums': (('' if page == HOME else home) + '#albums', False),
               'about': (about, page == ABOUT), 'contact': (href(CONTACT, lang, up), page == CONTACT)}
    cur = ' aria-current="page"'
    links = ''.join(f'<a href="{targets[k][0]}"{cur if targets[k][1] else ""}>{esc(t)}</a>'
                    for k, t in T['menu'].items() if k in targets)
    return (f'<header class="gnav"><nav class="gnav-in" aria-label="{T["nav"]}">'
            f'<button class="mtog" type="button" aria-expanded="false" aria-controls="gmenu" aria-label="{T["menu_open"]}" '
            f'data-open="{T["menu_open"]}" data-close="{T["menu_close"]}"><span></span><span></span></button>'
            f'<div class="gmenu" id="gmenu">{links}{lang_switch(lang, page, up)}</div>{extra}</nav></header>\n')

CHEV = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="{d}"/></svg>'
LIGHTBOX = ('<div class="lb" id="lb" hidden role="dialog" aria-modal="true" aria-label="{viewer}">'
            '<div class="lb-stage"><img class="lb-img" alt=""><button type="button" class="veil lb-veil"><span class="veil-t">{st}</span>'
            '<span class="veil-d">{sd}</span><span class="veil-b">{sb}</span></button></div>'
            '<div class="lb-info"><p class="lb-cap"></p><p class="lb-meta"></p></div>'
            '<p class="lb-rot" hidden><svg viewBox="0 0 28 28" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true">'
            '<rect x="9" y="3" width="10" height="22" rx="2"/><path d="M13 21.5h2"/></svg>{rotate}</p>'
            '<button type="button" class="lb-prev" aria-label="{prev}">' + CHEV.replace('{d}', 'M15 5 8 12l7 7') + '</button>'
            '<button type="button" class="lb-next" aria-label="{next}">' + CHEV.replace('{d}', 'M9 5l7 7-7 7') + '</button>'
            '<span class="lb-count" aria-live="polite"></span>'
            '<button type="button" class="lb-x" aria-label="{close}">{close}</button></div>\n'
            '<script src="{up}common/album.js?v={ver}"></script>\n')


# ---------- anteprima per la condivisione (Open Graph) ----------
# Quando si condivide il link di un album (WhatsApp, Telegram, Facebook, LinkedIn, X, iMessage…) compare
# la sua foto di copertina, ritagliata a 1200×630 (il formato che tutti questi servizi mostrano per intero).
OG_W, OG_H = 1200, 630
FONTS = ('inter-latin.woff2', 'plex-serif-latin-300.woff2', 'plex-serif-latin-400.woff2')   # caratteri usati da ogni pagina: il browser li scarica subito

def file_hash(rel):
    """Impronta breve di un file: cambia l'indirizzo dell'anteprima quando cambia l'immagine (i social la tengono in memoria)."""
    return hashlib.md5(open(os.path.join(ROOT, rel), 'rb').read()).hexdigest()[:8]

def make_og(src, dest, focus=(0.5, 0.5)):
    """Ritaglia src (relativo alla radice) a 1200×630 attorno a focus (x, y tra 0 e 1) e lo salva in dest.
    Si rifà solo se manca o se la foto è più recente."""
    s, d = os.path.join(ROOT, src), os.path.join(ROOT, dest)
    if os.path.exists(d) and os.path.getmtime(d) >= os.path.getmtime(s):
        return dest
    with Image.open(s) as im:
        icc = im.info.get('icc_profile')
        out = ImageOps.fit(ImageOps.exif_transpose(im).convert('RGB'), (OG_W, OG_H), Image.LANCZOS, centering=tuple(focus))
    out.save(d + '.tmp', 'JPEG', quality=80, optimize=True, progressive=True, icc_profile=icc)
    os.replace(d + '.tmp', d)
    return dest


# ---------- foto: copie leggere in più misure ----------
WEB = {}   # originale -> [(larghezza, copia)], riempito da build()
GPS_DECIMALS = 3                  # coordinate sotto le foto: 3 decimali, circa 100 m
MOBILE = '(max-width: 760px)'     # sotto questa larghezza le foto vanno una sotto l'altra (style.css)
MAIN_W = 'min(1920px, 100vw)'     # larghezza massima della colonna principale (style.css: --max)

def url(path):
    """Percorso sicuro per l'HTML: spazi e caratteri speciali nei nomi dei file vengono codificati (in srcset uno spazio romperebbe tutto)."""
    return quote(path)

def pic(src, up, sizes):
    """Attributi src/srcset/sizes di un'immagine: il browser sceglie la copia più piccola che basta."""
    v = WEB[src]
    fallback = next((p for w, p in v if w >= 1600), v[-1][1])
    return (f'src="{up}{url(fallback)}" srcset="{", ".join(f"{up}{url(p)} {w}w" for w, p in v)}" sizes="{sizes}"')

def largest(src, up):
    return up + url(WEB[src][-1][1])

def cover_sizes(w, h):
    """Foto a tutto schermo ritagliata (object-fit: cover): se lo schermo è più stretto della foto, conta l'altezza."""
    return f'(max-aspect-ratio: {w}/{h}) {100 * w / h:.0f}vh, 100vw'


# ---------- pagine ----------
def short(text, n=160):
    """Il testo, accorciato a circa n caratteri senza spezzare le parole (per i riassunti dei motori di ricerca)."""
    return text if len(text) <= n else text[:n].rsplit(' ', 1)[0].rstrip(',;:') + '…'

def render_album(al, lang, meta, ver, albums=()):
    T = UI[lang]; A = al.texts(lang); year = al.info['year']
    path = page_path(al.slug, lang)
    up = '../' * path.count('/')
    n = [0]
    chap = ['']                  # titolo del capitolo in corso (testo alternativo delle foto senza titolo)

    def fig(name, cls='', share=1.0):
        n[0] += 1
        m = meta[al.photo(name)]
        title, text = (list(A['captions'].get(name, [])) + ['', ''])[:2]     # titolo e didascalia, entrambi facoltativi
        # senza titolo, il testo alternativo (lettori di schermo, motori di ricerca) è il nome del capitolo con la data
        # "alts" nei testi dell'album: descrizione della foto per lettori di schermo e motori di ricerca
        label = A['alts'].get(name) or title.rstrip('.') or ' · '.join(x for x in (chap[0], fmt_date(m['date'], T) if m['date'] else '') if x)
        # sotto la foto: titolo e didascalia (facoltativi), data, ora e coordinate; i dati di scatto solo a schermo intero
        # tre gruppi: quando (data · ora), dove (coordinate), come (dati di scatto)
        when = [f'<i>{fmt_date(m["date"], T)}</i>'] if m['date'] else []
        if name not in al.notime and m['time']:
            when.append(f'<i>{fmt_time(m["time"], T)}</i>')
        date = f'<span class="when">{" · ".join(when)}</span>' if when else ''
        parts = []
        gps = al.gps[name] if name in al.gps else m['gps']
        if gps:
            la, lo = gps
            # arrotondate a 3 decimali (circa 100 m), anche nel link alla mappa: si vede la zona, non il punto esatto
            la, lo = round(la, GPS_DECIMALS), round(lo, GPS_DECIMALS)
            txt = f'{"N" if la >= 0 else "S"} {abs(la):.{GPS_DECIMALS}f}°, {"E" if lo >= 0 else "W"} {abs(lo):.{GPS_DECIMALS}f}°'   # lettera prima del numero
            parts.append(f'<a href="https://www.openstreetmap.org/?mlat={la}&amp;mlon={lo}#map=13/{la}/{lo}" target="_blank" rel="noopener" title="{T["open_map"]}"><i>{txt}</i></a>')
        where = f'<span class="where">{" · ".join(parts)}</span>' if parts else ''
        cam = " · ".join("<i>" + esc(x) + "</i>" for x in m["exif"].split(" · ") if x)
        cam = f'<span class="cam" hidden>{cam}</span>' if cam else ''
        sizes = f'{MOBILE} 100vw, {MAIN_W}' if share == 1 else f'{MOBILE} 100vw, calc({MAIN_W} * {share:.3f})'
        img = (f'<img {pic(al.photo(name), up, sizes)} data-full="{largest(al.photo(name), up)}" '
               f'width="{m["w"]}" height="{m["h"]}" alt="{esc(label)}" loading="lazy" decoding="async">')
        cap = ''.join(x for x in ((f'<strong>{esc(title if text else title.rstrip("."))}</strong>' if title else ''), (' ' if title and text else ''),
                                  (f'<span class="cap-t">{esc(text)}</span>' if text else '')))
        cap = f'<p class="cap">{cap}</p>' if cap else ''
        veil = ''
        if name in al.sensitive:            # foto sfocata con l'avviso; toccandola si vede (album.js)
            cls += ' sens'
            veil = (f'<span class="veil"><span class="veil-t">{T["sens_title"]}</span><span class="veil-d">{T["sens_text"]}</span>'
                    f'<span class="veil-b">{T["sens_show"]}</span></span>')
        # id: indirizzo della singola foto (…/album/x/#p-<nome>), che album.js apre direttamente a schermo intero
        return (f'<figure class="fig {cls}" id="p-{name}" style="--r:{m["w"]/m["h"]:.4f}">\n'
                f'  <button class="ph" type="button" aria-label="{T["open_full"]}: {esc(label)}">{img}{veil}</button>\n'
                # sotto la foto data, ora e coordinate; i dati di scatto (nascosti) si vedono solo a schermo intero:
                # album.js copia tutto il blocco .meta nella vista a schermo intero
                + f'  <figcaption><span class="no">{n[0]:02d}</span>{cap}<div class="meta">{date}{where}{cam}</div></figcaption>\n</figure>')

    def block(b):
        k = b[0]
        if k == 'note':          # testo sfuso tra le righe: racconta un momento del viaggio, non una foto
            t = A['notes'].get(b[1], '')
            return f'<div class="note"><p>{esc(t)}</p></div>' if t else ''
        if k == 'note-before':   # lo stesso, ma prima della foto indicata
            t = A['notes_before'].get(b[1], '')
            return f'<div class="note" data-before><p>{esc(t)}</p></div>' if t else ''
        if k in ('full', 'wide'): return fig(b[1], 'wide')
        if k == 'bleed': return fig(b[1], 'bleed')
        if k == 'row':
            r = {p: meta[al.photo(p)]['w'] / meta[al.photo(p)]['h'] for p in b[1]}
            if al.gallery == 'editorial':
                # --s: somma dei formati, per limitare l'altezza della riga (style.css: .group.ed)
                # un'orizzontale sola occupa tutta la larghezza, allineata ai bordi delle altre righe
                full = ' full' if len(r) == 1 and min(r.values()) >= 1 else ''
                return (f'<div class="group ed{full}" style="--s:{sum(r.values()):.4f};--n:{len(r)}">'
                        + ''.join(fig(p, share=r[p] / sum(r.values())) for p in b[1]) + '</div>')
            return '<div class="group rows">' + ''.join(fig(p, share=r[p] / sum(r.values())) for p in b[1]) + '</div>'
        if k == 'group':
            # nella riga ogni foto prende spazio in proporzione al suo formato (style.css: flex: var(--r))
            r = {p: meta[al.photo(p)]['w'] / meta[al.photo(p)]['h'] for p in b[1]}
            return '<div class="group">' + ''.join(fig(p, share=r[p] / sum(r.values())) for p in b[1]) + '</div>'
        if k == 'offset':
            main, side, rev = b[1], b[2], b[3]
            # con rev la foto laterale sta a sinistra: viene prima anche nell'ordine di lettura e nella numerazione
            figs = [(main, 'span-main', 8 / 12), (side, 'side', 4 / 12)]
            if rev: figs.reverse()
            return f'<div class="grid-offset{" rev" if rev else ""}">' + ''.join(fig(*f) for f in figs) + '</div>'
        raise ValueError(k)

    compact = al.gallery == 'compact'
    chapters_html = ''
    for ch in al.chapters:
        c = A['chapters'][ch['num']]
        chap[0] = c['title']
        chapters_html += f'''<section class="ch{" compact" if compact else ""}{" ed" if al.gallery == "editorial" else ""}" id="{chapter_id(ch)}" data-n="{ch["num"]}">
  <header class="ch-head">
    <h2>{esc(c["title"])}</h2>
    <p class="intro">{esc(c["intro"])}</p>
  </header>
  {"".join(block(b) for b in ch["blocks"])}
</section>
'''
    # capitoli nella barra in alto, sulla stessa riga di "Home": tutti in fila, quello in cui ci si trova in bianco.
    # Compaiono mentre si scorrono i capitoli (common/site.js); se non stanno nello spazio, la fila scorre di lato
    tot = len(al.chapters)
    items = ''.join(f'<a href="#{chapter_id(ch)}">{esc(A["chapters"][ch["num"]]["title"])}</a>' for ch in al.chapters)
    chbar = f'<div class="gch" role="navigation" aria-label="{T["chapters_nav"]}"><div class="gch-in">{items}</div></div>' if tot > 1 else ''
    shots = [meta[al.photo(x)] for x in al.names]
    hm = meta[al.photo(al.info['hero'])]
    # obiettivi: il nome scritto dalla fotocamera diventa quello di config.json (più nomi possono indicare lo stesso obiettivo)
    order = list(dict.fromkeys(CONFIG['lenses'].values()))
    lenses = sorted({CONFIG['lenses'].get(s['lens'], s['lens']) for s in shots if s['lens']},
                    key=lambda l: (order.index(l) if l in order else len(order), l))
    lens_html = '<br>'.join(lenses)
    cameras = ', '.join(sorted({s['camera'] for s in shots if s['camera']}))
    map_html, map_row = '', ''
    if al.map:
        # dopo la frase d'apertura: la foto a tutta larghezza con il percorso disegnato sopra (trip_map.py)
        mp = al.photo(al.info['map_photo'])
        W0, H0 = Image.open(os.path.join(ROOT, mp)).size
        x0, _, x1, _ = al.map.crop(1600 * H0 / W0)
        map_html = '\n    ' + al.map.html(W0, H0, pic(mp, up, f'{MOBILE} {100 / (x1 - x0):.0f}vw, 100vw'), A.get('map_description', ''))
        map_row = f'\n      <div><dt>{T["col_map"]}</dt><dd>{A["map_credit"]}</dd></div>'
    # descrizione della copertina e riassunto per i motori di ricerca: facoltativi. Se mancano, la copertina usa la sua
    # descrizione in "alts" (o il titolo dell'album) e il riassunto è la frase d'apertura dell'album
    hero_alt = A.get('hero_alt') or A['alts'].get(al.info['hero']) or A['title']
    summary = A.get('meta_description') or short(A['lede'])
    og = (al.og, hero_alt)
    # in fondo, prima del colophon: gli altri album, per continuare a guardare senza tornare alla home
    rest = [x for x in albums if x is not al]
    others = ('\n  <nav class="more-albums" aria-label="' + T['more_albums'] + '"><h2>' + T['more_albums'] + '</h2><ul>'
              + ''.join(f'<li><a href="{href(x.slug, lang, up)}">{esc(x.texts(lang)["title"])}</a></li>' for x in rest)
              + '</ul></nav>') if rest else ''
    page = page_head(lang, f'{A["title"]} · {AUTHOR}', summary, al.slug, up, ver, year, og) + gnav(lang, al.slug, up, chbar) + f'''<header class="cover">
  <picture><img {pic(al.photo(al.info["hero"]), up, cover_sizes(hm["w"], hm["h"]))} alt="{esc(hero_alt)}" fetchpriority="high"></picture>
  <div class="cover-text">
    <h1>{esc(A["title"])}</h1>
  </div>
  <span class="cue" aria-hidden="true"></span>
</header>
<main>
  <section class="opening">
    <p class="lede">{esc(A["lede"])}</p>{map_html}
  </section>
{chapters_html}{others}
  <footer class="colophon">
    <h2>Colophon</h2>
    <dl>
      <div><dt>{T["col_photos"]}</dt><dd>{AUTHOR}</dd></div>
      <div><dt>{T["col_camera"]}</dt><dd>{cameras}</dd></div>
      <div><dt>{T["col_lenses"]}</dt><dd>{lens_html}</dd></div>
      <div><dt>{T["col_dev"]}</dt><dd>{al.info["software"]}</dd></div>{map_row}
    </dl>
    {"".join(f'<p class="copy">{esc(x)}</p>' for x in A['footer_copy'] or [f'© {year} {AUTHOR}. {T["rights"]}'])}
  </footer>
</main>
''' + LIGHTBOX.format(st=T['sens_title'], sd=T['sens_text'], sb=T['sens_show'], rotate=T['rotate'], close=T['close'], prev=T['prev_photo'], next=T['next_photo'], viewer=T['viewer'], up=up, ver=ver) + '</body>\n</html>\n'
    write(f'{OUT}/{path}index.html', page)

def places_section(lang, T, world, up, counts=None):
    """Mappa del mondo della pagina About (world_map.py): solo la mappa, senza titolo né didascalie."""
    if not world:
        return ''
    label = esc(T['places_alt'])
    return f'''  <section class="sec places" id="places" aria-label="{label}">
    <figure class="world">{world_map.svg(ROOT, world, label=label, up=up, counts=counts)}</figure>
  </section>
'''

def mail_link(big=False):
    """Email (e GitHub, se c'è) per la sezione Contact della pagina About."""
    email = CONFIG.get('email')
    links = ([f'<a href="mailto:{email}">{email}</a>'] if email else []) + \
            ([f'<a href="{CONFIG["github"]}" target="_blank" rel="noopener">GitHub</a>'] if CONFIG.get('github') else [])
    return f'<p class="about-mail">{"".join(links)}</p>' if links else ''


def footer_copy(lang, year):
    """In fondo alla home: solo il copyright (i contatti hanno la loro pagina)."""
    return f'      <p class="stage-copy">© {year} {AUTHOR}. {UI[lang]["rights"]}</p>\n'

def path_points(d, step=6.0, split=False):
    """Punti lungo un tracciato SVG (comandi M L H V C S Q Z, assoluti e relativi), uno ogni ~step unità circa.
    Con split=True: un elenco di punti per ogni sottotracciato (M … Z)."""
    toks = re.findall(r'[MmLlHhVvCcSsQqZz]|-?(?:\d+\.?\d*|\.\d+)(?:e-?\d+)?', d)
    pos, start, prev_c, i, cmd, pts = (0.0, 0.0), (0.0, 0.0), None, 0, None, []
    def curve(ctrl):
        L = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(ctrl, ctrl[1:]))
        n = max(2, int(L / step))
        for k in range(1, n + 1):
            t = k / n; u = 1 - t
            if len(ctrl) == 4:
                c = (u**3, 3*u*u*t, 3*u*t*t, t**3)
            else:
                c = (u*u, 2*u*t, t*t)
            pts.append((sum(w * q[0] for w, q in zip(c, ctrl)), sum(w * q[1] for w, q in zip(c, ctrl))))
    def line(q):
        n = max(1, int(math.hypot(q[0] - pos[0], q[1] - pos[1]) / step))
        pts.extend((pos[0] + (q[0] - pos[0]) * k / n, pos[1] + (q[1] - pos[1]) * k / n) for k in range(1, n + 1))
    while i < len(toks):
        if toks[i].isalpha():
            cmd = toks[i]; i += 1
            if cmd in 'Zz':
                line(start); pos = start; continue
        rel = cmd.islower(); c = cmd.upper(); ox, oy = pos if rel else (0.0, 0.0)
        if c == 'M':
            pos = (ox + float(toks[i]), oy + float(toks[i+1])); start = pos; i += 2; cmd = 'l' if rel else 'L'
            if split: pts.append(None)
            pts.append(pos)
        elif c == 'L':
            q = (ox + float(toks[i]), oy + float(toks[i+1])); line(q); pos = q; i += 2
        elif c in 'HV':
            v = float(toks[i]); i += 1
            q = ((pos[0] + v if rel else v), pos[1]) if c == 'H' else (pos[0], (pos[1] + v if rel else v))
            line(q); pos = q
        elif c == 'C':
            v = [float(t) for t in toks[i:i+6]]; i += 6
            p1, p2, q = (ox+v[0], oy+v[1]), (ox+v[2], oy+v[3]), (ox+v[4], oy+v[5])
            curve([pos, p1, p2, q]); prev_c = p2; pos = q; continue
        elif c == 'S':
            v = [float(t) for t in toks[i:i+4]]; i += 4
            p1 = (2*pos[0] - prev_c[0], 2*pos[1] - prev_c[1]) if prev_c else pos
            p2, q = (ox+v[0], oy+v[1]), (ox+v[2], oy+v[3])
            curve([pos, p1, p2, q]); prev_c = p2; pos = q; continue
        elif c == 'Q':
            v = [float(t) for t in toks[i:i+4]]; i += 4
            p1, q = (ox+v[0], oy+v[1]), (ox+v[2], oy+v[3]); curve([pos, p1, q]); pos = q
        prev_c = None
    if split:
        out, cur = [], None
        for q in pts:
            if q is None: cur = []; out.append(cur)
            else: (cur if cur is not None else out.append([]) or out[-1]).append(q)
        return [o for o in out if len(o) > 2]
    return pts

def inside(pt, polys):
    """Il punto è dentro la forma (regola evenodd, come nell'SVG di Affinity)?"""
    x, y, n = pt[0], pt[1], 0
    for poly in polys:
        for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
            if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
                n += 1
    return n % 2 == 1

def pen_timing(d, speed, slow):
    """Come una mano che scrive: veloce nei tratti lunghi e distesi, più lenta dove il tratto curva stretto.
    Restituisce lunghezza, durata e i fotogrammi chiave (percentuale del tempo -> lunghezza già scritta)."""
    pts = path_points(d)
    seg = [math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:])]
    ang = [0.0] + [abs(math.atan2(math.sin(t2 - t1), math.cos(t2 - t1))) for t1, t2 in
                   zip(*(lambda h: (h, h[1:]))([math.atan2(b[1] - a[1], b[0] - a[0]) for a, b in zip(pts, pts[1:])]))]
    # curvatura media su una finestra di ~60 unità, per non reagire ai piccoli spigoli dei segmenti
    win = 10
    curv = [sum(ang[max(0, k - win):k + win]) / max(1e-6, sum(seg[max(0, k - win):k + win])) for k in range(len(seg))]
    dt = [s / (speed / min(4, 1 + slow * c)) for s, c in zip(seg, curv)]     # al massimo 4 volte più lenta
    T, L = sum(dt), sum(seg)
    keys, done, el, last = [], 0.0, 0.0, -1
    for s, t in zip(seg, dt):
        el += t; done += s
        pc = round(100 * el / T)
        if pc != last and pc % 4 == 0:
            keys.append((pc, done)); last = pc
    if not keys or keys[-1][0] != 100:
        keys.append((100, L))
    return L, T, keys

SIG_PEN = 32     # larghezza della penna (unità del viewBox di firma.svg) se in Affinity il tratto è a 1 px
SVG_NS = '{http://www.w3.org/2000/svg}'

def svg_matrix(tr):
    """Matrice (a, b, c, d, e, f) di un attributo transform SVG (matrix, translate, scale, rotate)."""
    m = (1, 0, 0, 1, 0, 0)
    mul = lambda p, q: (p[0]*q[0] + p[2]*q[1], p[1]*q[0] + p[3]*q[1], p[0]*q[2] + p[2]*q[3],
                        p[1]*q[2] + p[3]*q[3], p[0]*q[4] + p[2]*q[5] + p[4], p[1]*q[4] + p[3]*q[5] + p[5])
    for name, args in re.findall(r'(matrix|translate|scale|rotate)\s*\(([^)]*)\)', tr or ''):
        v = [float(x) for x in re.split(r'[\s,]+', args.strip()) if x]
        if name == 'matrix': q = tuple(v)
        elif name == 'translate': q = (1, 0, 0, 1, v[0], v[1] if len(v) > 1 else 0)
        elif name == 'scale': q = (v[0], 0, 0, v[1] if len(v) > 1 else v[0], 0, 0)
        else:
            a = math.radians(v[0]); q = (math.cos(a), math.sin(a), -math.sin(a), math.cos(a), 0, 0)
        m = mul(m, q)
    return m

def svg_style(el):
    """Proprietà di stile di un elemento SVG: attributo style più attributi di presentazione."""
    st = {k: el.get(k) for k in ('fill', 'stroke', 'stroke-width', 'display', 'visibility') if el.get(k)}
    st.update(dict(x.split(':', 1) for x in (el.get('style') or '').replace(' ', '').split(';') if ':' in x))
    return st

def read_signature(path):
    """Legge home/firma.svg (esportata da Affinity). Restituisce viewBox, pezzi di firma, tratti di penna e se i pezzi
    sono stati assegnati a mano (livello "inchiostro").
    - pezzi: {'markup': forme SVG pronte (con le trasformazioni di Affinity), 'polys': contorni in coordinate del viewBox};
      con il livello "inchiostro" un pezzo per ogni suo elemento (gruppo o forma); altrimenti un pezzo per ogni forma piena;
    - tratti: le curve con contorno e senza riempimento (livello "penna"), nell'ordine del file:
      {'d', 'w' larghezza, 'scale' della trasformazione, 'tr' trasformazione, 'pts' punti in coordinate del viewBox}."""
    import xml.etree.ElementTree as ET
    root = ET.parse(path).getroot()
    lid = lambda el: (el.get('id') or el.get('{http://www.serif.com/}id') or '').strip().lower()
    apply = lambda m, q: (m[0]*q[0] + m[2]*q[1] + m[4], m[1]*q[0] + m[3]*q[1] + m[5])
    pieces, loose, pen = [], [], []

    def shape(el, tr):
        tag = el.tag.replace(SVG_NS, '')
        keep = {k: v for k, v in el.attrib.items() if k in
                ('d', 'cx', 'cy', 'r', 'rx', 'ry', 'x', 'y', 'width', 'height', 'points', 'x1', 'y1', 'x2', 'y2')}
        attrs = ' '.join(f'{k}="{v}"' for k, v in keep.items())
        markup = f'<g transform="{tr}"><{tag} {attrs}/></g>' if tr else f'<{tag} {attrs}/>'
        m = svg_matrix(tr)
        polys = [[apply(m, q) for q in sp] for sp in path_points(el.get('d'), 4, split=True)] if tag == 'path' else []
        return markup, polys

    def walk(el, tr, layer, piece):
        st = svg_style(el)
        if st.get('display') == 'none' or st.get('visibility') == 'hidden':
            return
        tr = (tr + ' ' + (el.get('transform') or '')).strip()
        tag = el.tag.replace(SVG_NS, '')
        if tag in ('g', 'svg'):
            name = lid(el)
            if name in ('penna', 'inchiostro') and layer is None:
                if name == 'inchiostro':
                    for child in el:                   # ogni elemento del livello è un pezzo
                        piece_ = {'markup': '', 'polys': []}; pieces.append(piece_)
                        walk(child, tr, 'inchiostro', piece_)
                    return
                layer = name
            for child in el:
                walk(child, tr, layer, piece)
            return
        if tag not in ('path', 'rect', 'circle', 'ellipse', 'polygon', 'polyline', 'line'):
            return
        filled = st.get('fill', 'black') != 'none'
        stroked = st.get('stroke', 'none') != 'none'
        if layer == 'penna' or (not filled and stroked):
            if tag == 'path' and stroked:
                w = float(re.sub(r'[a-z]+$', '', st.get('stroke-width', '1')) or 1)
                m = svg_matrix(tr)
                pen.append({'d': el.get('d'), 'w': w if w >= 8 else SIG_PEN, 'scale': math.sqrt(abs(m[0]*m[3] - m[1]*m[2])) or 1,
                            'tr': tr, 'pts': [apply(m, q) for q in path_points(el.get('d'), 4)]})
        elif filled:
            markup, polys = shape(el, tr)
            if piece is not None:
                piece['markup'] += markup; piece['polys'] += polys
            else:
                loose.append({'markup': markup, 'polys': polys})

    walk(root, '', None, None)
    explicit = [p for p in pieces if p['markup']]
    return root.get('viewBox'), (explicit or loose), pen, bool(explicit)

def near(pt, polys, tol):
    """Il punto è dentro la forma o a meno di tol dal suo bordo?"""
    if inside(pt, polys):
        return True
    x, y, t2 = pt[0], pt[1], tol * tol
    for poly in polys:
        for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
            dx, dy = x2 - x1, y2 - y1
            u = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / (dx * dx + dy * dy or 1)))
            if (x1 + u * dx - x) ** 2 + (y1 + u * dy - y) ** 2 <= t2:
                return True
    return False

SIG_NEAR = 10      # la penna "passa" in un pezzo se ci passa dentro o a meno di 10 unità dal suo bordo
SIG_MARGIN = 12    # il finestrino si allarga di poco prima e dopo ogni passaggio
SIG_RUN = 45       # un passaggio più corto di così (in unità del disegno) è un incrocio, non un tratto che percorre il pezzo

def assign_pieces(pieces, pen, explicit):
    """A quale tratto di penna appartiene ogni pezzo di firma, quando compare e con che larghezza di penna.
    Si guarda l'inchiostro, non la penna: ogni punto dell'inchiostro va al tratto di penna più vicino. Un pezzo appartiene
    al tratto (o ai tratti, se la penna è spezzata proprio lì) a cui va almeno il 20% del suo inchiostro; gli altri
    tratti non lo scoprono mai, nemmeno dove lo incrociano. Per ogni tratto proprietario si calcolano il "finestrino"
    (da quale a quale punto del tratto la penna disegna quel pezzo) e la larghezza che copre tutto il suo inchiostro:
    il pezzo compare per intero, solo mentre il suo tratto ci passa.
    Restituisce, per ogni pezzo, [(tratto, [(da, a), …], larghezza)], in lunghezza lungo il tratto."""
    STEP, CELL = 3.0, 24.0
    pts, grid = [], {}                              # punti di tutte le penne: (x, y, tratto, lunghezza percorsa)
    for k, t in enumerate(pen):
        acc = 0.0
        for n, q in enumerate(t['pts']):
            if n: acc += math.hypot(q[0] - t['pts'][n-1][0], q[1] - t['pts'][n-1][1]) / t['scale']
            pts.append((q[0], q[1], k, acc))
    for n, q in enumerate(pts):
        grid.setdefault((int(q[0] // CELL), int(q[1] // CELL)), []).append(n)

    def nearest(x, y, only=None):
        """Punto di penna più vicino (eventualmente solo del tratto `only`): (distanza, indice)."""
        cx, cy, r, best = int(x // CELL), int(y // CELL), 0, None
        while True:
            for gx in range(cx - r, cx + r + 1):
                for gy in range(cy - r, cy + r + 1):
                    if max(abs(gx - cx), abs(gy - cy)) != r:
                        continue
                    for n in grid.get((gx, gy), ()):
                        if only is not None and pts[n][2] != only:
                            continue
                        d = (pts[n][0] - x) ** 2 + (pts[n][1] - y) ** 2
                        if best is None or d < best[0]:
                            best = (d, n)
            if best is not None and (r * CELL) ** 2 > best[0] or r > 200:
                return (math.sqrt(best[0]), best[1]) if best else (1e9, None)
            r += 1

    out = []
    for j, pc in enumerate(pieces):
        if not pc['polys']:
            out.append([]); continue                # forma non leggibile: compare con il finale
        xs = [q[0] for poly in pc['polys'] for q in poly]; ys = [q[1] for poly in pc['polys'] for q in poly]
        # campioni dell'inchiostro del pezzo: una griglia fitta dentro la forma, più i punti del contorno
        samples = [(x0 * STEP, y0 * STEP) for x0 in range(int(min(xs) // STEP), int(max(xs) // STEP) + 2)
                   for y0 in range(int(min(ys) // STEP), int(max(ys) // STEP) + 2) if inside((x0 * STEP, y0 * STEP), pc['polys'])]
        samples += [q for poly in pc['polys'] for q in poly[::2]]
        if explicit and j < len(pen):
            owners = [j]
        else:
            votes = {}
            for x, y in samples:
                d, n = nearest(x, y)
                if n is not None:
                    votes[pts[n][2]] = votes.get(pts[n][2], 0) + 1
            if not votes:
                out.append([]); continue
            top = max(votes.values())
            owners = [k for k, v in votes.items() if v >= 0.2 * sum(votes.values()) or v == top]
        # ogni campione va al proprietario più vicino; da lì finestrino e larghezza
        per = {k: [] for k in owners}
        for x, y in samples:
            best = None
            for k in owners:
                dd, nn = nearest(x, y, k)
                if nn is not None and (best is None or dd < best[0]):
                    best = (dd, nn, k)
            if best:
                per[best[2]].append((pts[best[1]][3], best[0]))
        res = []
        for k in owners:
            if not per[k]:
                continue
            ss = sorted(v[0] for v in per[k])
            # passaggi separati (il tratto passa nel pezzo in due momenti distanti): un finestrino per ciascuno
            wins, a, b = [], ss[0], ss[0]
            for v in ss[1:]:
                if v - b > 60 / pen[k]['scale']:
                    wins.append((a, b)); a = v
                b = v
            wins.append((a, b))
            m = SIG_MARGIN / pen[k]['scale']
            wins = [(max(0.0, a - m), b + m) for a, b in wins]
            width = 2 * max(v[1] for v in per[k]) + 4 * STEP
            res.append((k, wins, min(width, 90)))
        out.append(res)
    return out

def window_path(t, d0, d1):
    """Il pezzo del tratto t tra le lunghezze d0 e d1 (unità della penna), come linea spezzata nel viewBox."""
    out, acc, prev = [], 0.0, None
    for q in t['pts']:
        if prev is not None:
            step = math.hypot(q[0] - prev[0], q[1] - prev[1]) / t['scale']
            nxt = acc + step
            for edge in (d0, d1):                # punti esatti di inizio e fine, a metà di un segmento
                if acc < edge < nxt:
                    f = (edge - acc) / step
                    out.append((prev[0] + f * (q[0] - prev[0]), prev[1] + f * (q[1] - prev[1]), edge))
            acc = nxt
        out.append((q[0], q[1], acc))
        prev = q
    pts = [(x, y) for x, y, a in out if d0 <= a <= d1]
    if not pts:                                  # finestrino oltre la fine del tratto: l'ultimo punto
        pts = [t['pts'][-1]]
    if len(pts) == 1:
        pts = pts * 2
    return 'M' + ' L'.join(f'{x:.1f},{y:.1f}' for x, y in pts)


def signature():
    """Nome in copertina nella home: la firma (home/firma.svg, esportata da Affinity) che si scrive da sola.
    Nel file: la firma, fatta di forme piene, e il livello "penna" con i tratti ripassati sopra la firma (contorno senza
    riempimento), nell'ordine e nella direzione in cui si scrive. I tratti diventano maschere che style.css fa scorrere
    uno dopo l'altro: la firma compare dove passa la penna.
    Se la firma è tagliata in pezzi (col Coltello, dove si passa da un tratto all'altro e agli incroci), ogni pezzo
    viene assegnato al tratto che lo attraversa e compare solo quando la penna ci passa: agli incroci non compare
    niente in anticipo. Conta solo l'ordine (e la direzione) dei tratti nel livello "penna"; i pezzi possono stare in
    qualunque ordine, anche in un livello "inchiostro".
    Il nome resta come testo nascosto per i motori di ricerca e i lettori di schermo. Senza la firma: il nome scritto."""
    svg_path = os.path.join(ROOT, 'home', 'firma.svg')
    if not os.path.exists(svg_path):
        return esc(AUTHOR)
    box, pieces, pen, explicit = read_signature(svg_path)
    ink = ''.join(p['markup'] for p in pieces)
    head = f'<span class="vh">{esc(AUTHOR)}</span><svg class="sig" viewBox="{box}" aria-hidden="true">'
    if not pen:                                  # niente livello "penna": firma ferma
        return f'{head}{ink}</svg>'
    # ogni pezzo va ai tratti che gli passano dentro (per posizione: l'ordine dei pezzi non conta)
    owners = assign_pieces(pieces, pen, False) if len(pieces) > 1 else None
    # velocità della penna nei tratti dritti (unità del disegno al secondo), quanto rallenta nelle curve strette,
    # pausa quando si stacca
    speed, slow, lift = 11000, 250, .06
    t, frames, strokes = 0.0, '', []
    end = None
    for k, p in enumerate(pen):                  # ogni tratto parte quando finisce il precedente
        # pausa solo se la penna si stacca davvero: un tratto che riparte dove finiva il precedente prosegue subito
        if end is not None and math.hypot(p['pts'][0][0] - end[0], p['pts'][0][1] - end[1]) < 20:
            t -= lift
        end = p['pts'][-1]
        L, T, keys = pen_timing(p['d'], speed / p['scale'], slow)
        p['len'] = L
        n = L + 2
        frames += f'@keyframes sig{k}{{0%{{stroke-dashoffset:{n:.0f}}}' + ''.join(f'{pc}%{{stroke-dashoffset:{n - s:.0f}}}' for pc, s in keys) + '}'
        w = p['w']
        # estremi tondi: per i tratti brevissimi (il puntino) e sempre con la firma a pezzi (gli incroci li gestiscono i
        # finestrini, e dove un tratto riparte in un'altra direzione non resta un cuneo scoperto)
        cap = ' stroke-linecap="round"' if L * p['scale'] < 100 or len(pieces) > 1 else ''
        # pathLength: la lunghezza la decidiamo noi, così ogni browser misura il tratteggio nelle stesse unità
        # (Safari misura le curve un po' più lunghe: senza, la fine dei tratti lunghi restava scoperta)
        el = (f'<path d="{p["d"]}" pathLength="{L:.1f}" stroke-width="{w:g}"{cap} '
              f'style="--l:{n:.0f};--d:{t:.2f}s;--t:{T:.2f}s;--k:sig{k}"/>')
        strokes.append((f'<g transform="{p["tr"]}">{el}</g>' if p['tr'] else el, w, n))
        t += T + lift
    if owners:
        body = ''
        for j, (pc, own) in enumerate(zip(pieces, owners)):
            parts = ''
            for k, win, pw in own:               # il tratto proprietario, solo nel suo finestrino e con la sua larghezza
                el, w, n = strokes[k]
                w = pw
                el = re.sub(r'stroke-width="[^"]*"', f'stroke-width="{pw:.0f}"', el, count=1)
                anim = f'<g class="sig-pen">{el}</g>'
                if win:                          # visibile solo nei finestrini, buio nel resto
                    # ogni finestrino è il pezzo di tratto tra due lunghezze, disegnato come linea fissa (punti già
                    # calcolati, coordinate del viewBox) con estremi tondi: niente tratteggio, che Safari misura a modo suo
                    sc = pen[k]['scale']
                    wp = ''.join(f'<path d="{window_path(pen[k], d0, d1)}" fill="none" stroke="#fff" '
                                 f'stroke-width="{(w + 8) * sc:.1f}" stroke-linecap="round" stroke-linejoin="round"/>'
                                 for d0, d1 in win)
                    body += f'<mask id="sig-w{j}-{k}" maskUnits="userSpaceOnUse">{wp}</mask>'
                    anim = f'<g mask="url(#sig-w{j}-{k})">{anim}</g>'
                parts += anim
            if parts:
                body += f'<mask id="sig-m{j}" maskUnits="userSpaceOnUse">{parts}</mask><g mask="url(#sig-m{j})">{pc["markup"]}</g>'
    else:
        body = (f'<mask id="sig-pen" maskUnits="userSpaceOnUse"><g class="sig-pen">{"".join(e for e, _, _ in strokes)}</g></mask>'
                f'<g mask="url(#sig-pen)">{ink}</g>')
    # alla fine la firma intera compare sopra in dissolvenza: copre gli eventuali bordini che la penna non ha raggiunto
    head = head.replace('class="sig"', f'class="sig" style="--end:{t:.2f}s"')
    return f'{head}<style>{frames}</style>{body}<g class="sig-full">{ink}</g></svg>'

def render_home(albums, lang, meta, ver):
    T = HOME_UI[lang]
    path = page_path(HOME, lang)
    up = '../' * path.count('/')
    year = max([al.info['year'] for al in albums] + [datetime.date.today().year])   # © mai indietro rispetto all'anno in corso
    cover = CONFIG['home_cover']
    cover_dims = {k: Image.open(os.path.join(ROOT, v)).size for k, v in cover.items()}
    cards, bgs = [], []
    for k, al in enumerate(albums):
        A = al.texts(lang)
        # elenco dei titoli; quello acceso (puntatore sopra o, sul telefono, toccato) fa comparire dietro a tutto schermo
        # la foto d'anteprima dell'album ("preview" in structure.json, diversa dalla copertina dell'album)
        hero = al.photo(al.info.get("preview", al.info["hero"]))
        size = Image.open(os.path.join(ROOT, hero)).size
        # "preview_flip": true in structure.json specchia l'anteprima con lo schermo in orizzontale (per liberare il lato dei titoli);
        # "preview_focus": [x, y] (tra 0 e 1) è il punto da tenere al centro con lo schermo in verticale, dove la foto è tagliata ai lati
        cls = 'flip' if al.info.get('preview_flip') else ''
        focus = ''
        if al.info.get('preview_focus'):
            ar, r = size[0] / size[1], 390 / 844          # formato della foto e di un telefono in verticale
            fx = al.info['preview_focus'][0]
            focus = f' style="--fx:{100 * min(1, max(0, (fx * ar - r / 2) / (ar - r))):.0f}%"' if ar > r else ''
        # senza mouse (telefono, tablet), sotto il titolo acceso compare "View album", il link per aprirlo
        cards.append(f'''      <li><a class="alb" data-k="{k}" href="{href(al.slug, lang, up)}">{esc(A["title"])}</a><a class="alb-info" href="{href(al.slug, lang, up)}" tabindex="-1"><span>{T["album_open"]}</span></a></li>
''')
        flip = f' class="{cls}"' if cls else ''
        bgs.append(f'''      <img{flip}{focus} {pic(hero, up, cover_sizes(*size))} alt="" loading="lazy" decoding="async">
''')
    page = page_head(lang, f'{AUTHOR} · {T["home_title"]}', T['home_desc'].format(author=AUTHOR), HOME, up, ver, year) + gnav(lang, HOME, up) + f'''<main>
  <header class="cover">
    <picture>
      <source media="(orientation: portrait)" srcset="{", ".join(f"{up}{url(p)} {w}w" for w, p in WEB[cover["portrait"]])}" sizes="{cover_sizes(*cover_dims["portrait"])}">
      <img {pic(cover["landscape"], up, cover_sizes(*cover_dims["landscape"]))} alt="{esc(T["home_alt"])}" fetchpriority="high">
    </picture>
    <div class="cover-text"><h1>{signature()}</h1></div>
    <span class="cue" aria-hidden="true"></span>
  </header>
  <section class="statement"><p>{esc(T["home_sub"])}</p></section>
  <section class="sec stage" id="albums">
    <div class="stage-bg" aria-hidden="true">
{"".join(bgs)}    </div>
    <div class="stage-list">
      <div class="sec-head"><h2>{T["albums_h"]}</h2></div>
      <ul class="albums">
{"".join(cards)}      </ul>
    </div>
    <div class="stage-foot">
{footer_copy(lang, year)}    </div>
  </section>
</main>
''' + '''<script>document.addEventListener('contextmenu',function(e){if(e.target.tagName==='IMG')e.preventDefault();});</script>
</body>
</html>
'''
    write(f'{OUT}/{path}index.html', page)

def render_about(albums, lang, ver, world, counts):
    """Pagina About: qualche riga su di me e la mappa dei posti in cui ho fotografato (i contatti hanno una pagina a sé)."""
    T = ABOUT_UI[lang]
    path = page_path(ABOUT, lang)
    up = '../' * path.count('/')
    year = max([al.info['year'] for al in albums] + [datetime.date.today().year])   # © mai indietro rispetto all'anno in corso
    text = ''.join(f'<p>{esc(p)}</p>' for p in T['about_text'])
    page = page_head(lang, f'{T["about_title"]} · {AUTHOR}', T['about_desc'].format(author=AUTHOR), ABOUT, up, ver, year) + gnav(lang, ABOUT, up) + f'''<main>
  <section class="sec about-intro">
    <div class="sec-head"><h1>{esc(T["about_h"])}</h1></div>
    <div class="about-text">{text}</div>
  </section>
{places_section(lang, T, world, up, counts)}  <section class="sec about-end"><p class="about-copy">© {year} {AUTHOR}. {UI[lang]["rights"]}</p></section>
</main>
</body>
</html>
'''
    write(f'{OUT}/{path}index.html', page)

def render_contact(albums, lang, ver):
    """Pagina Contact: titolo, una riga, l'indirizzo email (e GitHub, se c'è) e il copyright."""
    T = CONTACT_UI[lang]
    path = page_path(CONTACT, lang)
    up = '../' * path.count('/')
    year = max([al.info['year'] for al in albums] + [datetime.date.today().year])   # © mai indietro rispetto all'anno in corso
    page = page_head(lang, f'{T["contact_title"]} · {AUTHOR}', T['contact_desc'].format(author=AUTHOR), CONTACT, up, ver, year) + gnav(lang, CONTACT, up) + f'''<main>
  <section class="sec about-contact">
    <div class="sec-head"><h1>{esc(T["contact_h"])}</h1></div>
    <p class="about-text">{esc(T["contact_line"])}</p>
    {mail_link(big=True)}
    <p class="about-copy">© {year} {AUTHOR}. {UI[lang]["rights"]}</p>
  </section>
</main>
</body>
</html>
'''
    write(f'{OUT}/{path}index.html', page)

def render_sitemap(albums):
    """sitemap.xml e robots.txt nella radice: l'elenco delle pagine per i motori di ricerca, con la data dell'ultima
    generazione. robots.txt qui serve solo a indicare la sitemap: il sito sta in una sottocartella di github.io, quindi
    la sitemap va segnalata a mano su Google Search Console."""
    today = datetime.date.today().isoformat()
    pages = [(HOME, today), (ABOUT, today), (CONTACT, today)] + [(al.slug, today) for al in albums]
    rows = ''.join(f'  <url><loc>{SITE_URL}{page_path(pg, l)}</loc><lastmod>{d}</lastmod></url>\n' for pg, d in pages for l in LANGS)
    write(f'{OUT}/sitemap.xml', f'<?xml version="1.0" encoding="UTF-8"?>\n'
          f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{rows}</urlset>\n')
    write(f'{OUT}/robots.txt', f'User-agent: *\nAllow: /\n\nSitemap: {SITE_URL}sitemap.xml\n')

def render_404(albums, ver):
    """404.html nella radice: GitHub Pages la mostra per ogni indirizzo che non esiste. Può comparire a qualsiasi
    profondità, quindi i collegamenti partono dalla radice del sito (il percorso di site_url), non da '../'."""
    lang = MAIN
    T = UI[lang]
    from urllib.parse import urlparse
    up = urlparse(SITE_URL).path or '/'
    year = max([al.info['year'] for al in albums] + [datetime.date.today().year])
    links = ''.join(f'<li><a href="{href(al.slug, lang, up)}">{esc(al.texts(lang)["title"])}</a></li>' for al in albums)
    page = page_head(lang, f'{T["nf_title"]} · {AUTHOR}', T['nf_text'], HOME, up, ver, year).replace(
        '<meta name="robots" content="noai, noimageai">', '<meta name="robots" content="noindex, noai, noimageai">') + gnav(lang, HOME, up).replace('href="#albums"', f'href="{up}#albums"').replace(' aria-current="page"', '') + f'''<main>
  <section class="sec about-contact">
    <div class="sec-head"><h1>{esc(T["nf_title"])}</h1></div>
    <p class="about-text">{esc(T["nf_text"])}</p>
  </section>
  <nav class="more-albums" aria-label="{T["albums_nav"]}"><ul>{links}</ul></nav>
  <section class="sec about-end"><p class="about-copy">© {year} {AUTHOR}. {T["rights"]}</p></section>
</main>
</body>
</html>
'''
    write(f'{OUT}/404.html', page)

def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, 'w', encoding='utf-8').write(text)

def build():
    albums = [Album(slug) for slug in CONFIG['albums']]
    paths = {al.photo(n) for al in albums for n in al.names}
    WEB.update(images.build(list(paths) + list(CONFIG['home_cover'].values()), ROOT))
    with ThreadPoolExecutor(8) as ex:
        meta = dict(ex.map(process, sorted(paths)))
    for al in albums:
        al.arrange(meta)
        # anteprima per la condivisione: "og" in structure.json (altrimenti la copertina), "og_focus" per spostare il ritaglio
        al.og = make_og(al.photo(al.info.get('og', al.info['hero'])), f'{al.slug}/og.jpg', al.info.get('og_focus', (0.5, 0.5)))
    ver = hashlib.md5(b''.join(open(f'{COMMON}/{f}','rb').read() for f in ('style.css', 'album.js', 'site.js'))).hexdigest()[:8]
    # luoghi per la mappa della pagina About: database della libreria Foto (solo sul Mac) + GPS delle foto degli album
    extra = [meta[al.photo(n)]['gps'] for al in albums for n in al.names if meta[al.photo(n)]['gps']]
    db = CONFIG.get('places_db', 'places/foto_geo.sqlite')
    world = world_map.load_places(ROOT, db, 'about/places.json', extra)
    counts = world_map.photo_counts(ROOT, db)          # solo sul Mac, non pubblicato: serve a ordinare i nomi della mappa
    print(f'mappa del mondo (pagina About): {len(world)} luoghi')
    for lang in LANGS:
        for al in albums:
            render_album(al, lang, meta, ver, albums)
        render_home(albums, lang, meta, ver)
        render_about(albums, lang, ver, world, counts)
        render_contact(albums, lang, ver)
    render_404(albums, ver)
    render_sitemap(albums)
    for al in albums:
        print(f'{al.slug}: {len(al.names)} foto, {len(al.chapters)} capitoli')
    print('lingue:', ', '.join(LANGS))

if __name__ == '__main__':
    build()
