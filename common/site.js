/* Comportamenti comuni a tutte le pagine: barra di navigazione e animazioni di comparsa.
   Chi ha chiesto al sistema di ridurre il movimento vede la pagina ferma. */
(function(){
  var nav = document.querySelector('.gnav'), cover = document.querySelector('.cover');
  var still = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  // Barra: trasparente sopra la foto di copertina, in vetro scuro appena si scorre (uguale su tutto il sito)
  function navState(){
    var limit = cover ? cover.offsetHeight * 0.12 : 0;
    var past = window.scrollY > limit;
    nav.classList.toggle('solid', !cover || past);
    nav.classList.toggle('on-cover', !!cover && !past && document.body.classList.contains('home'));
  }
  navState(); window.addEventListener('scroll', navState, {passive:true}); window.addEventListener('resize', navState);

  // Mappa del percorso (album): quando la mappa arriva al centro dello schermo (ed è caricata) la strada si disegna
  // dal primo all'ultimo punto del .gpx, a velocità costante; le tappe compaiono al passaggio della linea (style.css, --t).
  // A ogni fotogramma la linea viene ridisegnata solo fino al punto raggiunto: segue sempre l'ordine del tracciato,
  // su qualsiasi browser (niente trucchi con il tratteggio).
  var trip = document.querySelector('.trip');
  if (trip) {
    var DRAW = 5000;
    if (still || !window.requestAnimationFrame) trip.classList.add('on', 'drawn');
    else {
      var roads = [].slice.call(trip.querySelectorAll('.trip-road')).map(function(p){
        var full = p.getAttribute('d'), nums = full.match(/-?[\d.]+/g).map(Number), pts = [], cum = [0];
        for (var i = 0; i < nums.length; i += 2) pts.push([nums[i], nums[i + 1]]);
        for (i = 1; i < pts.length; i++) cum.push(cum[i - 1] + Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]));
        p.setAttribute('d', 'M' + pts[0][0] + ',' + pts[0][1]);
        return {el: p, full: full, pts: pts, cum: cum};
      });
      var drawTo = function(r, f){            // f: frazione della lunghezza (0-1)
        var L = f * r.cum[r.cum.length - 1], i = 1, d = 'M' + r.pts[0][0] + ',' + r.pts[0][1];
        while (i < r.pts.length && r.cum[i] <= L) { d += ' L' + r.pts[i][0] + ',' + r.pts[i][1]; i++; }
        if (i < r.pts.length) {
          var a = r.pts[i - 1], b = r.pts[i], k = (L - r.cum[i - 1]) / ((r.cum[i] - r.cum[i - 1]) || 1);
          d += ' L' + (a[0] + (b[0] - a[0]) * k).toFixed(1) + ',' + (a[1] + (b[1] - a[1]) * k).toFixed(1);
        }
        r.el.setAttribute('d', d);
      };
      var tim = trip.querySelector('img'), started = false, tq = false;
      var go = function(){
        if (started) return; started = true;
        trip.classList.add('on');
        var t0 = null;
        var frame = function(now){
          if (t0 === null) t0 = now;
          var f = Math.min(1, (now - t0) / DRAW);
          roads.forEach(function(r){ if (f < 1) drawTo(r, f); else r.el.setAttribute('d', r.full); });
          if (f < 1) requestAnimationFrame(frame);
        };
        requestAnimationFrame(frame);
      };
      var check = function(){
        tq = false;
        if (started) return;
        var r = trip.getBoundingClientRect();
        if (r.top + r.height / 2 > innerHeight * 0.72 || r.bottom < 0) return;   // il centro della mappa non è ancora salito a tre quarti dello schermo
        window.removeEventListener('scroll', onScroll);
        if (tim.complete && tim.naturalWidth) go();
        else { tim.loading = 'eager'; tim.addEventListener('load', go, {once: true}); tim.addEventListener('error', go, {once: true}); setTimeout(go, 1500); }
      };
      var onScroll = function(){ if (!tq) { tq = true; requestAnimationFrame(check); } };
      window.addEventListener('scroll', onScroll, {passive: true});
      check();
    }
  }

  // Copertina: parte solo quando la foto è caricata e pronta, così non ci sono scatti
  if (cover) {
    var cimg = cover.querySelector('img'), done = false;
    var ready = function(){ if (done) return; done = true; cover.classList.add('ready'); };
    var decoded = function(){ (cimg.decode ? cimg.decode() : Promise.resolve()).then(ready, ready); };
    if (cimg.complete && cimg.naturalWidth) decoded(); else cimg.addEventListener('load', decoded, {once:true});
    cimg.addEventListener('error', ready, {once:true});
    setTimeout(ready, 5000);                          // in ogni caso, dopo 5 secondi si mostra
  }

  // Copertina: la foto scorre un po' più lenta della pagina (profondità); si muove il contenitore, non la foto.
  // Solo con mouse o trackpad: su telefoni e tablet lo scorrimento a dito lo renderebbe a scatti.
  // Dove il browser sa farlo da solo (animation-timeline in style.css), lo script non serve.
  var layer = cover && cover.querySelector('picture');
  var fine = window.matchMedia('(hover: hover) and (pointer: fine)').matches;
  var native = window.CSS && CSS.supports && CSS.supports('animation-timeline: scroll()');
  if (layer && !still && fine && !native) {
    var ticking = false;
    window.addEventListener('scroll', function(){
      if (ticking) return; ticking = true;
      requestAnimationFrame(function(){
        var y = Math.min(window.scrollY, cover.offsetHeight);
        layer.style.transform = 'translate3d(0,' + (y * 0.3).toFixed(1) + 'px,0)';
        ticking = false;
      });
    }, {passive:true});
  }

  // Indice dei capitoli (album): compare mentre si scorrono i capitoli e dice in quale ci si trova
  var chnav = document.querySelector('.chnav');
  if (chnav) {
    var chs = [].slice.call(document.querySelectorAll('main .ch')), end = document.querySelector('.colophon');
    var btn = chnav.querySelector('.chnav-btn'), num = chnav.querySelector('.chnav-n b'), tit = chnav.querySelector('.chnav-t');
    var links = [].slice.call(chnav.querySelectorAll('.chnav-list a')), at = -1, queued = false;
    var setOpen = function(on){ chnav.classList.toggle('open', on); btn.setAttribute('aria-expanded', on ? 'true' : 'false'); };
    var update = function(){
      queued = false;
      var h = window.innerHeight, i = -1;
      chs.forEach(function(c, k){ if (c.getBoundingClientRect().top <= h * 0.45) i = k; });
      var visible = i >= 0 && (!end || end.getBoundingClientRect().top > h * 0.6);
      chnav.classList.toggle('show', visible);
      // avanzamento: da inizio del primo capitolo all'inizio del colophon
      var y0 = chs[0].getBoundingClientRect().top, y1 = (end || chs[chs.length - 1]).getBoundingClientRect().top;
      prog = Math.min(1, Math.max(0, (h * 0.45 - y0) / Math.max(1, y1 - y0)));
      ring();
      if (!visible) setOpen(false);
      if (i >= 0 && i !== at) {
        var first = at < 0; at = i;
        links.forEach(function(a, k){ if (k === i) a.setAttribute('aria-current', 'true'); else a.removeAttribute('aria-current'); });
        if (first || !visible) { num.textContent = i + 1; tit.textContent = links[i].lastChild.textContent; return; }
        // cambio di capitolo: la pillola si allarga o si stringe con calma e il nuovo titolo emerge da sfocato a nitido
        var w0 = btn.offsetWidth;
        num.textContent = i + 1; tit.textContent = links[i].lastChild.textContent;
        btn.style.width = ''; var w1 = btn.offsetWidth;
        btn.style.width = w0 + 'px'; void btn.offsetWidth; btn.style.width = w1 + 'px';
        clearTimeout(wt); wt = setTimeout(function(){ btn.style.width = ''; }, 700);
        tit.classList.remove('swap'); void tit.offsetWidth; tit.classList.add('swap');
      }
    };
    // contorno di avanzamento: una linea ocra percorre il bordo della pillola, partendo dall'alto al centro
    var rp = chnav.querySelector('.chnav-ring path'), prog = 0, wt;
    var ring = function(){
      var w = btn.offsetWidth, hh = btn.offsetHeight, q = 0.6, R = hh / 2 - q;
      if (!w || !hh) return;
      rp.setAttribute('d', 'M' + w/2 + ' ' + q + 'H' + (w - hh/2) + 'A' + R + ' ' + R + ' 0 0 1 ' + (w - hh/2) + ' ' + (hh - q) +
        'H' + hh/2 + 'A' + R + ' ' + R + ' 0 0 1 ' + hh/2 + ' ' + q + 'Z');
      var L = 2 * (w - hh) + 2 * Math.PI * R;
      rp.style.strokeDasharray = L; rp.style.strokeDashoffset = L * (1 - prog);
    };
    if (window.ResizeObserver) new ResizeObserver(ring).observe(btn);
    var later = function(){ if (!queued) { queued = true; requestAnimationFrame(update); } };
    update(); window.addEventListener('scroll', later, {passive:true}); window.addEventListener('resize', later);
    btn.addEventListener('click', function(){ setOpen(!chnav.classList.contains('open')); });
    links.forEach(function(a){ a.addEventListener('click', function(){ setOpen(false); }); });
    document.addEventListener('click', function(e){ if (!chnav.contains(e.target)) setOpen(false); });
    document.addEventListener('keydown', function(e){ if (e.key === 'Escape' && chnav.classList.contains('open')) { setOpen(false); btn.focus(); } });
  }

  // Mappa del mondo (home): l'onda che la scopre parte quando la mappa è quasi tutta sullo schermo
  var world = document.querySelector('.world');
  if (world) {
    var wm = world.querySelector('.world-svg');
    if (still || !('IntersectionObserver' in window)) world.classList.add('on', 'done');
    else {
      var wo = new IntersectionObserver(function(es){
        es.forEach(function(e){
          if (!e.isIntersecting) return;
          wo.disconnect();
          // l'onda parte quando il disegno della mappa è pronto (al massimo dopo un secondo e mezzo)
          var go = function(){
            if (world.classList.contains('on')) return;
            world.classList.add('on');
            // a onda finita il velo sparisce del tutto: niente elementi giganti mentre si scorre la pagina
            var veil = world.querySelector('.world-veil'), done = function(){ world.classList.add('done'); };
            if (veil) veil.addEventListener('animationend', done, {once: true});
            setTimeout(done, 3600);
          };
          if (wm.complete && wm.naturalWidth) go();
          else { wm.addEventListener('load', go, {once: true}); setTimeout(go, 1500); }
        });
      }, {threshold: 0.55, rootMargin: '0px 0px -20% 0px'});   // l'onda parte quando metà della mappa è salita sopra l'ultimo quinto dello schermo
      wo.observe(world);
    }
  }

  // Foto: si scaricano in anticipo, quando sono a circa due schermate di distanza, invece di aspettare che il
  // browser le chieda all'ultimo (Safari con loading="lazy" parte quasi sul bordo dello schermo): scorrendo veloce
  // le foto sono già pronte quando arrivano
  if ('IntersectionObserver' in window) {
    var pre = new IntersectionObserver(function(es){
      es.forEach(function(e){
        if (!e.isIntersecting) return;
        var im = e.target; pre.unobserve(im);
        im.loading = 'eager';
        // appena scaricata, la foto viene anche decodificata: quando arriva sullo schermo è pronta da disegnare
        var warm = function(){ if (im.decode) im.decode().catch(function(){}); };
        if (im.complete) warm(); else im.addEventListener('load', warm, {once: true});
      });
    }, {rootMargin: '200% 0px'});
    [].forEach.call(document.querySelectorAll('img[loading="lazy"]'), function(im){ pre.observe(im); });
  }

  // Album: il titolo acceso fa comparire dietro, a tutto schermo, la foto d'apertura dell'album
  var stage = document.querySelector('.stage');
  if (stage) {
    var albs = [].slice.call(stage.querySelectorAll('.alb')), bgs = [].slice.call(stage.querySelectorAll('.stage-bg img'));
    var cur = -1;
    var light = function(k){
      cur = k;
      stage.classList.toggle('act', k >= 0);
      albs.forEach(function(a, i){ a.classList.toggle('on', i === k); });
      bgs.forEach(function(im, i){
        if (i !== k) { im.classList.remove('on'); return; }
        // la foto compare solo quando è pronta (mai un riquadro a metà caricamento)
        if (im.complete && im.naturalWidth) im.classList.add('on');
        else { im.loading = 'eager'; im.addEventListener('load', function(){ if (cur === i) im.classList.add('on'); }, {once: true}); }
      });
    };
    // le foto si caricano quando la sezione si avvicina, così al passaggio compaiono subito
    var warm = function(){ bgs.forEach(function(im){ im.loading = 'eager'; }); };
    if ('IntersectionObserver' in window) {
      var near = new IntersectionObserver(function(es){ if (es[0].isIntersecting) { warm(); near.disconnect(); } }, {rootMargin: '150% 0px'});
      near.observe(stage);
    } else warm();
    if (matchMedia('(hover:hover) and (pointer:fine)').matches && !matchMedia('(max-width:760px)').matches) {
      albs.forEach(function(a, i){
        a.addEventListener('mouseenter', function(){ light(i); });
        a.addEventListener('focus', function(){ light(i); });
        a.addEventListener('blur', function(){ light(-1); });
      });
      stage.querySelector('.albums').addEventListener('mouseleave', function(){ light(-1); });
    } else if ('IntersectionObserver' in window) {
      // telefono (niente puntatore): quando lo schermo degli album è tutto visibile, le foto si alternano da sole
      // con il loro titolo acceso; toccando un titolo si apre l'album
      var cyc = null, at = -1;
      var step = function(){ at = (at + 1) % albs.length; light(at); };
      new IntersectionObserver(function(es){
        var full = es[0].intersectionRect.height > innerHeight * 0.85;   // lo schermo è quasi tutto occupato dagli album
        if (full && !cyc) { step(); cyc = setInterval(step, 4500); }
        else if (!full && cyc) { clearInterval(cyc); cyc = null; at = -1; light(-1); }
      }, {threshold: [0, .2, .4, .6, .7, .8, .85, .9, .95, 1]}).observe(stage);
    }
  }

  if (still || !('IntersectionObserver' in window)) return;

  // Comparsa allo scorrimento: stessi tempi e stessa curva per tutto il sito
  var sel = '.statement p, .sec-head, .alb, .lede, .ch-head, .fig, .colophon h2, .colophon dl, .copy';
  var els = [].slice.call(document.querySelectorAll(sel));
  els.forEach(function(el){
    // elementi affiancati compaiono uno dopo l'altro
    var sibs = el.parentElement ? [].slice.call(el.parentElement.children).filter(function(c){ return c.matches(sel); }) : [];
    var k = sibs.indexOf(el);
    if (k > 0) el.style.setProperty('--d', Math.min(k, 4) * (el.classList.contains('fig') || el.classList.contains('alb') ? 0.15 : 0.12) + 's');
    el.classList.add('rv');
  });
  // velocità di scorrimento: se si scorre di corsa, le cose compaiono subito invece di aspettare l'animazione intera
  // (velocità media degli ultimi istanti, in px al millisecondo: uno scorrimento normale col trackpad resta sotto 2)
  var lastY = window.scrollY, lastT = performance.now(), speed = 0;
  window.addEventListener('scroll', function(){
    var t = performance.now(), y = window.scrollY, dt = Math.max(t - lastT, 1);
    speed = speed * 0.6 + Math.abs(y - lastY) / dt * 0.4; lastY = y; lastT = t;
  }, {passive: true});
  var io = new IntersectionObserver(function(entries){
    entries.forEach(function(e){
      if (!e.isIntersecting) return;
      var el = e.target; io.unobserve(el);
      if (speed > 4 && performance.now() - lastT < 100) el.classList.add('quick');   // oltre 4000 px al secondo: si sta correndo
      var show = function(){
        if (el.classList.contains('in')) return;
        el.classList.add('in');
        // a comparsa finita, l'elemento torna normale (così le reazioni al puntatore restano quelle di sempre)
        setTimeout(function(){ el.classList.remove('rv', 'in', 'quick'); el.style.removeProperty('--d'); }, 7000);
      };
      // una foto compare quando è caricata; se tarda, dopo poco compare comunque (le copie sono JPEG progressivi:
      // si disegnano man mano che arrivano, invece di lasciare un riquadro nero)
      var im = (el.classList.contains('fig') || el.classList.contains('alb')) && el.querySelector('img');
      if (!im || (im.complete && im.naturalWidth)) { requestAnimationFrame(show); return; }
      im.loading = 'eager';
      im.addEventListener('load', function(){ requestAnimationFrame(show); }, {once:true});
      im.addEventListener('error', show, {once:true});
      setTimeout(show, el.classList.contains('quick') ? 250 : 700);
    });
  }, {rootMargin:'0px 0px -6% 0px', threshold:0});   // parte quando l'elemento è entrato nello schermo: l'animazione si vede
  els.forEach(function(el){ io.observe(el); });
})();
