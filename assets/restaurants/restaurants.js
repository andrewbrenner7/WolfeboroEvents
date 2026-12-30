/* Places to Eat page. Progressive enhancement: the page is complete without JS. */
(function(){
var d=document,q=function(s,r){return Array.prototype.slice.call((r||d).querySelectorAll(s))};
var list=d.querySelector('.rs-list'); if(!list) return;
var cards=q('.rs',list), DAYS=['mon','tue','wed','thu','fri','sat','sun'];
var tools=d.querySelector('.rs-tools'); tools.hidden=false;
function nowNY(){
  var p=new Intl.DateTimeFormat('en-US',{timeZone:'America/New_York',weekday:'short',hour:'numeric',minute:'numeric',hour12:false,year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date()),o={};
  p.forEach(function(x){o[x.type]=x.value});
  var wd=['mon','tue','wed','thu','fri','sat','sun'].indexOf(o.weekday.slice(0,3).toLowerCase());
  return {day:wd,min:(+o.hour%24)*60+(+o.minute),date:o.year+'-'+o.month+'-'+o.day};
}
function mins(t){var a=t.split(':');return +a[0]*60+ +a[1]}
function fmt(t){var a=t.split(':'),h=+a[0],m=a[1],s=h>=12?'p.m.':'a.m.';h=h%12||12;return h+(m==='00'?'':':'+m)+' '+s}
function rng(r){return fmt(r[0])+' to '+fmt(r[1])}
function isDate(s){
  var m=/^(\d{4})-(\d{2})-(\d{2})$/.exec(s);
  if(!m) return false;
  var y=+m[1],mo=+m[2],day=+m[3],dt=new Date(Date.UTC(y,mo-1,day));
  return dt.getUTCFullYear()===y&&dt.getUTCMonth()===mo-1&&dt.getUTCDate()===day;
}
function state(c,n){
  var st=c.dataset.status,h=JSON.parse(c.dataset.hours),re=c.dataset.reopens||'';
  if(st==='closed_for_season') return {k:'closed',t:'Closed for the season'+(re?' (back '+re+')':'')};
  if(st==='preorder_only') return {k:'unknown',t:'Pre-order only right now'};
  if(st==='temporarily_closed'){
    if(isDate(re)){
      if(n.date<re) return {k:'closed',t:'Closed for a break until '+c.dataset.reopensText};
    }else{
      var back=re.trim();
      if(back) back=back.replace(/^(Early|Mid|Late)\b/i,function(w){return w.toLowerCase();});
      return {k:'closed',t:'Temporarily closed'+(back?' (back '+back+')':'')};
    }
  }
  var td=h[DAYS[n.day]];
  if(td===null||td===undefined) return {k:'unknown',t:'Hours not confirmed, call ahead'};
  if(!td.length) return {k:'closed',t:'Closed today'};
  for(var i=0;i<td.length;i++){var a=mins(td[i][0]),b=mins(td[i][1]);
    if(n.min>=a&&n.min<b) return {k:'open',t:'Open now, until '+fmt(td[i][1]),open:true};}
  for(i=0;i<td.length;i++){if(n.min<mins(td[i][0])) return {k:'closed',t:'Closed now, opens at '+fmt(td[i][0])};}
  return {k:'closed',t:'Closed now'};
}
function today(c,n){
  var h=JSON.parse(c.dataset.hours),td=h[DAYS[n.day]];
  if(td===null||td===undefined) return '';
  return td.length?'Today: '+td.map(rng).join(', '):'Closed today';
}
var nOpen=null;
function paint(){
  var n=nowNY();
  cards.forEach(function(c){
    if(c.dataset.nohours){c.dataset.now='no';return}
    var s=state(c,n), b=c.querySelector('.rs-state');
    b.className='rs-badge rs-state rs-b-'+(s.k==='open'?'open':s.k==='closed'?'closed':'unknown'); b.textContent=s.t;
    c.dataset.now=s.open?'open':'no'; c.classList.toggle('is-closed',s.k==='closed');
    var t=c.querySelector('.rs-today'); if(t&&c.dataset.status==='open') t.textContent=today(c,n);
    q('tr',c).forEach(function(r){r.classList.toggle('is-today',r.dataset.d===DAYS[n.day])});
  });
}
var cat='all',openOnly=false,term='';
var chips=q('[data-f]',tools),ob=d.getElementById('rs-open'),sb=d.getElementById('rs-q'),cnt=d.getElementById('rs-count');
function apply(){
  var shown=0,lab=cat==='all'?'':d.querySelector('[data-f="'+cat+'"]').dataset.label.toLowerCase();
  cards.forEach(function(c){
    var ok=(cat==='all'||c.dataset.cats.split(' ').indexOf(cat)>-1)&&(!openOnly||c.dataset.now==='open')&&(!term||c.dataset.search.indexOf(term)>-1);
    c.hidden=!ok; if(ok) shown++;
  });
  chips.forEach(function(x){x.setAttribute('aria-pressed',x.dataset.f===cat)});
  ob.setAttribute('aria-pressed',openOnly);
  var m=d.getElementById('rs-none'); m.hidden=shown>0;
  cnt.textContent=shown+' '+(shown===1?'place':'places')+(lab?' ('+lab+')':'')+(openOnly?' open now':'');
  setUrl();
  syncMap();
}
function setUrl(){
  var u=new URL(location.href);
  cat==='all'?u.searchParams.delete('type'):u.searchParams.set('type',cat);
  mapOn?u.searchParams.set('view','map'):u.searchParams.delete('view');
  history.replaceState(null,'',u);
}
var mapBox=d.getElementById('rs-map'), listBtn=d.getElementById('rs-view-list'), mapBtn=d.getElementById('rs-view-map');
var mapOn=false, map=null, markers=[];
function ensureMap(){
  if(map||!mapBox||typeof L==='undefined') return;
  map=L.map(mapBox,{scrollWheelZoom:true,attributionControl:true});
  L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',{
    maxZoom:19,
    attribution:'&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
  }).addTo(map);
  cards.forEach(function(c){
    if(!c.dataset.lat||!c.dataset.lng) return;
    var lat=+c.dataset.lat, lng=+c.dataset.lng;
    if(!isFinite(lat)||!isFinite(lng)) return;
    var color=c.style.borderLeftColor||'#4a7c8c';
    var nameEl=c.querySelector('h3');
    var name=nameEl?nameEl.textContent.trim():c.id;
    var catEl=c.querySelector('.rs-cat');
    var catLabel=catEl?catEl.textContent.trim():'';
    var cid=c.dataset.cid||'';
    var html='<div class="rs-popup"><strong><a href="#'+c.id+'">'+name.replace(/&/g,'&amp;').replace(/</g,'&lt;')+'</a></strong>';
    if(catLabel) html+='<p class="rs-popup-cat">'+catLabel.replace(/&/g,'&amp;').replace(/</g,'&lt;')+'</p>';
    if(cid) html+='<a class="rs-popup-gmaps" href="https://www.google.com/maps?cid='+cid+'" target="_blank" rel="noopener">Open in Google Maps</a>';
    html+='</div>';
    var mk=L.circleMarker([lat,lng],{radius:8,weight:2,color:'#1f3429',fillColor:color,fillOpacity:0.95});
    mk.bindPopup(html,{maxWidth:240});
    mk._card=c;
    markers.push(mk);
  });
}
// If Leaflet was not in the page head (Stays copies only /assets/ tags), load it from the same CDN.
function withLeaflet(fn){
  if(typeof L!=='undefined'){ fn(); return; }
  withLeaflet._q=withLeaflet._q||[];
  withLeaflet._q.push(fn);
  if(withLeaflet._loading) return;
  withLeaflet._loading=true;
  var css='https://unpkg.com/leaflet@1.9.4/dist/leaflet.css';
  if(!d.querySelector('link[href="'+css+'"]')){
    var l=d.createElement('link');
    l.rel='stylesheet'; l.href=css;
    l.integrity='sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY=';
    l.crossOrigin=''; d.head.appendChild(l);
  }
  var s=d.createElement('script');
  s.src='https://unpkg.com/leaflet@1.9.4/dist/leaflet.js';
  s.integrity='sha256-20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo=';
  s.crossOrigin='';
  s.onload=function(){ withLeaflet._loading=false; var q=withLeaflet._q.splice(0); q.forEach(function(f){f()}); };
  s.onerror=function(){ withLeaflet._loading=false; };
  d.head.appendChild(s);
}
function syncMap(){
  if(!mapOn||!mapBox) return;
  if(typeof L==='undefined'){ withLeaflet(syncMap); return; }
  ensureMap();
  if(!map) return;
  var shown=[];
  markers.forEach(function(mk){
    var ok=!mk._card.hidden;
    if(ok){ if(!map.hasLayer(mk)) mk.addTo(map); shown.push(mk.getLatLng()); }
    else if(map.hasLayer(mk)) map.removeLayer(mk);
  });
  if(shown.length===1) map.setView(shown[0],16);
  else if(shown.length) map.fitBounds(L.latLngBounds(shown).pad(0.18),{maxZoom:16});
  else map.setView([43.5846,-71.2128],14);
  setTimeout(function(){ if(map) map.invalidateSize(); },0);
}
function showMap(on){
  mapOn=!!on;
  if(mapBox) mapBox.hidden=!mapOn;
  list.classList.toggle('is-map-on', mapOn);
  if(listBtn) listBtn.setAttribute('aria-pressed', mapOn?'false':'true');
  if(mapBtn) mapBtn.setAttribute('aria-pressed', mapOn?'true':'false');
  setUrl();
  if(mapOn) syncMap();
}
if(listBtn) listBtn.addEventListener('click',function(){showMap(false)});
if(mapBtn) mapBtn.addEventListener('click',function(){showMap(true)});
chips.forEach(function(x){x.addEventListener('click',function(){cat=x.dataset.f;apply()})});
ob.addEventListener('click',function(){openOnly=!openOnly;apply()});
sb.addEventListener('input',function(){term=sb.value.trim().toLowerCase();apply()});
var t=new URLSearchParams(location.search).get('type'); if(t&&d.querySelector('[data-f="'+t+'"]')) cat=t;
var wantMap=new URLSearchParams(location.search).get('view')==='map';
paint(); apply(); if(wantMap) showMap(true);
setInterval(function(){paint();apply()},60000);
})();
