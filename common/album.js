/* Pagine album: vista a schermo intero e pulsante "More" sotto le foto.

   Schermo intero: si apre toccando una foto. Si passa alla foto dopo o prima con le frecce ai lati (computer),
   con i tasti ← →, toccando la foto (va avanti) o trascinandola di lato col dito (la foto segue il dito).
   Trascinandola verso il basso, toccando il fondo nero, con "Close" o con Esc si chiude.
   Il cambio di foto è uno scorrimento laterale nella direzione del movimento; le foto vicine si caricano in anticipo. */
(function(){
  var lb=document.getElementById('lb'); if(!lb)return;
  var stage=lb.querySelector('.lb-stage'), im=lb.querySelector('.lb-img'), cap=lb.querySelector('.lb-cap'), lbm=lb.querySelector('.lb-meta'),
      rot=lb.querySelector('.lb-rot'), count=lb.querySelector('.lb-count'), closeBtn=lb.querySelector('.lb-x');
  var figs=[].slice.call(document.querySelectorAll('.fig')), cur=-1, last=null, busy=false;
  var still=window.matchMedia('(prefers-reduced-motion: reduce)');
  var portraitPhone=window.matchMedia('(orientation: portrait) and (max-width: 760px)');

  function full(i){ var s=figs[i].querySelector('.ph img'); return s.getAttribute('data-full')||s.currentSrc||s.src; }
  function hint(){ if(cur<0||lb.hidden)return; var i=figs[cur].querySelector('.ph img'); rot.hidden=!(portraitPhone.matches && (+i.getAttribute('width'))/(+i.getAttribute('height'))>=1.6); }
  if(portraitPhone.addEventListener)portraitPhone.addEventListener('change',hint);
  function preload(i){ var p=new Image(); p.decoding='async'; p.src=full((i+figs.length)%figs.length); }

  // testi sotto la foto: didascalia intera e, sotto, data, ora, luogo e dati di scatto
  function texts(){
    var f=figs[cur], t=f.querySelector('.cap');
    cap.textContent='';
    if(t){ var st=t.querySelector('strong'), tx=t.querySelector('.cap-t');
      if(st){ var b=document.createElement('strong'); b.textContent=st.textContent; cap.appendChild(b); cap.appendChild(document.createTextNode(' ')); }
      cap.appendChild(document.createTextNode(tx?tx.textContent:'')); }
    lbm.textContent=[].slice.call(f.querySelectorAll('.when,.where,.cam')).map(function(e){return e.textContent.trim();}).filter(Boolean).join(' · ');
    count.textContent=(cur+1)+' / '+figs.length;
  }
  function anim(el,frames,ms){ return (el.animate && !still.matches) ? el.animate(frames,{duration:ms,easing:'cubic-bezier(.16,.84,.24,1)',fill:'forwards'}).finished : Promise.resolve(); }
  function loaded(img){ return img.decode ? img.decode().catch(function(){}) : new Promise(function(r){ if(img.complete)r(); else img.onload=img.onerror=r; }); }

  // cambio foto: quella corrente esce dal lato verso cui si va, la nuova entra dall'altro
  function go(step, from){
    if(busy||figs.length<2)return; busy=true;
    var dir=step>0?1:-1, w=stage.clientWidth*.18, x=from||0;
    anim(im,[{transform:'translateX('+x+'px)',opacity:1},{transform:'translateX('+(-dir*w)+'px)',opacity:0}],260).then(function(){
      cur=(cur+step+figs.length)%figs.length;
      var s=figs[cur].querySelector('.ph img'); im.src=full(cur); im.alt=s.alt; texts(); hint();
      return loaded(im);
    }).then(function(){
      return anim(im,[{transform:'translateX('+(dir*w)+'px)',opacity:0},{transform:'none',opacity:1}],520);
    }).then(function(){ im.style.transform=''; busy=false; preload(cur+dir); });
  }
  function open(i){
    cur=i; var s=figs[i].querySelector('.ph img');
    im.src=full(i); im.alt=s.alt; texts();
    lb.hidden=false; hint(); document.body.style.overflow='hidden'; closeBtn.focus();
    preload(i+1); preload(i-1);
  }
  function close(){ lb.hidden=true; document.body.style.overflow=''; im.getAnimations&&im.getAnimations().forEach(function(a){a.cancel();}); busy=false; if(last)last.focus(); }

  figs.forEach(function(f,i){ f.querySelector('.ph').addEventListener('click',function(){ last=this; open(i); }); });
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

  // pulsante "More" sotto le foto: apre e chiude ora, coordinate e dati di scatto di quella foto
  document.addEventListener('click',function(e){
    var b=e.target.closest&&e.target.closest('.info'); if(!b)return;
    var o=b.getAttribute('aria-expanded')!=='true';
    b.setAttribute('aria-expanded',o); b.closest('figcaption').classList.toggle('open',o);
  });
  document.addEventListener('contextmenu',function(e){if(e.target.tagName==='IMG')e.preventDefault();});
  document.addEventListener('dragstart',function(e){if(e.target.tagName==='IMG')e.preventDefault();});
})();
