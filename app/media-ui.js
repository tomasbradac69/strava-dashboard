(() => {
'use strict';
const validPoint=p=>Array.isArray(p)&&p.length>=2&&typeof p[0]==='number'&&Number.isFinite(p[0])&&Math.abs(p[0])<=90&&typeof p[1]==='number'&&Number.isFinite(p[1])&&Math.abs(p[1])<=180;
function validRoutes(activity){
  const route=activity?.route,result=[];
  if(route?.status!=='ok'||!Array.isArray(route.segments))return result;
  for(const segment of route.segments){
    if(!Array.isArray(segment))continue;
    let run=[];
    for(const point of segment){if(validPoint(point))run.push([point[0],point[1]]);else{if(run.length)result.push(run);run=[];}}
    if(run.length)result.push(run);
  }
  return result;
}
const safePhoto=path=>typeof path==='string'&&/^assets\/(?:photos|thumbs)\/[a-zA-Z0-9_-]+\.(?:jpg|jpeg|png|webp)$/i.test(path);
function photos(activity){return Array.isArray(activity?.photos)?activity.photos.filter(p=>p&&safePhoto(p.src)).map(p=>({...p,thumb:safePhoto(p.thumb)?p.thumb:p.src})):[];}
const isVirtual=a=>Boolean(a?.route?.virtual)||/virtu[aá]ln/i.test(a?.sport||'');
function routeMessage(a){
  const status=a?.route?.status;
  if(!status||status==='missing')return 'Soubor s trasou v archivu chybí.';
  if(status==='no-gps')return 'Tato aktivita neobsahuje GPS souřadnice.';
  if(status==='error')return 'Trasu se nepodařilo přečíst ze zdrojového souboru.';
  if(!validRoutes(a).length)return 'Trasa neobsahuje žádné platné GPS souřadnice.';
  return isVirtual(a)?'Virtuální trasa · souřadnice představují virtuální svět, nikoli skutečný pohyb.':'GPS trasa bez mapového podkladu';
}
function areaLink(a){
  const points=validRoutes(a).flat();if(!points.length)return null;
  const bounds=points.reduce((b,p)=>[Math.min(b[0],p[1]),Math.min(b[1],p[0]),Math.max(b[2],p[1]),Math.max(b[3],p[0])],[180,90,-180,-90]);
  return 'https://www.openstreetmap.org/?bbox='+bounds.join(',');
}
const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n;};
const button=(text,id)=>{const n=el('button',text);n.type='button';if(id)n.id=id;return n;};
const date=s=>/^\d{4}-\d{2}-\d{2}/.test(s||'')?`${Number(s.slice(8,10))}. ${Number(s.slice(5,7))}. ${s.slice(0,4)}`:String(s||'');
const caption=a=>[date(a?.date),a?.name||'Aktivita bez názvu',a?.caption].filter(Boolean).join(' · ');
function thumbnail(p,label){
  if(!p.thumb.startsWith('assets/thumbs/'))return el('span','Náhled není dostupný · otevřít fotografii','media-empty');
  const img=el('img');img.src=p.thumb;img.alt=label;img.loading='lazy';img.decoding='async';
  img.addEventListener('error',()=>{img.hidden=true;img.parentNode?.append(el('span','Fotografie není dostupná.','media-empty'));},{once:true});
  return img;
}
function renderHeader(data,container){
  container.replaceChildren();const items=photos({photos:data?.heroPhotos}).slice(0,3);if(!items.length)return;
  const ribbon=el('div',undefined,'media-ribbon');ribbon.setAttribute('aria-label',`Vzpomínky z aktivit · ${data?.ownerName||'osobní archiv'}`);
  for(const p of items){const card=button('');card.className='media-memory';card.append(thumbnail(p,caption(p)),el('span',caption(p),'media-memory-caption'));card.addEventListener('click',()=>container.dispatchEvent(new CustomEvent('strava-open-activity',{bubbles:true,detail:{id:p.activityId}})));ribbon.append(card);}
  container.append(ribbon);
}
let current=null;
function destroy(){
  if(!current)return;const state=current;current=null;state.alive=false;
  if(state.frame)cancelAnimationFrame(state.frame);
  if(state.viewer){if(state.viewer.open)state.viewer.close();state.viewer.remove();}
  if(state.dialog)state.dialog.removeEventListener('close',state.onClose);
  if(state.tiles)state.tiles.off();
  if(state.map)state.map.remove();state.container.replaceChildren();
}
function basemapControl(state,section,status){
  const load=button('Načíst mapový podklad (internet)','load-basemap');
  const disclosure=el('p','Po kliknutí poskytovatel OpenStreetMap obdrží zobrazenou oblast mapy a vaši IP adresu, nikoli fotografie ani celý soubor trasy. Při posouvání mapy se načítají další viditelné dlaždice.','media-disclosure');disclosure.id='basemap-disclosure';load.setAttribute('aria-describedby',disclosure.id);section.append(load,disclosure);
  load.addEventListener('click',()=>{
    if(!state.alive||state.tiles||!['http:','https:'].includes(globalThis.location?.protocol))return;
    load.disabled=true;status.textContent='Načítání podkladu OpenStreetMap…';
    const tiles=globalThis.L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{attribution:'&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap contributors</a>',maxZoom:19,keepBuffer:0,updateWhenIdle:true,updateWhenZooming:false});state.tiles=tiles;
    tiles.on('tileerror',()=>{
      if(!state.alive||state.tiles!==tiles)return;
      tiles.off();state.map.removeLayer(tiles);state.tiles=null;load.disabled=false;
      status.textContent='Mapový podklad se nepodařilo načíst. GPS trasa bez mapového podkladu zůstává dostupná.';
    });
    tiles.on('load',()=>{if(state.alive&&state.tiles===tiles)status.textContent='GPS trasa · mapový podklad OpenStreetMap';});
    tiles.addTo(state.map);
  });
}
function gallery(activity,state){
  const items=photos(activity),section=el('section',undefined,'media-photos'),grid=el('div',undefined,'media-gallery');grid.id='detail-gallery';
  section.append(el('h3',`Fotografie · ${items.length}`,'media-heading'),grid);state.container.append(section);
  if(!items.length){grid.append(el('p','V archivu nejsou k této aktivitě fotografie.','media-empty'));return;}
  let index=0,opener=null;
  function openPhoto(i,trigger){
    if(!state.alive)return;index=i;opener=trigger;
    if(!state.viewer){
      const viewer=el('dialog',undefined,'media-viewer');viewer.id='photo-viewer';viewer.setAttribute('aria-labelledby','photo-caption');state.viewer=viewer;
      const top=el('div',undefined,'media-viewer-top'),count=el('span',undefined,'mono'),close=button('Zavřít ×','close-photo');count.id='photo-count';close.setAttribute('aria-label','Zavřít fotografii');top.append(count,close);
      const stage=el('div',undefined,'media-photo-stage'),error=el('p','','media-photo-error');error.id='photo-error';error.setAttribute('role','status');
      const title=el('p',undefined,'media-photo-caption');title.id='photo-caption';
      const nav=el('div',undefined,'media-photo-nav'),prev=button('← Předchozí','photo-prev'),next=button('Další →','photo-next');nav.append(prev,next);viewer.append(top,stage,error,title,nav);document.body.append(viewer);
      const draw=()=>{
        const p=items[index],image=el('img');image.id='photo-full';image.alt=`${caption(activity)} · fotografie ${index+1}`;image.decoding='async';error.textContent='';
        image.addEventListener('error',()=>{if(stage.firstChild!==image)return;image.hidden=true;error.textContent='Fotografie není dostupná. Můžete přejít na další snímek.';});
        image.src=p.src;stage.replaceChildren(image);title.textContent=[caption(activity),p.caption].filter(Boolean).join(' · ');count.textContent=`${index+1} / ${items.length}`;prev.disabled=index===0;next.disabled=index===items.length-1;
      };
      state.drawPhoto=draw;
      prev.addEventListener('click',()=>{if(index>0){index--;draw();}});next.addEventListener('click',()=>{if(index<items.length-1){index++;draw();}});
      close.addEventListener('click',()=>viewer.close());
      viewer.addEventListener('cancel',e=>{e.preventDefault();e.stopPropagation();viewer.close();});
      viewer.addEventListener('keydown',e=>{if(e.key==='Escape')e.stopPropagation();if(e.key==='ArrowLeft'){e.preventDefault();prev.click();}if(e.key==='ArrowRight'){e.preventDefault();next.click();}});
      viewer.addEventListener('close',()=>{if(state.alive)opener?.focus();});
    }
    state.drawPhoto();if(!state.viewer.open)state.viewer.showModal();
  }
  items.forEach((p,i)=>{const card=button('');card.className='media-thumb';card.setAttribute('aria-label',`Otevřít fotografii ${i+1} z ${items.length}: ${caption(activity)}`);card.append(thumbnail(p,`${caption(activity)} · fotografie ${i+1}`));card.addEventListener('click',()=>openPhoto(i,card));grid.append(card);});
}
function mount(activity,container){
  destroy();container.replaceChildren();const state={container,alive:true};current=state;
  state.dialog=container.closest('dialog');state.onClose=()=>{if(current===state&&!state.dialog.open)destroy();};state.dialog?.addEventListener('close',state.onClose);
  const section=el('section',undefined,'media-route');section.append(el('h3','Trasa aktivity','media-heading'));
  const status=el('p',routeMessage(activity),'media-status');status.id='map-status';status.setAttribute('role','status');section.append(status);container.append(section);
  const routes=validRoutes(activity);
  if(routes.length){
    if(isVirtual(activity)){section.append(el('p',routeMessage(activity),'media-virtual media-status'));status.textContent='GPS trasa bez mapového podkladu';}
    const node=el('div',undefined,'media-map');node.id='detail-map';node.setAttribute('aria-label','GPS trasa aktivity; začátek zeleně, konec oranžově');section.append(node);
    if(globalThis.L){
      const L=globalThis.L,map=L.map(node,{zoomControl:true,attributionControl:true,scrollWheelZoom:false});state.map=map;
      for(const segment of routes)L.polyline(segment,{color:'#ca481d',weight:4,opacity:.95}).addTo(map);
      const points=routes.flat();
      L.circleMarker(points[0],{radius:6,color:'#fff',weight:2,fillColor:'#536c42',fillOpacity:1}).addTo(map).bindTooltip('Začátek');
      L.circleMarker(points[points.length-1],{radius:6,color:'#fff',weight:2,fillColor:'#ca481d',fillOpacity:1}).addTo(map).bindTooltip('Konec');
      const bounds=L.latLngBounds(points);map.fitBounds(bounds,{padding:[28,28],maxZoom:16});L.control.scale({imperial:false}).addTo(map);
      state.frame=requestAnimationFrame(()=>{if(state.alive){map.invalidateSize();map.fitBounds(bounds,{padding:[28,28],maxZoom:16});}});
      section.append(el('p','● Začátek · ● Konec · Přiblížení tlačítky + / −; posun tažením.','media-map-legend'));
      if(['http:','https:'].includes(globalThis.location?.protocol))basemapControl(state,section,status);
      else section.append(el('p','Volitelný internetový podklad: otevřete Spustit-prehled.cmd. Trasa a fotografie fungují i bez něj.','media-disclosure'));
    }else{node.hidden=true;status.textContent='Prohlížeč tras není dostupný. Zkontrolujte lokální soubory Leaflet; fotografie zůstávají dostupné.';}
  }
  gallery(activity,state);
  return ()=>{if(current===state)destroy();};
}
function badges(activity){
  const result=[];if(validRoutes(activity).length)result.push({kind:'route',label:isVirtual(activity)?'Virtuální GPS':'GPS'});
  const count=photos(activity).length;if(count)result.push({kind:'photos',label:`Foto · ${count}`});return result;
}
globalThis.StravaMedia={validRoutes,photos,routeMessage,areaLink,renderHeader,mount,destroy,badges};
})();
