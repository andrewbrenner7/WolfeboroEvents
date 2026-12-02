/* Wolfeboro Events: registers the service worker, wires the copy-link buttons and
   hides the Add to Home Screen tip once the site is installed. No popups, no install prompts. */
(function () {
  var d = document;

  if ("serviceWorker" in navigator && window.isSecureContext) {
    window.addEventListener("load", function () {
      navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(function () {});
    });
  }

  function q(sel) { return [].slice.call(d.querySelectorAll(sel)); }

  q(".we-copybtn").forEach(function (btn) {
    var input = d.getElementById(btn.getAttribute("data-copy"));
    if (!input) return;
    btn.hidden = false;
    input.addEventListener("focus", function () { input.select(); });
    btn.addEventListener("click", function () {
      var done = function () {
        var old = btn.textContent;
        btn.textContent = "Copied";
        setTimeout(function () { btn.textContent = old; }, 1800);
      };
      if (navigator.clipboard && window.isSecureContext) {
        navigator.clipboard.writeText(input.value).then(done, function () { input.select(); });
      } else {
        input.select();
        try { if (d.execCommand("copy")) done(); } catch (e) { /* the text stays selected for a manual copy */ }
      }
    });
  });

  var installed = (window.matchMedia && matchMedia("(display-mode: standalone)").matches) || navigator.standalone === true;
  if (installed) {
    q(".we-a2hs").forEach(function (el) { el.hidden = true; });
  }
})();
