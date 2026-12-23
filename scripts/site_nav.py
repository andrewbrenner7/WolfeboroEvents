#!/usr/bin/env python3
"""Inject the shared top nav into built pages that contain <!-- site-nav -->.

Also adds Open Graph and Twitter share tags, including og:image, when
data/home-banner.json is present (Events builds only). Stays pulls the
page templates but not this script or the banner json, so its pages do
not inherit Events share URLs.

Edit scripts/site_nav.json to add houses or links. Runs after the other build steps.
"""
import html, json, pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
cfg = json.loads((ROOT / "scripts" / "site_nav.json").read_text(encoding="utf-8"))
# "houses" holds the first menu link (currently "Home", pointing to /).
items = cfg["houses"] + cfg["links"]
SITE = "https://wolfeboroevents.com"
SITE_NAME = "Wolfeboro Events"


def share_tags():
    """Return the share-image meta block, or empty if this is not an Events build."""
    path = ROOT / "data" / "home-banner.json"
    if not path.is_file():
        return ""
    data = json.loads(path.read_text(encoding="utf-8"))
    stem = data["stem"]
    directory = data.get("dir", "assets/home").strip("/")
    og_name = "%s-og.jpg" % stem
    og_path = ROOT / directory / og_name
    if not og_path.is_file():
        sys.exit("missing share crop %s (run scripts/prepare_home_banner.py first)" % og_path.relative_to(ROOT))
    caption = data["caption"].strip()
    low = " ".join((caption, stem, directory, og_name)).lower()
    if "photo by" in low or "credit" in low:
        sys.exit("home banner caption and filenames should not include a photo credit")
    url = html.escape("%s/%s/%s" % (SITE, directory, og_name), quote=True)
    alt = html.escape(caption, quote=True)
    return (
        '  <meta property="og:image" content="%s" />\n'
        '  <meta property="og:image:width" content="1200" />\n'
        '  <meta property="og:image:height" content="630" />\n'
        '  <meta property="og:image:alt" content="%s" />\n'
        '  <meta property="og:site_name" content="%s" />\n'
        '  <meta name="twitter:card" content="summary_large_image" />\n'
        '  <meta name="twitter:image" content="%s" />\n'
    ) % (url, alt, html.escape(SITE_NAME, quote=True), url)


def inject_share(text, tags, here):
    if not tags:
        return text, False
    if 'property="og:image"' in text:
        return text, False
    if re.search(r'<meta property="og:url"', text):
        return re.sub(r'(<meta property="og:url"[^>]*/?>\n?)', r"\1" + tags, text, count=1), True
    title_m = re.search(r"<title>(.*?)</title>", text, re.S)
    desc_m = re.search(r'<meta name="description" content="([^"]*)"', text)
    title = title_m.group(1).strip() if title_m else SITE_NAME
    desc = desc_m.group(1) if desc_m else ""
    page_url = SITE + here
    basic = (
        '  <meta property="og:title" content="%s" />\n'
        '  <meta property="og:description" content="%s" />\n'
        '  <meta property="og:type" content="website" />\n'
        '  <meta property="og:url" content="%s" />\n'
    ) % (title, desc, html.escape(page_url, quote=True))
    block = basic + tags
    if re.search(r'<link rel="canonical"', text):
        return re.sub(r'(<link rel="canonical"[^>]*/?>\n?)', r"\1" + block, text, count=1), True
    if desc_m:
        return re.sub(r'(<meta name="description"[^>]*/?>\n?)', r"\1" + block, text, count=1), True
    if title_m:
        return re.sub(r"(</title>\n?)", r"\1" + block, text, count=1), True
    return text, False


NAV_DD_CSS = """<style id="nav-dd-css">
.nav-dd{position:relative;display:inline-flex;align-items:center}
.nav-dd-top{display:inline-flex;align-items:center}
.nav-dd-top>a{display:inline-flex;align-items:center;min-height:44px}
.nav-dd-btn{min-width:44px;min-height:44px;margin-left:2px;padding:0;border:0;background:transparent;color:inherit;font:inherit;font-size:1rem;cursor:pointer;display:inline-flex;align-items:center;justify-content:center;border-radius:8px}
.nav-dd-btn[aria-expanded="true"] span{display:inline-block;transform:rotate(180deg)}
.nav-dd-btn:focus-visible{outline:2px solid currentColor;outline-offset:2px}
/* nav fix 2026-12-16: keep the arrow toggle the same height and baseline as the other nav links, and compact so the menu wraps consistently */
.nav-links{align-items:center}
.nav-dd,.nav-dd-top{align-items:center}
.nav-dd-top>a{min-height:0}
.nav-dd-btn{position:relative;min-width:0;min-height:0;width:1.4em;height:auto;margin-left:1px;padding:0;border:0;background:transparent;font:inherit;font-size:1em;line-height:inherit;vertical-align:baseline;align-self:center}
.nav-dd-btn::before{content:"";position:absolute;top:50%;left:50%;width:44px;height:44px;transform:translate(-50%,-50%)}
/* nav jump fix 2026-12-16: Around Town pages load around-town.css, which gives the top nav links and logo a 44px minimum height; keep the top nav the same on every page */
.nav-links>a,.nav-dd-top>a{display:inline;min-height:0;align-items:normal}
.nav .brand{display:inline;min-height:0;align-items:normal}
.nav>.wrap{width:min(100% - 2rem,1100px)}
.nav-dd-menu{position:absolute;top:100%;left:0;z-index:30;min-width:13rem;margin:0;padding:6px;list-style:none;background:#fff;border:1px solid rgba(31,52,41,.18);border-radius:10px;box-shadow:0 8px 24px rgba(0,0,0,.12)}
.nav-dd-menu[hidden]{display:none}
.nav-dd-menu a{display:flex;align-items:center;min-height:44px;padding:0 10px;border-radius:6px;white-space:nowrap}
.nav-dd-menu a:hover{background:rgba(31,52,41,.06)}
@media (max-width:680px){.nav-dd-menu{left:0;right:auto;max-width:calc(100vw - 2rem)}}
</style>
"""
NAV_DD_JS = """<script id="nav-dd-js">
(function(){
  var d = document;
  function menu(b) { return d.getElementById(b.getAttribute("aria-controls")); }
  function closeAll(except) {
    [].forEach.call(d.querySelectorAll(".nav-dd-btn"), function(b) {
      if (b === except) return;
      b.setAttribute("aria-expanded", "false");
      var m = menu(b);
      if (m) m.hidden = true;
    });
  }
  [].forEach.call(d.querySelectorAll(".nav-dd-btn"), function(b) {
    b.addEventListener("click", function(e) {
      e.stopPropagation();
      var open = b.getAttribute("aria-expanded") === "true";
      closeAll(b);
      b.setAttribute("aria-expanded", open ? "false" : "true");
      var m = menu(b);
      if (!m) return;
      m.hidden = open;
      if (!open) {
        m.style.left = "0px";
        m.style.right = "auto";
        var r = m.getBoundingClientRect();
        if (r.right > d.documentElement.clientWidth - 8) {
          m.style.left = "auto";
          m.style.right = "0px";
        }
      }
    });
  });
  d.addEventListener("click", function(e) {
    if (!e.target.closest || !e.target.closest(".nav-dd")) closeAll();
  });
  d.addEventListener("keydown", function(e) {
    if (e.key === "Escape") {
      var o = d.querySelector('.nav-dd-btn[aria-expanded="true"]');
      closeAll();
      if (o) o.focus();
    }
  });
})();
</script>
"""
tags = share_tags()

# Highlights pages (data/highlights-<slug>.json) get the shared nav too, so a new meeting only adds its data file.
for _hl in sorted((ROOT / "data").glob("highlights-*.json")):
    cfg["pages"].setdefault("around-town/past-meetings/%s/index.html" % _hl.stem[len("highlights-"):], "/around-town/past-meetings/")
for rel, here in cfg["pages"].items():
    page = ROOT / rel
    if not page.exists():
        continue
    subs = cfg.get("around_town_pages") or []
    parts = []
    for i in items:
        cur = i["href"] == here or (i["href"] == "/around-town/" and here.startswith("/around-town/"))
        a = '<a href="%s"%s>%s</a>' % (html.escape(i["href"]), ' aria-current="page"' if cur else "", html.escape(i["label"]))
        if i["href"] == "/around-town/" and subs:
            menu = "".join('<li><a href="%s"%s>%s</a></li>' % (html.escape(x["href"]), ' aria-current="page"' if x["href"] == here else "", html.escape(x["label"]))
                           for x in subs)
            a = ('<span class="nav-dd"><span class="nav-dd-top">%s<button type="button" class="nav-dd-btn" aria-expanded="false" aria-controls="nav-dd-at" '
                 'aria-label="Around Town pages"><span aria-hidden="true">&#9662;</span></button></span>'
                 '<ul class="nav-dd-menu" id="nav-dd-at" hidden><li><a href="/around-town/"%s>Around Town home</a></li>%s</ul></span>'
                 % (a, ' aria-current="page"' if here == "/around-town/" else "", menu))
        parts.append(a)
    links = "".join(parts)
    nav_html = '<nav class="nav-links" aria-label="Site">%s</nav>' % links
    text = page.read_text(encoding="utf-8")
    notes = []
    if "<!-- site-nav -->" in text:
        text = text.replace("<!-- site-nav -->", nav_html)
        notes.append("nav")
    elif '<nav class="nav-links" aria-label="Site">' in text:
        text = re.sub(r'<nav class="nav-links" aria-label="Site">.*?</nav>', nav_html, text)
        notes.append("nav")
    if subs and "nav-dd-btn" in text:
        if 'id="nav-dd-css"' in text:
            # refresh the dropdown styles so CSS changes reach pages that already carry the block
            text = re.sub(r'<style id="nav-dd-css">.*?</style>', lambda m: NAV_DD_CSS, text, count=1, flags=re.S)
        else:
            text = text.replace("</head>", NAV_DD_CSS + "</head>", 1)
        if 'id="nav-dd-js"' not in text:
            text = text.replace("</body>", NAV_DD_JS + "</body>", 1)
    text, added = inject_share(text, tags, here)
    if added:
        notes.append("og")
    if notes:
        page.write_text(text, encoding="utf-8")
        print("%s: %s" % (rel, ", ".join(notes)))
