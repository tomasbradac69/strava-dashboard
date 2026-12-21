const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const path=require('node:path');
test('media stylesheet provides a compact ribbon, bounded detail map, wider dialog and responsive layout',()=>{
 const file=path.join(__dirname,'media-ui.css');assert.ok(fs.existsSync(file),'media stylesheet exists');const css=fs.readFileSync(file,'utf8');
 assert.match(css,/#detail\s*\{[^}]*max-width:\s*1050px/);assert.match(css,/\.media-map\s*\{[^}]*height:\s*360px/);assert.match(css,/\.media-ribbon\s*\{/);assert.match(css,/@media\s*\(max-width:\s*600px\)/);assert.match(css,/#photo-viewer/);assert.match(css,/\.media-thumb img\[hidden\]/);assert.ok(!css.includes('url('),'no remotely loaded decorative assets');
});
// Minimal DOM/Leaflet adapters: no network or dependency installation in unit tests.
class Node {
 constructor(tag){this.tagName=tag;this.children=[];this.listeners={};this.attributes={};this.dataset={};this.style={};this.hidden=false;this.textContent='';}
 get firstChild(){return this.children[0];}
 get parentNode(){return this.parent;}
 append(...nodes){for(const n of nodes){n.parent=this;this.children.push(n);}}
 replaceChildren(...nodes){this.children=[];this.append(...nodes);}
 setAttribute(k,v){this.attributes[k]=String(v);}
 addEventListener(k,f){(this.listeners[k]??=[]).push(f);}
 removeEventListener(k,f){this.listeners[k]=(this.listeners[k]||[]).filter(x=>x!==f);}
 dispatchEvent(e){for(const f of this.listeners[e.type]||[])f(e);return true;}
 click(){if(!this.disabled)this.dispatchEvent({type:'click',target:this});}
 remove(){if(this.parent)this.parent.children=this.parent.children.filter(x=>x!==this);}
 showModal(){this.open=true;}
 close(){this.open=false;this.dispatchEvent({type:'close'});}
 focus(){this.focused=true;}
 closest(tag){return this.tagName===tag?this:this.parent?.closest(tag);}
}
function all(n){return [n,...n.children.flatMap(all)];}
function setup(protocol='file:'){
 const body=new Node('body'),document={body,createElement:t=>new Node(t),getElementById:id=>all(body).find(n=>n.id===id)};
 const maps=[],tiles=[],frames=[];
 const L={map:(node,options)=>{const m={node,options,layers:[],removed:false,fitBounds(b,o){this.bounds=b;this.fitOptions=o;return this;},invalidateSize(){this.invalidated=true;},remove(){this.removed=true;},removeLayer(l){this.layers=this.layers.filter(x=>x!==l);}};maps.push(m);return m;},polyline:(points,options)=>({points,options,addTo(m){m.layers.push(this);return this;}}),circleMarker:(point,options)=>({point,options,addTo(m){m.layers.push(this);return this;},bindTooltip(){return this;}}),latLngBounds:p=>p,control:{scale:()=>({addTo(){}})},tileLayer:(url,options)=>{const t={url,options,events:{},on(k,f){this.events[k]=f;return this;},off(){this.events={};return this;},addTo(m){m.layers.push(this);return this;}};tiles.push(t);return t;}};
 const ctx={document,L,location:{protocol},requestAnimationFrame:f=>{frames.push(f);return frames.length;},cancelAnimationFrame(){},CustomEvent:class{constructor(type,options){this.type=type;Object.assign(this,options);}},setTimeout,clearTimeout};
 vm.runInNewContext(fs.readFileSync(path.join(__dirname,'media-ui.js'),'utf8'),ctx);
 const root=new Node('section');body.append(root);
 return {m:ctx.StravaMedia,root,body,document,maps,tiles,frames,byId:id=>document.getElementById(id)};
}
const activity={id:'a',name:'Výlet <script>',date:'2025-03-01',route:{status:'ok',segments:[[[50,14],[51,15]],[[52,16],[53,17]]]},photos:[{src:'assets/photos/a.jpg',thumb:'assets/thumbs/a.jpg'},{src:'assets/photos/b.jpg',thumb:'assets/thumbs/b.jpg'}]};
test('header is a maximum three-image local thumbnail ribbon with activity navigation',()=>{
 const s=setup();let selected;s.root.addEventListener('strava-open-activity',e=>selected=e.detail.id);
 s.m.renderHeader({ownerName:'Ukázkový sportovec',heroPhotos:[...activity.photos.map(p=>({...p,activityId:'a',name:activity.name,date:activity.date})),{src:'assets/photos/c.jpg',thumb:'assets/thumbs/c.jpg'},{src:'assets/photos/d.jpg'}]},s.root);
 const images=all(s.root).filter(n=>n.tagName==='img');assert.equal(images.length,3);assert.equal(images[0].src,'assets/thumbs/a.jpg');assert.equal(images[0].loading,'lazy');
 const buttons=all(s.root).filter(n=>n.tagName==='button');buttons[0].click();assert.equal(selected,'a');assert.ok(all(s.root).some(n=>n.textContent.includes('Výlet <script>')));
 s.m.renderHeader({heroPhotos:[]},s.root);assert.equal(s.root.children.length,0);
});
test('mount draws separate local routes, endpoints, scale and cleans the old map without tiles',()=>{
 const s=setup();s.m.mount(activity,s.root);assert.equal(s.maps.length,1);assert.equal(s.tiles.length,0);
 const map=s.maps[0];assert.equal(map.layers.filter(l=>l.points).length,2);assert.equal(map.layers.filter(l=>l.point).length,2);assert.equal(map.bounds.length,4);s.frames.forEach(f=>f());assert.equal(map.invalidated,true);
 assert.match(s.byId('map-status').textContent,/GPS trasa bez mapového podkladu/);assert.ok(all(s.root).some(n=>n.textContent.includes('Spustit-prehled.cmd')));assert.ok(!s.byId('load-basemap')||s.byId('load-basemap').disabled);
 s.m.mount({route:{status:'no-gps'}},s.root);assert.equal(map.removed,true);assert.match(s.byId('map-status').textContent,/neobsahuje GPS/);s.m.destroy();assert.equal(s.root.children.length,0);
});
test('online basemap requires click, discloses privacy, removes failed tiles and leaves the route',()=>{
 const s=setup('http:');s.m.mount(activity,s.root);assert.equal(s.tiles.length,0);
 assert.ok(all(s.root).some(n=>/IP/.test(n.textContent)&&/fotografie/.test(n.textContent)));
 s.byId('load-basemap').click();assert.equal(s.tiles.length,1);const t=s.tiles[0];assert.equal(t.url,'https://tile.openstreetmap.org/{z}/{x}/{y}.png');assert.equal(t.options.keepBuffer,0);assert.equal(t.options.updateWhenIdle,true);assert.match(t.options.attribution,/OpenStreetMap/);
 t.events.tileerror();assert.ok(!s.maps[0].layers.includes(t));assert.match(s.byId('map-status').textContent,/nepodařilo/);assert.equal(s.maps[0].layers.filter(l=>l.points).length,2);assert.equal(s.byId('load-basemap').disabled,false);
 s.byId('load-basemap').click();s.tiles[1].events.load();assert.match(s.byId('map-status').textContent,/OpenStreetMap/);s.m.destroy();
});
test('missing thumbnails never fetch originals before the user opens a photo',()=>{
 const s=setup();s.m.mount({photos:[{src:'assets/photos/a.jpg'}]},s.root);assert.ok(all(s.root).filter(n=>n.tagName==='img').every(n=>!n.src||!n.src.startsWith('assets/photos/')));all(s.byId('detail-gallery')).find(n=>n.tagName==='button').click();assert.equal(s.byId('photo-full').src,'assets/photos/a.jpg');
});
test('virtual warning survives online tiles and old cleanup cannot destroy a newer mount',()=>{
 const s=setup('https:');const cleanup=s.m.mount({...activity,route:{...activity.route,virtual:true}},s.root);s.byId('load-basemap').click();s.tiles[0].events.load();assert.ok(all(s.root).some(n=>/Virtuální trasa/.test(n.textContent)));
 s.m.mount(activity,s.root);cleanup();assert.equal(s.maps[1].removed,false);s.m.destroy();s.frames.forEach(f=>f());assert.equal(s.maps[1].invalidated,undefined);
});
test('gallery loads only thumbnails until clicked and lightbox supports navigation, errors and isolated Escape',()=>{
 const s=setup();s.m.mount(activity,s.root);const gallery=s.byId('detail-gallery');assert.ok(gallery);assert.equal(s.byId('photo-viewer'),undefined);
 const imgs=all(gallery).filter(n=>n.tagName==='img');assert.equal(imgs.length,2);assert.ok(imgs.every(n=>n.src.startsWith('assets/thumbs/')&&n.loading==='lazy'));
 all(gallery).find(n=>n.tagName==='button').click();const viewer=s.byId('photo-viewer');assert.equal(viewer.open,true);assert.equal(s.byId('photo-full').src,activity.photos[0].src);assert.match(s.byId('photo-count').textContent,/1 \/ 2/);
 s.byId('photo-next').click();assert.equal(s.byId('photo-full').src,activity.photos[1].src);assert.equal(s.byId('photo-next').disabled,true);
 s.byId('photo-full').dispatchEvent({type:'error'});assert.match(s.byId('photo-error').textContent,/není dostupná/);
 s.byId('photo-prev').click();assert.equal(s.byId('photo-full').hidden,false);assert.equal(s.byId('photo-error').textContent,'');
 let stopped=false,prevented=false;viewer.dispatchEvent({type:'cancel',preventDefault(){prevented=true;},stopPropagation(){stopped=true;}});assert.equal(viewer.open,false);assert.equal(stopped,true);assert.equal(prevented,true);
 s.m.mount({photos:[]},s.root);assert.equal(s.byId('photo-viewer'),undefined);assert.match(s.byId('detail-gallery').children[0].textContent,/fotografie/);s.m.destroy();
});
