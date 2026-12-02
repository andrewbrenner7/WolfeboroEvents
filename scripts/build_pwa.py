#!/usr/bin/env python3
"""Make wolfeboroevents.com installable (PWA) and add the calendar subscribe links.

Runs last in the build (see netlify.toml), after the pages exist and after
build_calendar_feed.py. It writes:
  assets/pwa/*.png          icons, drawn with Pillow (the site's calendar pin on cream)
  manifest.webmanifest      web app manifest
  offline/index.html        the friendly offline page
  sw.js                     service worker, versioned by a hash of the built site
and edits the built pages in place (idempotent, marker based):
  * head tags: manifest, theme-color, apple-touch-icon, iOS web app meta, assets/pwa.js
  * home page: "Subscribe to the calendar" under the Coming up heading
  * join page: the same block, plus a quiet Add to Home Screen tip

Stays pulls the page templates and builders from this repo but not this script,
so none of this reaches wolfeboroevents.com's neighbors.

Tune the look in the constants below. Icons are not tied to the seasonal banner
photo on purpose: an installed icon stays on a home screen all year.
"""
import hashlib
import html
import json
import pathlib
import re
import sys

from PIL import Image, ImageDraw

ROOT = pathlib.Path(__file__).resolve().parent.parent
ORIGIN = "https://wolfeboroevents.com"
FEED_HTTPS = ORIGIN + "/calendar.ics"
FEED_WEBCAL = "webcal://wolfeboroevents.com/calendar.ics"
FEED_GOOGLE = "https://calendar.google.com/calendar/r?cid=webcal%3A%2F%2Fwolfeboroevents.com%2Fcalendar.ics"

NAME = "Wolfeboro Events"
SHORT_NAME = "Wolfeboro"  # "Wolfeboro Events" is cut off on most home screens (about 12 characters)
DESCRIPTION = "Concerts, markets, holiday events and winter festivals in Wolfeboro and the Lakes Region."
CREAM = "#f6f1e8"  # site --cream: page background and header
PINE = "#2f4a3c"   # site --pine
THEME_COLOR = CREAM
BACKGROUND_COLOR = CREAM

PAGES = ["index.html", "join/index.html", "outdoors/index.html", "restaurants/index.html"]
HEAD_MARK = "<!-- we-pwa-head -->"
SUB_MARK = "<!-- we-subscribe -->"
A2HS_MARK = "<!-- we-a2hs -->"

# ---------------------------------------------------------------- icons

def _bezier(p0, p1, p2, p3, n=48):
    pts = []
    for i in range(n + 1):
        t = i / n
        a, b, c, d = (1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t ** 2, t ** 3
        pts.append((a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0], a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1]))
    return pts


def _pin_polygon():
    """The favicon's pin outline, in its 40 unit box."""
    import math
    pts = _bezier((35, 16), (35, 25), (26, 32), (20, 39))
    pts += _bezier((20, 39), (14, 32), (5, 25), (5, 16))[1:]
    for k in range(1, 48):  # top arc from the left edge over the top to the right edge
        ang = math.pi + math.pi * k / 48
        pts.append((20 + 15 * math.cos(ang), 16 + 15 * math.sin(ang)))
    return pts


def draw_icon(size, mark_frac, pad_bg=CREAM, supersample=4):
    """Calendar pin centred on a cream square. mark_frac is the pin height as a share of the icon."""
    S = size * supersample
    img = Image.new("RGB", (S, S), pad_bg)
    d = ImageDraw.Draw(img)
    # the pin spans x 5..35, y 6.5..39 in the 40 unit box
    scale = mark_frac * S / 32.5
    ox = S / 2 - 20 * scale
    oy = S / 2 - 22.75 * scale

    def P(x, y):
        return (ox + x * scale, oy + y * scale)

    def rr(x, y, w, h, r, fill):
        d.rounded_rectangle([P(x, y), P(x + w, y + h)], radius=r * scale, fill=fill)

    d.polygon([P(x, y) for x, y in _pin_polygon()], fill="#c2410c")
    rr(11, 9, 18, 15.5, 3, "#ffffff")
    rr(11, 9, 18, 4.5, 2, "#1b4fd1")
    d.rectangle([P(11, 11.5), P(29, 13.5)], fill="#1b4fd1")
    rr(14.2, 6.5, 2.6, 5, 1.3, "#1c2233")
    rr(23.2, 6.5, 2.6, 5, 1.3, "#1c2233")
    cx, cy = P(20, 19)
    r = 3 * scale
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill="#c2410c")
    return img.resize((size, size), Image.Resampling.LANCZOS)


ICONS = [
    # file, size, pin height share (maskable keeps the pin well inside the 80 percent safe circle)
    ("icon-192.png", 192, 0.66),
    ("icon-512.png", 512, 0.66),
    ("icon-maskable-512.png", 512, 0.46),
    ("apple-touch-icon-180.png", 180, 0.62),
]


def make_icons():
    out = ROOT / "assets" / "pwa"
    out.mkdir(parents=True, exist_ok=True)
    for name, size, frac in ICONS:
        img = draw_icon(size, frac)
        path = out / name
        img.save(path, format="PNG", optimize=True)
        chk = Image.open(path)
        if chk.size != (size, size) or chk.mode not in ("RGB", "RGBA"):
            sys.exit("bad icon %s" % name)
        print("  wrote assets/pwa/%s (%dx%d, %d bytes)" % (name, size, size, path.stat().st_size))


def write_manifest():
    manifest = {
        "id": "/",
        "name": NAME,
        "short_name": SHORT_NAME,
        "description": DESCRIPTION,
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "orientation": "portrait-primary",
        "lang": "en-US",
        "theme_color": THEME_COLOR,
        "background_color": BACKGROUND_COLOR,
        "categories": ["events", "lifestyle"],
        "icons": [
            {"src": "/assets/pwa/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
            {"src": "/assets/pwa/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
            {"src": "/assets/pwa/icon-maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
        ],
    }
    (ROOT / "manifest.webmanifest").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print("  wrote manifest.webmanifest")

# ---------------------------------------------------------------- html pieces

HEAD_TAGS = (
    HEAD_MARK + "\n"
    '  <link rel="manifest" href="/manifest.webmanifest" />\n'
    '  <link rel="apple-touch-icon" sizes="180x180" href="/assets/pwa/apple-touch-icon-180.png" />\n'
    '  <meta name="mobile-web-app-capable" content="yes" />\n'
    '  <meta name="apple-mobile-web-app-capable" content="yes" />\n'
    '  <meta name="apple-mobile-web-app-title" content="%s" />\n'
    '  <meta name="apple-mobile-web-app-status-bar-style" content="default" />\n'
    '  <script defer src="/assets/pwa.js"></script>\n' % html.escape(SHORT_NAME, quote=True)
)

PWA_CSS = """  <style id="we-pwa-css">
    .we-sub { margin: 0 0 1.5rem; padding: 1rem 1.15rem 1.1rem; background: #fff; border: 1px solid rgba(47,74,60,0.16); border-radius: 12px; max-width: 40rem; }
    .we-sub h2, .we-sub h3 { font-family: 'Cormorant Garamond', Georgia, serif; font-size: 1.3rem; font-weight: 600; line-height: 1.2; margin: 0 0 0.3rem; color: var(--pine-deep, #1f3429); }
    .we-sub p { margin: 0 0 0.7rem; color: var(--muted, #4f5d55); font-size: 0.97rem; }
    .we-sub-links { display: flex; flex-wrap: wrap; gap: 0.5rem 0.6rem; }
    .we-pill { display: inline-block; padding: 0.5rem 0.95rem; border: 1.5px solid var(--pine, #2f4a3c); border-radius: 999px; color: var(--pine, #2f4a3c); font-weight: 600; font-size: 0.93rem; text-decoration: none; background: transparent; }
    .we-pill:hover, .we-pill:focus-visible { background: var(--pine, #2f4a3c); color: #fff; }
    .we-copy-row { margin: 0; }
    .we-copy-row label { display: block; font-size: 0.88rem; margin-bottom: 0.3rem; }
    .we-copy { display: flex; gap: 0.5rem; max-width: 30rem; }
    .we-copy input { flex: 1 1 auto; min-width: 0; padding: 0.5rem 0.65rem; font: inherit; font-size: 0.88rem; color: var(--ink, #1e2420); background: var(--cream, #f6f1e8); border: 1px solid rgba(47,74,60,0.25); border-radius: 8px; }
    .we-copy button { flex: none; padding: 0.5rem 0.9rem; font: inherit; font-size: 0.9rem; font-weight: 600; color: var(--pine, #2f4a3c); background: transparent; border: 1.5px solid var(--pine, #2f4a3c); border-radius: 8px; cursor: pointer; }
    .we-copy button:hover, .we-copy button:focus-visible { background: var(--pine, #2f4a3c); color: #fff; }
    .we-sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }
    .we-extras { padding: 1.5rem 0 0; }
    .we-extras .we-wrap { width: min(100% - 2rem, 32rem); margin-inline: auto; }
    .we-extras .we-sub { max-width: none; }
    .we-a2hs-box { padding: 0.2rem 0.2rem 0; color: var(--muted, #4f5d55); font-size: 0.93rem; }
    .we-a2hs-box h2 { font-family: 'Cormorant Garamond', Georgia, serif; font-size: 1.15rem; font-weight: 600; margin: 0 0 0.3rem; color: var(--pine-deep, #1f3429); }
    .we-a2hs-box p { margin: 0 0 0.45rem; }
    .we-a2hs-box ul { margin: 0; padding-left: 1.1rem; }
    .we-a2hs-box li { margin: 0 0 0.25rem; }
    .we-a2hs-box[hidden] { display: none; }
  </style>
"""


def subscribe_block(uid, level):
    h = "h%d" % level
    return (
        SUB_MARK + "\n"
        '<div class="we-sub" id="calendar-subscribe">'
        '<%(h)s>Subscribe to the calendar</%(h)s>'
        "<p>Get every Wolfeboro event in your phone&#x27;s calendar. New ones show up on their own.</p>"
        '<p class="we-sub-links">'
        '<a class="we-pill" href="%(webcal)s">Add to Apple Calendar</a>'
        '<a class="we-pill" href="%(google)s" target="_blank" rel="noopener">Add to Google Calendar<span class="we-sr"> (opens in a new tab)</span></a>'
        "</p>"
        '<p class="we-copy-row"><label for="%(uid)s">Using Outlook or another app? Copy this link into it:</label>'
        '<span class="we-copy"><input id="%(uid)s" type="text" readonly value="%(https)s" />'
        '<button type="button" class="we-copybtn" data-copy="%(uid)s" hidden>Copy</button></span></p>'
        "</div>\n"
    ) % {"h": h, "webcal": FEED_WEBCAL, "google": FEED_GOOGLE, "https": FEED_HTTPS, "uid": uid}


A2HS_BLOCK = (
    A2HS_MARK + "\n"
    '<div class="we-a2hs-box we-a2hs" aria-labelledby="we-a2hs-h">'
    '<h2 id="we-a2hs-h">Keep Wolfeboro Events on your home screen</h2>'
    "<p>It opens like an app, and the last pages you looked at still load without a signal.</p>"
    "<ul>"
    "<li><strong>iPhone:</strong> in Safari, tap Share, then Add to Home Screen.</li>"
    "<li><strong>Android:</strong> open the browser menu, then tap Install app or Add to Home screen.</li>"
    "</ul></div>\n"
)


def edit_page(rel, text):
    changed = []
    if HEAD_MARK not in text:
        # one theme color everywhere, matching the manifest
        text, n = re.subn(r'<meta name="theme-color" content="[^"]*" ?/?>',
                          '<meta name="theme-color" content="%s" />' % THEME_COLOR, text, count=1)
        if not n:
            text = text.replace("</head>", '  <meta name="theme-color" content="%s" />\n</head>' % THEME_COLOR, 1)
        css = PWA_CSS if rel in ("index.html", "join/index.html") else ""
        text = text.replace("</head>", HEAD_TAGS + css + "</head>", 1)
        changed.append("head")
    if rel == "index.html" and SUB_MARK not in text:
        anchor = '<h2 class="section-title" id="coming-up-h">Coming up</h2>'
        if anchor not in text:
            print("  WARNING: coming-up heading not found on the home page; subscribe block skipped")
        else:
            text = text.replace(anchor, anchor + subscribe_block("we-ics-home", 3), 1)
            changed.append("subscribe")
    if rel == "join/index.html" and SUB_MARK not in text:
        extras = ('    <section class="we-extras" aria-label="More ways to follow Wolfeboro events"><div class="we-wrap">\n'
                  + subscribe_block("we-ics-join", 2) + A2HS_BLOCK + "    </div></section>\n  ")
        # Inside the .mail section: <main> is a flex row on this page, so a sibling would sit beside the signup box.
        m = re.search(r"</section>(\s*</main>)", text)
        if not m:
            print("  WARNING: end of the signup section not found on the join page; extras skipped")
        else:
            text = text[: m.start()] + extras.rstrip(" ") + "</section>" + text[m.start() + len("</section>"):]
            changed.append("subscribe+tip")
    return text, changed


def offline_page():
    return """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>You're offline | Wolfeboro Events</title>
  <meta name="description" content="You're offline right now. Pages you've already opened on Wolfeboro Events still work." />
  <link rel="icon" href="/favicon.svg" type="image/svg+xml" />
  <style>
    :root { --pine: #2f4a3c; --pine-deep: #1f3429; --cream: #f6f1e8; --ink: #1e2420; --muted: #4f5d55; }
    * { box-sizing: border-box; }
    body { margin: 0; min-height: 100vh; display: flex; flex-direction: column; background: var(--cream); color: var(--ink); font-family: 'Source Sans 3', system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif; line-height: 1.55; }
    header { padding: 0.9rem 1rem; }
    header img { height: 36px; width: auto; display: block; }
    main { flex: 1; width: min(100% - 2rem, 34rem); margin: 0 auto; padding: 2.5rem 0 3rem; }
    h1 { font-family: 'Cormorant Garamond', Georgia, serif; font-weight: 600; font-size: clamp(2rem, 7vw, 2.6rem); line-height: 1.12; margin: 0 0 0.8rem; color: var(--pine-deep); }
    p { margin: 0 0 1rem; color: var(--muted); font-size: 1.05rem; }
    .row { display: flex; flex-wrap: wrap; gap: 0.6rem; margin: 1.4rem 0 0; }
    .row a { display: inline-block; padding: 0.55rem 1rem; border: 1.5px solid var(--pine); border-radius: 999px; color: var(--pine); font-weight: 600; text-decoration: none; }
    .row a.primary { background: var(--pine); color: #fff; }
    .row a:focus-visible, .row a:hover { background: var(--pine-deep); border-color: var(--pine-deep); color: #fff; }
    footer { padding: 1rem; text-align: center; font-size: 0.85rem; color: var(--muted); }
  </style>
</head>
<body>
  <header><a href="/" aria-label="Wolfeboro Events home"><img src="/assets/logo/lockup-light.svg" alt="Wolfeboro Events" height="36" width="210" /></a></header>
  <main>
    <h1>Looks like you're offline</h1>
    <p>No signal right now, so we can't pull up the latest events. Once you're back online, tap the button below to get back to the calendar.</p>
    <p>Pages you've already opened on this device should still load, and they'll refresh themselves the next time you're connected.</p>
    <div class="row">
      <a class="primary" href="/">Try the home page</a>
      <a href="/restaurants/">Places to Eat</a>
      <a href="/outdoors/">Outdoors</a>
    </div>
  </main>
  <footer>&copy; 2026 Wolfeboro Events &middot; Wolfeboro, NH</footer>
</body>
</html>
"""

# ---------------------------------------------------------------- service worker

SW_TEMPLATE = r"""/* Wolfeboro Events service worker. Generated by scripts/build_pwa.py, so edit that file instead.
 *
 * Pages and data are network first: when you are online you always get the live copy,
 * and the cache is only used when the network fails, answers with a server error, or
 * takes longer than NET_TIMEOUT. Photos are cache first (their filenames change when the
 * seasonal banner changes). The cache names carry a hash of the built site, so each
 * deploy starts fresh caches and removes the old ones.
 */
var VERSION = "__VERSION__";
var PREFIX = "wolfeboro-events-";
var SHELL = PREFIX + "shell-" + VERSION;
var PAGES = PREFIX + "pages-" + VERSION;
var IMAGES = PREFIX + "images-" + VERSION;
var OFFLINE = "/offline/";
var SHELL_FILES = __SHELL_FILES__;
var PAGE_FILES = __PAGE_FILES__;
var MAX_PAGES = 30;
var MAX_IMAGES = 40;
var NET_TIMEOUT = 8000;

function fresh(url) { return new Request(url, { cache: "reload" }); }

self.addEventListener("install", function (event) {
  event.waitUntil(
    Promise.all([
      caches.open(SHELL).then(function (c) { return c.addAll(SHELL_FILES.map(fresh)); }),
      caches.open(PAGES).then(function (c) {
        return Promise.all(PAGE_FILES.map(function (u) { return c.add(fresh(u)).catch(function () {}); }));
      })
    ]).then(function () { return self.skipWaiting(); })
  );
});

self.addEventListener("activate", function (event) {
  var keep = [SHELL, PAGES, IMAGES];
  event.waitUntil(
    caches.keys().then(function (keys) {
      return Promise.all(keys.filter(function (k) { return k.indexOf(PREFIX) === 0 && keep.indexOf(k) < 0; })
        .map(function (k) { return caches.delete(k); }));
    }).then(function () { return self.clients.claim(); })
  );
});

function trim(name, max) {
  return caches.open(name).then(function (c) {
    return c.keys().then(function (keys) {
      return Promise.all(keys.slice(0, Math.max(0, keys.length - max)).map(function (k) { return c.delete(k); }));
    });
  });
}

function store(name, key, res, max) {
  var copy = res.clone();
  caches.open(name).then(function (c) { return c.put(key, copy); })
    .then(function () { return trim(name, max); }).catch(function () {});
}

function networkFirst(req, cacheName, isPage) {
  var url = new URL(req.url);
  var key = isPage ? url.origin + url.pathname : req.url;
  var hit = function () { return caches.match(key); };
  var fallback = function () {
    return hit().then(function (h) { return h || (isPage ? caches.match(OFFLINE) : undefined); });
  };
  return new Promise(function (resolve) {
    var settled = false, timer;
    function finish(res) {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      resolve(res || Response.error());
    }
    // A very slow connection: show the last copy rather than a blank screen.
    timer = setTimeout(function () { hit().then(function (h) { if (h) finish(h); }); }, NET_TIMEOUT);
    // no-cache makes the browser revalidate with the server instead of trusting its own HTTP cache.
    fetch(req, { cache: "no-cache" }).then(function (res) {
      if (res.ok) {
        store(cacheName, key, res, isPage ? MAX_PAGES : 500);
        finish(res);
      } else if (res.status >= 500) {
        fallback().then(function (h) { finish(h || res); });
      } else {
        finish(res);
      }
    }).catch(function () { fallback().then(finish); });
  });
}

function cacheFirst(req) {
  return caches.match(req).then(function (h) {
    if (h) return h;
    return fetch(req).then(function (res) {
      if (res.ok) store(IMAGES, req, res, MAX_IMAGES);
      return res;
    });
  });
}

self.addEventListener("fetch", function (event) {
  var req = event.request;
  if (req.method !== "GET" || req.headers.has("range")) return;
  var url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  var p = url.pathname;
  // Never touch the signup function, the calendar feed or per-event .ics files.
  if (p.indexOf("/.netlify/") === 0 || p === "/sw.js" || p === "/calendar.ics" || p.indexOf("/cal/") === 0) return;
  if (req.mode === "navigate") { event.respondWith(networkFirst(req, PAGES, true)); return; }
  if (req.destination === "image") { event.respondWith(cacheFirst(req)); return; }
  event.respondWith(networkFirst(req, SHELL, false));
});
"""


def read_pages():
    out = {}
    for rel in PAGES + ["offline/index.html"]:
        p = ROOT / rel
        if p.is_file():
            out[rel] = p.read_text(encoding="utf-8")
    return out


def shell_files(pages):
    found = {"/offline/", "/manifest.webmanifest", "/favicon.svg", "/assets/pwa.js"}
    for text in pages.values():
        for m in re.finditer(r'(?:href|src)="(/(?:assets|favicon)[^"?#]*\.(?:css|js|svg))"', text):
            found.add(m.group(1))
    found.discard("/offline/")
    return sorted(found) + ["/offline/"]


def page_urls(pages):
    urls = []
    for rel in PAGES:
        if rel in pages:
            urls.append("/" if rel == "index.html" else "/" + rel[: -len("index.html")])
    return urls


def write_sw(pages):
    shell = shell_files(pages)
    page_list = page_urls(pages)
    h = hashlib.sha256()
    for rel in sorted(pages):
        h.update(rel.encode() + b"\0" + pages[rel].encode("utf-8"))
    for url in shell:
        f = ROOT / url.lstrip("/")
        if f.is_file():
            h.update(url.encode() + b"\0" + f.read_bytes())
    h.update(SW_TEMPLATE.encode())
    version = h.hexdigest()[:12]
    body = (SW_TEMPLATE.replace("__VERSION__", version)
            .replace("__SHELL_FILES__", json.dumps(shell))
            .replace("__PAGE_FILES__", json.dumps(page_list)))
    (ROOT / "sw.js").write_text(body, encoding="utf-8")
    print("  wrote sw.js (version %s, %d shell files, %d pages)" % (version, len(shell), len(page_list)))


def check_no_dashes():
    """Everything this script writes must be free of em and en dashes."""
    pieces = [HEAD_TAGS, PWA_CSS, subscribe_block("x", 2), A2HS_BLOCK, offline_page(), SW_TEMPLATE, DESCRIPTION, NAME]
    for piece in pieces:
        if "\u2014" in piece or "\u2013" in piece:
            sys.exit("an em or en dash slipped into the generated copy")


def main():
    check_no_dashes()
    if not (ROOT / "calendar.ics").is_file():
        sys.exit("calendar.ics is missing; run scripts/build_calendar_feed.py first")
    if not (ROOT / "assets" / "pwa.js").is_file():
        sys.exit("assets/pwa.js is missing")
    print("pwa:")
    make_icons()
    write_manifest()
    (ROOT / "offline").mkdir(exist_ok=True)
    off = ROOT / "offline" / "index.html"
    off.write_text(offline_page(), encoding="utf-8")
    print("  wrote offline/index.html")
    for rel in PAGES + ["offline/index.html"]:
        p = ROOT / rel
        if not p.is_file():
            print("  skipped %s (not built)" % rel)
            continue
        text = p.read_text(encoding="utf-8")
        new, changed = edit_page(rel, text)
        if changed:
            p.write_text(new, encoding="utf-8")
            print("  %s: %s" % (rel, ", ".join(changed)))
    write_sw(read_pages())


if __name__ == "__main__":
    main()
