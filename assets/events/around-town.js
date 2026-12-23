/* around-town v2 2026-12: chip filters per section + optional Has recording toggle on Past Meetings */
(function(){var d=document,q=function(s,c){return[].slice.call((c||d).querySelectorAll(s))};
var n=new Date(),t=n.getFullYear()+"-"+("0"+(n.getMonth()+1)).slice(-2)+"-"+("0"+n.getDate()).slice(-2);
q("[data-end]").forEach(function(e){e.dataset.end<t&&(e.hidden=!0)});
q(".at-month").forEach(function(m){m.hidden=!q("li:not([hidden])",m).length});
q(".at-filters").forEach(function(f){var sec=f.parentNode,key=f.dataset.key,b=q("[data-f]",f),o=sec.querySelector(".at-count"),nm=sec.querySelector(".ev-nomatch");
var rb=sec.querySelector(".at-rec-filter"),rt=sec.querySelector("[data-rec-toggle]"),rn=rt&&rt.querySelector(".ev-n");
var cur="all",rec=false;
f.hidden=!1;if(rb)rb.hidden=!1;
function matchBoard(e,k){return k=="all"||(" "+(e.dataset.chips||"")+" ").indexOf(" "+k+" ")>-1}
function ap(k,r,u){cur=k;rec=!!r;
var lb=f.querySelector('[data-f="'+k+'"]'),name=lb.firstChild.textContent,c=0,rc=0;
b.forEach(function(x){x.setAttribute("aria-pressed",x.dataset.f==k)});
if(rt)rt.setAttribute("aria-pressed",rec?"true":"false");
q(".ev",sec).forEach(function(e){
var onB=matchBoard(e,k),hasR=e.dataset.hasRecording=="1";
if(onB&&hasR&&!e.hidden)rc++;
var on=onB&&(!rec||hasR);
e.classList.toggle("ev-f-off",!on);
if(on&&!e.hidden)c++});
if(rn)rn.textContent=rc;
q(".at-month",sec).forEach(function(m){m.hidden=!q(".ev:not(.ev-f-off):not([hidden])",m).length});
if(nm){nm.hidden=c>0;nm.textContent=rec?(k=="all"?"No recordings posted for past meetings right now.":"No recordings listed for "+name+" right now."):("Nothing listed for "+name+" right now.")}
if(o)o.textContent="Showing "+c+(rec?" with a recording":"")+" for "+name;
if(u&&history.replaceState){var p=new URL(location);
k=="all"?p.searchParams.delete(key):p.searchParams.set(key,k);
if(rt){rec?p.searchParams.set("recording","1"):p.searchParams.delete("recording")}
history.replaceState(null,"",p)}}
b.forEach(function(x){x.onclick=function(){ap(x.dataset.f,rec,1)}});
if(rt)rt.onclick=function(){ap(cur,!rec,1)};
var sp=new URLSearchParams(location.search),ik=sp.get(key),ir=rt&&sp.get("recording")=="1";
if((ik&&f.querySelector('[data-f="'+ik+'"]'))||ir){ap(ik&&f.querySelector('[data-f="'+ik+'"]')?ik:"all",ir,0)}})})();
