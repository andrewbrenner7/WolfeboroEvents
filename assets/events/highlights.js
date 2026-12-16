/* highlights v1 2026-12: load the YouTube (nocookie) player for a clip only when its play button is tapped */
(function(){var d=document;
[].forEach.call(d.querySelectorAll(".hl-play"),function(b){b.addEventListener("click",function(){
var box=b.parentNode,f=d.createElement("iframe");
f.src=b.getAttribute("data-embed");f.title=b.getAttribute("aria-label").replace(/^Play /,"Playing ");
f.setAttribute("allow","accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share");
f.setAttribute("allowfullscreen","");f.setAttribute("referrerpolicy","strict-origin-when-cross-origin");
box.replaceChild(f,b);f.focus&&f.focus();
});});
})();
