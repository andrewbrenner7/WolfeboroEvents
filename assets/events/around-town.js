/* around-town v1 2026-12: chip filters per section (shared card styles from events-component.css) */
(function(){var d=document,q=function(s,c){return[].slice.call((c||d).querySelectorAll(s))};
var n=new Date(),t=n.getFullYear()+"-"+("0"+(n.getMonth()+1)).slice(-2)+"-"+("0"+n.getDate()).slice(-2);
q("[data-end]").forEach(function(e){e.dataset.end<t&&(e.hidden=!0)});
q(".at-month").forEach(function(m){m.hidden=!q("li:not([hidden])",m).length});
q(".at-filters").forEach(function(f){var sec=f.parentNode,key=f.dataset.key,b=q("[data-f]",f),o=sec.querySelector(".at-count"),nm=sec.querySelector(".ev-nomatch");f.hidden=!1;
function ap(k,u){var lb=f.querySelector('[data-f="'+k+'"]'),name=lb.firstChild.textContent,c=0;
b.forEach(function(x){x.setAttribute("aria-pressed",x.dataset.f==k)});
q(".ev",sec).forEach(function(e){var on=k=="all"||(" "+(e.dataset.chips||"")+" ").indexOf(" "+k+" ")>-1;e.classList.toggle("ev-f-off",!on);on&&!e.hidden&&c++});
q(".at-month",sec).forEach(function(m){m.hidden=!q(".ev:not(.ev-f-off):not([hidden])",m).length});
nm&&(nm.hidden=c>0,nm.textContent="Nothing listed for "+name+" right now.");o&&(o.textContent="Showing "+c+" for "+name);
if(u&&history.replaceState){var p=new URL(location);k=="all"?p.searchParams.delete(key):p.searchParams.set(key,k);history.replaceState(null,"",p)}}
b.forEach(function(x){x.onclick=function(){ap(x.dataset.f,1)}});
var k=new URLSearchParams(location.search).get(key);k&&f.querySelector('[data-f="'+k+'"]')&&ap(k)})})();
