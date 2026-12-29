/* events-component v1.3 2026-12: category filters and search */
(function(){
var d=document,r=d.documentElement,q=function(s,c){return[].slice.call((c||d).querySelectorAll(s))},nav=d.querySelector("header.nav"),bar=d.querySelector(".ev-bar");
function sz(){nav&&r.style.setProperty("--ev-top",nav.offsetHeight+"px");bar&&r.style.setProperty("--ev-bar",bar.offsetHeight+"px")}sz();addEventListener("resize",sz);
var n=new Date(),t=n.getFullYear()+"-"+("0"+(n.getMonth()+1)).slice(-2)+"-"+("0"+n.getDate()).slice(-2);
q(".ev[data-end]").forEach(function(e){e.dataset.end<t&&(e.hidden=!0)});
var f=d.querySelector(".ev-filters"),o=d.getElementById("ev-count");if(!f)return;f.hidden=!1;var cl=d.getElementById("ev-civic-line");cl&&(cl.hidden=!1);
var b=q("[data-f]",f),current="all",month="";
var box=d.getElementById("ev-search"),input=d.getElementById("ev-search-input"),clearX=d.getElementById("ev-search-x"),
    empty=d.getElementById("ev-search-empty"),monthInfo=d.getElementById("ev-search-month"),
    monthText=d.getElementById("ev-search-month-text"),allMonths=d.getElementById("ev-search-all"),urlTimer;

function norm(s){
  s=String(s||"").toLowerCase();
  if(s.normalize)s=s.normalize("NFD").replace(/[\u0300-\u036f]/g,"");
  return s.replace(/[\u2018\u2019]/g,"'").replace(/\s+/g," ").trim();
}
function terms(){return input&&norm(input.value)?norm(input.value).split(" "):[];}

function ap(k,u){
  current=k;
  var lb=k=="all"?"":d.querySelector('[data-f="'+k+'"]').textContent,tot=0,shownStill=0;
  var words=terms(),searching=words.length>0;
  b.forEach(function(x){x.setAttribute("aria-pressed",x.dataset.f==k)});
  q(".ev-month").forEach(function(s){
    var c=0,sv=0,inMonth=!searching||!month||s.id==month;
    q(".ev,.ev-still span",s).forEach(function(e){
      var on=k=="all"?!e.hasAttribute("data-routine"):e.dataset.cat==k;
      if(on&&searching){
        if(e._searchText===undefined)e._searchText=norm(e.getAttribute("data-search")||"");
        var text=e._searchText;
        on=words.every(function(w){return text.indexOf(w)!==-1;});
      }
      e.classList.toggle("ev-f-off",!on);
      if(on&&!e.hidden){if(e.tagName=="LI")c++;else sv++;}
    });
    var st=s.querySelector(".ev-still");st&&(st.hidden=!sv);
    var m=s.querySelector(".ev-nomatch"),em=s.querySelector(".ev-empty");
    em&&(em.hidden=c>0);
    m.hidden=searching||k=="all"||c>0||!!em;
    m.textContent="No "+lb+" events this month.";
    s.hidden=searching&&(!inMonth||(c+sv)==0);
    if(!s.hidden){tot+=c;shownStill+=sv;}
    var ch=d.querySelector('[data-m="'+s.id+'"]');
    if(ch){ch.querySelector(".ev-n").textContent=c;ch.classList.toggle("ev-zero",!c);}
  });
  cl&&(cl.hidden=k=="civic");
  o.textContent="Showing "+tot+" "+(lb?lb+" ":"")+"events";
  if(box){
    clearX.hidden=!input.value;
    empty.hidden=!searching||(tot+shownStill)>0;
    if(searching&&tot+shownStill==0)o.textContent="No events match your search.";
    monthInfo.hidden=!searching||!month;
    if(searching&&month){
      var selected=d.getElementById(month);
      monthText.textContent="Month: "+(selected?selected.querySelector(".ev-month-h").textContent:"");
    }
    if(searching){
      q(".ev-mchip").forEach(function(c){
        if(month&&c.dataset.m==month)c.setAttribute("aria-current","true");
        else c.removeAttribute("aria-current");
      });
    }
  }
  if(u&&history.replaceState){
    try{
      var p=new URL(location);k=="all"?p.searchParams.delete("type"):p.searchParams.set("type",k);history.replaceState(null,"",p);
    }catch(err){}
  }
}
function saveQuery(){
  clearTimeout(urlTimer);
  urlTimer=setTimeout(function(){
    if(!history.replaceState)return;
    try{
      var p=new URL(location),v=input.value.trim();
      v?p.searchParams.set("q",v):p.searchParams.delete("q");
      if(p.href!==location.href)history.replaceState(null,"",p);
    }catch(err){}
  },300);
}
function clearSearch(){
  input.value="";
  month="";
  ap(current);
  saveQuery();
  try{input.focus({preventScroll:true});}catch(err){input.focus();}
}
b.forEach(function(x){x.onclick=function(){ap(x.dataset.f,1)}});
q("[data-f-go]").forEach(function(x){x.onclick=function(){var t=x.dataset.fGo;ap(t,1);var c=d.querySelector('[data-f="'+t+'"]');c&&c.focus()}});

var params=new URLSearchParams(location.search);
if(box&&input){
  box.hidden=false;
  input.value=params.get("q")||"";
  var initialMonth=location.hash.slice(1);
  if(input.value&&/^m-\d{4}-\d{2}$/.test(initialMonth)&&d.getElementById(initialMonth))month=initialMonth;
  input.addEventListener("input",function(){ap(current);saveQuery();});
  input.addEventListener("search",function(){ap(current);saveQuery();});
  input.addEventListener("keydown",function(e){
    if(e.key=="Enter"&&!e.isComposing){e.preventDefault();ap(current);input.blur();}
    else if(e.key=="Escape"&&input.value){e.preventDefault();clearSearch();}
  });
  q("[data-search-clear]").forEach(function(x){x.addEventListener("click",clearSearch);});
  q(".ev-mchip").forEach(function(ch){
    ch.addEventListener("click",function(e){
      if(e.button||e.metaKey||e.ctrlKey||e.shiftKey||e.altKey)return;
      month=ch.dataset.m;
      if(!terms().length)return;
      e.preventDefault();
      ap(current);
      var target=empty.hidden?d.getElementById(month):empty;
      if(target)target.scrollIntoView({block:"start",behavior:"auto"});
    });
  });
  allMonths.addEventListener("click",function(){
    month="";
    if(history.replaceState&&/^#m-\d{4}-\d{2}$/.test(location.hash)){
      try{history.replaceState(null,"",location.pathname+location.search+"#coming-up");}catch(err){}
    }
    ap(current);
  });
  addEventListener("pageshow",function(){ap(current);});
}
var k=params.get("type");
if(k&&d.querySelector('[data-f="'+(window.CSS&&CSS.escape?CSS.escape(k):k.replace(/["\\]/g,""))+'"]'))ap(k);
else if(box&&input&&input.value)ap("all");
if("IntersectionObserver"in window){var io=new IntersectionObserver(function(es){es.forEach(function(e){if(e.isIntersecting&&!(input&&norm(input.value))){q(".ev-mchip").forEach(function(c){c.dataset.m==e.target.id?c.setAttribute("aria-current","true"):c.removeAttribute("aria-current")})}})},{rootMargin:"-30% 0px -60% 0px"});q(".ev-month").forEach(function(s){io.observe(s)})}
})();
