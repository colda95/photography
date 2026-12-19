/* Pagine album: vista a schermo intero e foto con contenuto sensibile (sfocate con un avviso finché non si toccano).

   Schermo intero: si apre toccando una foto. Si passa alla foto dopo o prima con le frecce ai lati (computer),
   con i tasti ← →, toccando la foto (va avanti) o trascinandola di lato col dito (la foto segue il dito).
   Trascinandola verso il basso, toccando il fondo nero, con "Close", con Esc o con il tasto "indietro" si chiude.
   Ogni foto ha un suo indirizzo (#p-<nome del file>): un link così la apre direttamente a schermo intero.
   Il cambio di foto è uno scorrimento laterale nella direzione del movimento; le foto vicine si caricano in anticipo. */
(function(){
  var lb=document.getElementById('lb'); if(!lb)return;
  var stage=lb.querySelector('.lb-stage'), im=lb.querySelector('.lb-img'), cap=lb.querySelector('.lb-cap'), lbm=lb.querySelector('.lb-meta'),
      rot=lb.querySelector('.lb-rot'), count=lb.querySelector('.lb-count'), closeBtn=lb.querySelector('.lb-x');
  var figs=[].slice.call(document.querySelectorAll('.fig')), cur=-1, last=null, busy=false;
  var still=window.matchMedia('(prefers-reduced-motion: reduce)');
  var portraitPhone=window.matchMedia('(orientation: portrait) and (hover: none)');   // telefono tenuto in verticale (non una finestra stretta sul computer)

  function full(i){ var s=figs[i].querySelector('.ph img'); return s.getAttribute('data-full')||s.currentSrc||s.src; }
  function hint(){ if(cur<0||lb.hidden)return; var i=figs[cur].querySelector('.ph img'); rot.hidden=!(portraitPhone.matches && (+i.getAttribute('width'))/(+i.getAttribute('height'))>=1.6); }
  if(portraitPhone.addEventListener)portraitPhone.addEventListener('change',hint);
  // foto con contenuto sensibile: sfocata con l'avviso finché non la si sceglie di vedere (vale per la pagina e lo schermo intero)
  var lbVeil=lb.querySelector('.lb-veil');
  function hidden(i){ return figs[i].classList.contains('sens') && !figs[i].classList.contains('shown'); }
  function veil(){ lb.classList.toggle('sens', cur >= 0 && hidden(cur)); }
  function reveal(i){ figs[i].classList.add('shown'); veil(); }
  function preload(i){ var p=new Image(); p.decoding='async'; p.src=full((i+figs.length)%figs.length); }

  // testi sotto la foto: didascalia (se c'è) e, sotto, data, ora, luogo e dati di scatto
  function texts(){
    var f=figs[cur], t=f.querySelector('.cap');
    cap.textContent='';
    if(t){ var st=t.querySelector('strong'), tx=t.querySelector('.cap-t');
      if(st){ var b=document.createElement('strong'); b.textContent=st.textContent; cap.appendChild(b); cap.appendChild(document.createTextNode(' ')); }
      cap.appendChild(document.createTextNode(tx?tx.textContent:'')); }
    // data, ora, coordinate (con il link alla mappa) e dati di scatto (sotto la foto sono nascosti): copiati da .meta
    lbm.textContent='';
    [].slice.call(f.querySelectorAll('.meta>span')).forEach(function(e){ var c=e.cloneNode(true); c.hidden=false; lbm.appendChild(c); });
    count.textContent=(cur+1)+' / '+figs.length;
  }
  function anim(el,frames,ms){ return (el.animate && !still.matches) ? el.animate(frames,{duration:ms,easing:'cubic-bezier(.16,.84,.24,1)',fill:'forwards'}).finished : Promise.resolve(); }
  function loaded(img){ return img.decode ? img.decode().catch(function(){}) : new Promise(function(r){ if(img.complete)r(); else img.onload=img.onerror=r; }); }

  // cambio foto: la nuova si carica prima, mentre quella corrente resta ferma; poi la corrente sfuma sul posto e la
  // nuova entra scorrendo dal lato verso cui si va. Finito il movimento la nuova diventa la foto della vista
  // (nessuno scambio di immagini, quindi nessun lampo)
  function go(step, from){
    if(busy||figs.length<2)return; busy=true;
    var dir=step>0?1:-1, w=stage.clientWidth*.12, x=from||0;
    var next=(cur+step+figs.length)%figs.length, old=im;
    var nx=document.createElement('img'); nx.className='lb-img lb-next-img'; nx.decoding='async'; nx.src=full(next);
    nx.alt=figs[next].querySelector('.ph img').alt; nx.style.opacity='0'; stage.appendChild(nx);
    // al massimo 400 ms di attesa: se la foto è lenta a scaricarsi, si parte lo stesso e lei compare appena pronta
    Promise.race([loaded(nx), new Promise(function(r){ setTimeout(r,400); })]).then(function(){
      cur=next; texts(); hint(); veil();
      history.replaceState(history.state,'',addr(cur));
      var ms=still.matches?0:420;
      return Promise.all([
        anim(old,[{opacity:1},{opacity:0}],ms*.6),
        anim(nx,[{transform:'translateX('+(dir*w)+'px)',opacity:0},{transform:'none',opacity:1}],ms)
      ]);
    }).then(function(){
      if(!nx.isConnected){ busy=false; return; }        // chiusa durante il cambio: resta la foto di prima
      nx.style.opacity=''; nx.classList.remove('lb-next-img');
      nx.getAnimations&&nx.getAnimations().forEach(function(a){a.cancel();});
      old.remove(); im=nx; busy=false; preload(cur+dir);
    });
  }
  // indirizzo della foto aperta: …/#p-<nome>. Aprire una foto aggiunge un passo alla cronologia, così il tasto
  // (o il gesto) "indietro" del telefono chiude lo schermo intero invece di lasciare la pagina; cambiando foto
  // l'indirizzo si aggiorna senza aggiungere passi. Un link a una foto la apre direttamente a schermo intero.
  var pushed=false, base=location.pathname+location.search;
  function addr(i){ return base+'#'+figs[i].id; }
  // chiudendo, la pagina deve restare esattamente dov'era: la posizione si salva all'apertura e si rimette subito,
  // senza lo scorrimento morbido e senza che il browser la "ripristini" da solo tornando indietro nella cronologia
  if('scrollRestoration' in history) history.scrollRestoration='manual';
  var y0=0;
  function open(i, fromLink){
    y0=window.scrollY;
    cur=i; var s=figs[i].querySelector('.ph img');
    im.src=full(i); im.alt=s.alt; texts(); veil();
    lb.hidden=false; hint(); document.body.style.overflow='hidden'; closeBtn.focus({preventScroll:true});
    preload(i+1); preload(i-1);
    if(fromLink){ history.replaceState(null,'',addr(i)); pushed=false; }
    else { history.pushState({lb:1},'',addr(i)); pushed=true; }
  }
  function hide(){
    lb.hidden=true; document.body.style.overflow=''; im.getAnimations&&im.getAnimations().forEach(function(a){a.cancel();}); busy=false;
    [].forEach.call(stage.querySelectorAll('.lb-next-img'),function(e){e.remove();}); im.style.transform=''; im.style.opacity='';
    window.scrollTo({top:y0, behavior:'instant'});
    if(last)last.focus({preventScroll:true});
  }
  function close(){
    if(lb.hidden)return;
    if(pushed){ pushed=false; history.back(); }          // il passo aggiunto aprendo la foto: popstate chiude
    else { hide(); history.replaceState(null,'',base); }
  }
  window.addEventListener('popstate',function(){ if(!lb.hidden){ pushed=false; hide(); } });

  // nella pagina, il primo tocco su una foto sensibile la mostra; i successivi la aprono a schermo intero
  figs.forEach(function(f,i){
    var ph=f.querySelector('.ph');
    ph.addEventListener('click',function(){ if(hidden(i)){ reveal(i); return; } last=this; open(i); });
    // con mouse o dito la foto non prende il "focus" (che farebbe scorrere un po' la pagina sotto); con la tastiera sì
    ph.addEventListener('mousedown',function(e){ e.preventDefault(); });
  });
  lbVeil.addEventListener('click',function(e){ e.stopPropagation(); reveal(cur); });
  lb.querySelector('.lb-prev').addEventListener('click',function(e){ e.stopPropagation(); go(-1); });
  lb.querySelector('.lb-next').addEventListener('click',function(e){ e.stopPropagation(); go(1); });
  closeBtn.addEventListener('click',function(e){ e.stopPropagation(); close(); });
  // tocco sulla foto: avanti; tocco sul fondo: chiude
  lb.addEventListener('click',function(e){ if(moved){moved=false;return;} if(e.target===im)go(1); else if(!e.target.closest('.lb-info'))close(); });

  // trascinamento col dito: la foto segue il dito; oltre una certa distanza passa alla foto dopo/prima (o si chiude, verso il basso)
  var x0=null, y0=0, dx=0, dy=0, axis=null, moved=false;
  stage.addEventListener('touchstart',function(e){ if(busy||e.touches.length>1)return; x0=e.touches[0].clientX; y0=e.touches[0].clientY; dx=dy=0; axis=null; },{passive:true});
  stage.addEventListener('touchmove',function(e){
    if(x0===null)return;
    dx=e.touches[0].clientX-x0; dy=e.touches[0].clientY-y0;
    if(!axis && (Math.abs(dx)>8||Math.abs(dy)>8)) axis=Math.abs(dx)>Math.abs(dy)?'x':'y';
    if(axis==='x') im.style.transform='translateX('+dx+'px)';
    else if(axis==='y' && dy>0){ im.style.transform='translateY('+dy+'px)'; im.style.opacity=Math.max(.3,1-dy/400); }
  },{passive:true});
  stage.addEventListener('touchend',function(){
    if(x0===null)return; x0=null; if(axis)moved=true;
    if(axis==='x' && Math.abs(dx)>60){ go(dx<0?1:-1, dx); }
    else if(axis==='y' && dy>110){ im.style.transform=''; im.style.opacity=''; close(); }
    else { anim(im,[{transform:im.style.transform||'none',opacity:im.style.opacity||1},{transform:'none',opacity:1}],300).then(function(){ im.style.transform=''; im.style.opacity=''; }); }
    setTimeout(function(){moved=false;},350);
  });

  document.addEventListener('keydown',function(e){
    if(lb.hidden)return;
    if(e.key==='Escape')close();
    else if(e.key==='ArrowRight'){e.preventDefault();go(1);}
    else if(e.key==='ArrowLeft'){e.preventDefault();go(-1);}
  });

  // link a una foto: si apre subito a schermo intero (e la pagina sotto è già alla foto)
  function fromHash(){ var h=location.hash.slice(1); if(!h||!lb.hidden)return; var i=figs.findIndex?figs.findIndex(function(f){return f.id===h;}):-1;
    if(i>=0){ last=figs[i].querySelector('.ph'); open(i,true); } }
  fromHash(); window.addEventListener('hashchange',fromHash);
  document.addEventListener('contextmenu',function(e){if(e.target.tagName==='IMG')e.preventDefault();});
  document.addEventListener('dragstart',function(e){if(e.target.tagName==='IMG')e.preventDefault();});
})();
