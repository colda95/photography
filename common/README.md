# Come è fatto il sito

## Struttura

```
index.html                  home (deve stare qui: è la pagina d'ingresso del sito)
home/
  photos/landscape.jpg      foto di copertina della home su computer (orizzontale, 2880 px)
  photos/portrait.jpg       foto di copertina della home su telefono (verticale, 2880 px)
  photos/web/               copie leggere generate dalla build (non toccare)
  texts/it.json, en.json    testi della home
album/usa-2026/             un album: tutto quello che lo riguarda sta qui (gli album stanno tutti in album/)
  index.html                pagina dell'album
  photos/1-grand-canyon/    foto originali del capitolo 1, JPEG da 2880 px (da qui si leggono anche i dati di scatto)
  photos/2-antelope-canyon/ … una cartella per capitolo; solo sul Mac, non su GitHub
  photos/web/               copie in più misure, generate dalla build (non toccare)
  texts/it.json, en.json    titolo, introduzioni, didascalie, descrizione e crediti della mappa
  structure.json            foto di copertina e d'anteprima, impaginazione dei capitoli (facoltativa)
  map/                      facoltativa: la strada (un file .gpx) e le tappe (stops.json: nome, latitudine, longitudine)
common/
  style.css                 stile di tutte le pagine (colori, testi, animazioni)
  site.js                   animazioni e barra di navigazione, su tutte le pagine
  album.js                  foto a schermo intero negli album
  og-red-earth.jpg          immagine mostrata quando si condivide un link del sito
  config.json               autore, indirizzo, email, GitHub, lingue, elenco degli album, foto di copertina della home, obiettivi
  texts/it.json, en.json    testi comuni: menu, pulsanti, colophon
  code/                     i programmi che generano le pagine
```

Le pagine `index.html` sono generate: non si modificano a mano (se lo fai, vedi `import_texts.py` sotto).

## Aggiungere un album

1. Crea in `album/` una cartella con un nome breve, in inglese e senza spazi, che sarà anche l'indirizzo: per esempio `album/iceland-2027/` → `…/album/iceland-2027/`.
2. Esporta le foto da Lightroom in JPEG da 2880 px sul lato lungo e mettile in `album/iceland-2027/photos/`, una cartella per capitolo: `1-reykjavik/`, `2-costa-sud/`, … Il numero davanti dà l'ordine dei capitoli e li collega ai testi; il resto del nome serve solo a te. Dentro un capitolo le foto vanno in ordine di scatto. Per spostare una foto in un altro capitolo basta spostare il file; per toglierla, toglila dalla cartella. Le versioni leggere per il web le crea la build.
3. Scrivi `album/iceland-2027/structure.json` (puoi copiare quello di `album/usa-2026`): foto d'apertura dell'album (`hero`), foto che compare a tutto schermo dietro il titolo dell'album nella home (`preview`, meglio diversa da `hero`; con `"preview_flip": true` compare specchiata con lo schermo in orizzontale, e `"preview_focus": [x, y]` è il punto da tenere al centro con lo schermo in verticale), foto di sfondo della mappa del percorso (`map_photo`, facoltativa: non compare tra le foto dei capitoli), anno, software. Facoltativi: `og`, la foto che compare quando si condivide il link dell'album (se manca, `hero`), e `og_focus` (`[x, y]` tra 0 e 1) per spostare il ritaglio 1200×630, che la build salva in `album/<nome>/og.jpg`. Le foto di ogni capitolo vanno in ordine di scatto (se data e ora di una foto sono sbagliate, si correggono con `"dates": {"nome-foto": "2026-08-11 22:59"}`); con `"last": ["nome-foto", …]` le foto indicate vanno invece in fondo al loro capitolo, nell'ordine scritto. Sono impaginate con un ritmo editoriale: orizzontali in coppia, verticali a gruppi di tre, foto dal formato 2:1 in su (panorami) da sole (un'orizzontale e una verticale rimaste sole e vicine si affiancano; una verticale sola accanto a una coppia di orizzontali si prende la più vicina), in ordine di scatto (per completare una riga una foto può essere anticipata al massimo di due posti); le orizzontali sole occupano tutta la larghezza, le righe con verticali non sono più alte dell'86% dello schermo, e sul telefono c'è una foto per riga. Con `"gallery": "compact"` l'album usa righe fitte di 2–3 foto, con `"gallery": "classic"` l'impaginazione classica (ed eventuale `layout` scritto a mano). Nei testi dell'album (`texts/<lingua>.json`) titolo e didascalia di ogni foto sono facoltativi: in `"captions"` scrivi `["Titolo.", "Didascalia"]`, `["Titolo.", ""]` o niente; sotto ogni foto ci sono data, ora e coordinate, mentre i dati di scatto si vedono solo aprendo la foto a schermo intero (per chi usa un lettore di schermo vale il nome del capitolo con la data). Facoltativi, e si possono anche cancellare: `"hero_alt"` (descrizione della copertina per lettori di schermo e motori di ricerca; se manca si usa quella in `"alts"`, o il titolo dell'album), `"meta_description"` (il riassunto che Google mostra nei risultati; se manca si usa la frase d'apertura `"lede"`) e `"alts"` (descrizioni delle singole foto; se mancano: nome del capitolo e data). I testi sfusi vanno in `"notes"`, `{"<nome della foto>": "testo"}`: il testo compare tra le righe di foto, subito dopo quella foto (la riga si chiude lì); per metterlo invece subito prima di una foto si usa `"notes_before"`, nello stesso modo, allineato a sinistra e largo come il titolo del capitolo.
   L'impaginazione (`layout`) è facoltativa: un capitolo che non c'è viene impaginato in automatico (orizzontali alternate fra una grande e due affiancate, verticali a coppie o accanto a un'orizzontale). Per curarne uno a mano scrivi i suoi blocchi sotto il suo numero, per esempio `"layout": {"2": [...]}`.
   Blocchi: `["wide", foto]` (a tutta larghezza; `"full"` è lo stesso), `["group", [foto, foto, …]]`, `["offset", principale, laterale, invertito]`. Le foto della cartella che non metti nei blocchi vengono aggiunte in automatico in fondo al capitolo.
4. Copia `album/usa-2026/texts/en.json` e scrivi titolo, frase d'apertura, i testi dei capitoli (titolo e introduzione) (chiave: il numero della cartella) e le didascalie (una per foto, con il nome del file come chiave). Se manca qualcosa la build lo segnala ma genera comunque la pagina: un capitolo senza testi prende il titolo dal nome della cartella.
5. Aggiungi `"iceland-2027"` in `albums` dentro `common/config.json`: l'ordine è quello della home.
6. Mappa del percorso (facoltativa). Struttura di ogni album: copertina, frase d'apertura, foto a tutta larghezza con il percorso disegnato sopra (se c'è), poi i capitoli. Per averla:
   - esporta la strada da GraphHopper Maps (graphhopper.com/maps, pulsante GPX) e mettila in `map/` (se ci sono più .gpx si usa il più recente);
   - scrivi le tappe in `map/stops.json` (nome, latitudine, longitudine, in ordine di viaggio): i punti vanno sulla strada e i nomi si dispongono da soli;
   - in `structure.json`: `map_photo` (la foto di sfondo, con molto cielo calmo nella parte alta; non compare tra le foto dei capitoli). Il percorso si mette da solo nel cielo, in alto al centro; solo se una foto lo richiede si può spostare con `map_box` (`[sinistra, alto, destra, basso]` in frazioni della foto);
   - nei testi: `map_description` (descrizione per chi non vede la mappa) e `map_credit` (nel colophon: "Roads: © OpenStreetMap contributors, via GraphHopper").
   La strada si disegna dal primo all'ultimo punto del .gpx e ogni tappa compare quando la linea ci passa; la foto sfuma nel nero in alto e in basso. Sul telefono si vede solo la parte della foto attorno al percorso, con i nomi più grandi. Senza questi dati la pagina esce senza mappa.
7. Rigenera.

## Testi e lingue

- Il sito è in inglese, che è l'unica lingua in `languages` dentro `common/config.json`. I titoli degli album possono restare in italiano: si scrivono come preferisci in `album/<album>/texts/en.json`.
- Per correggere un testo, modifica il JSON e rigenera. Le didascalie sono legate al nome della foto, i capitoli al loro numero.
- I testi italiani (`texts/it.json` in `common/`, `home/` e negli album) restano conservati ma non vengono usati. Per riattivare l'italiano, aggiungi `"it"` in `languages`: la prima lingua dell'elenco sta nella radice del sito, le altre in una sottocartella, e compaiono il selettore di lingua e il passaggio automatico in base al browser.
- Email (nella sezione Contact della pagina About e nella riga in fondo alla home): scrivila in `email` dentro `common/config.json` (vuota = non mostrata).

## Animazioni

Tutte le animazioni usano la stessa curva e le stesse durate, definite in cima a `common/style.css` (`--ease`, `--t-in`, `--t-hover`, `--rise`): cambiandole lì cambiano su tutto il sito. Chi ha attivato "Riduci movimento" sul proprio dispositivo vede le pagine ferme.

## Comandi

Serve Python 3 con Pillow (`pip3 install Pillow`). Dalla cartella principale del sito:

```
python3 common/code/build_site.py                  # rigenera tutte le pagine
python3 -m http.server 8000                          # anteprima su http://localhost:8000
python3 common/code/import_texts.py usa-2026      # solo se hai corretto a mano l'HTML dell'album
```

## Controllo dell'impaginazione

Prima di pubblicare: `python3 common/code/check_layout.py`. Apre ogni pagina come la vedrebbero un iPhone (verticale e orizzontale), un tablet, un portatile e uno schermo grande, e segnala qualunque elemento esca dai bordi o testo non allineato agli altri. Serve una volta sola: `pip3 install playwright && python3 -m playwright install chromium`.

Le regole che tengono l'impaginazione robusta stanno in `common/style.css`: tutte le pagine usano la stessa colonna, gli stessi stili per titoli e testi (sempre allineati a sinistra, su tutta la larghezza), e nessun elemento dentro la pagina può diventare più largo dello spazio disponibile.

## Mappa dei luoghi (home)

I contatti hanno una pagina a sé (`contact/`, testi in `contact/texts/`), raggiungibile dal menu in alto a sinistra insieme a Home, Albums e About.

La pagina About (`about/`, testi in `about/texts/`) mostra, sotto qualche riga su di me, una mappa del mondo con i posti in cui ho fotografato: coste sottili, un punto per zona e alcuni nomi (`common/code/world_map.py`). La build la disegna come immagine in più larghezze, `about/world-<larghezza>.png` (da pubblicare insieme al resto): il browser sceglie quella adatta allo schermo. È statica: quando compare, parte dal nero e un'onda invisibile che nasce da Roma (`ORIGIN`) la scopre, con coste, punti e nomi.
- I luoghi vengono da `places/foto_geo.sqlite`, creato da `places/foto_geo.py` a partire dalla libreria Foto, più le coordinate GPS delle foto degli album. Per aggiornarli: `python3 places/foto_geo.py sync`, poi rigenera il sito.
- La terra è una griglia di puntini grigi, uno ogni `DOT_KM` km (85); si accendono in bianco quelli entro `LIT_KM` km (80) da un luogo. Ogni luogo accende comunque il puntino più vicino, così restano visibili anche isole piccole e coste frastagliate (Creta, Kuwait…).
- La mappa mostra solo l'area dei luoghi, che stanno sempre nella parte nitida, fuori dalle sfumature dei bordi (`PAD_DEG`, `CLEAR`, `EDGE_X`, `EDGE_Y`): con luoghi nuovi si allarga da sola. È uguale su computer e telefono: sempre larga quanto la pagina.
- Nomi sulla mappa: `about/place-names.json`. I punti con `"show": true` hanno il nome e stanno fissi nelle coordinate scritte (raccolgono i luoghi attorno); per aggiungere un nome scrivi nome, latitudine, longitudine e `"show": true`. Gli altri punti si formano da soli dove ci sono luoghi, senza nome. Per proporre i nomi dei punti nuovi serve `pip3 install reverse_geocoder geonamescache` (facoltativo).
- Due punti non si toccano mai: tra due punti resta almeno mezzo raggio di vuoto (`GAP`). Se due punti sono troppo vicini, resta quello con il nome o, tra due senza nome, il più fotografato. Sul telefono i punti sono più grandi, quindi lì se ne vedono meno.
- Privacy: prima di disegnare, ogni luogo viene arrotondato a una griglia di 10 km (`GRID_KM`), così nella pagina non finiscono coordinate esatte; le date non si usano. Su GitHub va solo `about/places.json` (i luoghi arrotondati); la cartella `places/` resta solo sul Mac (`.gitignore`). Se il database non c'è, la build usa `about/places.json`.
- La terra viene da `common/world.json` (Natural Earth 1:50m, pubblico dominio, semplificata).

## Regole da ricordare

- Compaiono sul sito tutte e sole le foto nelle cartelle dei capitoli. Una cartella che non inizia con un numero viene ignorata, e la build lo segnala.
- Foto leggere: per ogni originale la build crea in `photos/web/` copie larghe 1600 e 2880 px (`common/code/images.py`): la 2880 è l'originale identico, le altre sono JPEG ad alta qualità (90, colore 4:4:4) con una nitidezza leggera dopo il ridimensionamento. Niente WebP: a parità di peso spiana la grana delle foto. Ogni pagina lascia scegliere al browser la più piccola che basta per lo schermo; a schermo intero si apre la più grande. Le copie si rifanno solo se l'originale cambia, e quelle che non servono più vengono cancellate. Vanno pubblicate su GitHub insieme al resto.
- Le foto originali (le cartelle dei capitoli in `*/photos/` e le copertine `home/photos/*.jpg`) restano solo sul Mac: sono escluse da GitHub (`.gitignore`), dove vanno solo le copie in `photos/web/`. Servono per rigenerare il sito, quindi tienine una copia di sicurezza (Time Machine, disco esterno o cloud).
- Dopo aver modificato `style.css` o `album.js`, rigenera: le pagine li richiamano con un numero di versione calcolato dal loro contenuto.
- Foto a tutto schermo (copertine, anteprime degli album nella home): quando il formato della finestra è diverso da quello della foto, la foto si taglia sempre attorno al centro, in parti uguali sopra e sotto (o ai lati). Eccezioni: la mappa del percorso, che si taglia solo in fondo per non perdere mai il percorso (in alto), e quelle chieste in structure.json: `preview_focus` per le anteprime con lo schermo in verticale e `og_focus` per l'anteprima di condivisione.
- Telefono, tablet, computer: tre criteri diversi, mai mescolati. **L'impaginazione dipende dalla larghezza** (sotto 760 px una foto per riga, titoli più piccoli, mappe nella versione per telefono): una finestra stretta sul computer si impagina come un telefono. **Le interazioni dipendono da come si indica** (`hover:hover` e `pointer:fine` = mouse o trackpad): con il mouse i titoli degli album si accendono al passaggio, le frecce compaiono a schermo intero, la copertina ha la profondità; con il dito i titoli si accendono al tocco e compare la riga "View album". Un telefono in orizzontale resta un telefono, una finestra stretta resta un computer. **Il taglio delle foto dipende dall'orientamento**: `preview_focus` vale con lo schermo in verticale, `preview_flip` in orizzontale; l'invito a ruotare il telefono a schermo intero compare solo su un telefono in verticale.
- Mappe: fiumi, laghi e confini da Natural Earth (pubblico dominio); rilievo dal modello del terreno NASA SRTM a 90 m (da OpenTopography). I file `.tif` restano fuori da GitHub (`.gitignore`).

## Caratteri e anteprime di condivisione

- **Caratteri**: tutta la famiglia IBM Plex più Inter, in `common/fonts/` come file woff2: Plex Serif Regular per nome e titoli, Plex Serif Light per le frasi d'apertura, Plex Mono Light per i dettagli (menu, capitoli nella barra, date, dati di scatto, colophon), Inter (variabile) per didascalie e testi; tutti con licenza SIL Open Font License. Non dipendono da Google Fonts o da altri servizi: si vedono uguali su Mac, iPhone, Windows e Android. Le regole `@font-face` sono in cima a `common/style.css`; la build aggiunge a ogni pagina il `preload` dei due file principali. Per cambiare carattere: sostituisci i file in `common/fonts/` e aggiorna `--sans` / `--serif` in `style.css`.
- **Anteprime di condivisione**: ogni album usa la propria foto (`album/<nome>/og.jpg`, generata dalla build); home e About usano `og_image` di `config.json` (testo alternativo in `og_alt`). WhatsApp, Facebook e LinkedIn tengono in memoria le anteprime per giorni: l'indirizzo dell'immagine contiene un'impronta (`?v=…`) che cambia quando cambia l'immagine. Per forzare l'aggiornamento: [Facebook Sharing Debugger](https://developers.facebook.com/tools/debug/) e [LinkedIn Post Inspector](https://www.linkedin.com/post-inspector/).

## Firma in copertina

Nella home, al posto del nome c'è la firma (`home/firma.svg`, esportata da Affinity), che si scrive da sola quando compare la foto. In Affinity il file ha due livelli:

- `penna`: i tratti ripassati a mano sopra la firma (contorno senza riempimento). Ogni curva è un tratto continuo, nella direzione in cui si scrive; l'ordine è quello del pannello Livelli, dal basso verso l'alto. Lo spessore del contorno è la larghezza della penna (se è 1 px si usa `SIG_PEN`).
- La firma tagliata in pezzi (consigliato): col Coltello, dove si passa da un tratto all'altro e agli incroci. La build assegna da sola ogni pezzo al tratto di penna che lo attraversa, e lo fa comparire solo quando la penna ci passa: agli incroci non compare niente in anticipo e la penna può essere larga (almeno `SIG_PEN`). Un pezzo attraversato da più tratti compare a poco a poco, ogni volta che un tratto ci passa. L'ordine dei pezzi non conta (possono stare anche in un livello `inchiostro`): conta solo l'ordine dei tratti nel livello `penna`.

La build usa i tratti come maschere che scorrono uno dopo l'altro, più veloci nei tratti distesi e più lente nelle curve strette (`speed`, `slow` e `lift` in `signature()` di `build_site.py`). Alla fine la firma intera compare in dissolvenza, per coprire eventuali bordini. Per cambiare qualcosa: modifica in Affinity, esporta selezionando i due livelli, sovrascrivi `home/firma.svg` e rilancia la build. Il nome resta nella pagina come testo nascosto; chi ha chiesto di ridurre le animazioni vede subito la firma completa.

## Motori di ricerca e statistiche

- Il build genera `sitemap.xml` (tutte le pagine), `robots.txt` e `404.html` (la pagina per gli indirizzi che non esistono), più i dati strutturati schema.org in ogni pagina (autore; negli album, galleria di foto). Il sito sta in una sottocartella di github.io: per farlo trovare meglio, aggiungilo su Google Search Console e segnala lì `https://colda95.github.io/photography/sitemap.xml`.
- Statistiche di visita (facoltative, senza cookie né banner): crea un account gratuito su goatcounter.com, scegli un nome (es. `dariocoluzzi`) e scrivilo in `common/config.json` alla voce `"goatcounter"`. Vuoto = nessuna statistica.
- Link diretti:
  - a un capitolo: `…/album/<nome>/#<nome della cartella senza numero>` (es. `…/album/usa-2026/#grand-canyon`); per cambiarlo, rinomina la cartella (il numero davanti resta);
  - a una foto: `…/album/<nome>/#p-<nome del file>` (es. `…/album/usa-2026/#p-20260405-3W9A6381`): si apre subito a schermo intero.
- Nomi delle foto: `AAAAMMGG-3W9Annnn` (data e numero di scatto), senza suffissi come `-HDR`, `-Enhanced-NR` o `_1`: finiscono negli indirizzi. Conviene impostarlo così anche nel preset di esportazione di Lightroom (Rinomina: data + numero originale), altrimenti una nuova esportazione ricrea i nomi vecchi.
