#!/usr/bin/env python3
"""Build /outdoors/index.html from data/outdoors.json and scripts/outdoors_template.html.

data/outdoors.json is the source of truth; wolfeborostays.com reuses the built page's <main>.
Run before site_nav.py and apply_turnstile_pages.py (see netlify.toml)."""
import base64, html, io, json, pathlib

try:  # Pillow makes the photo sizes. Without it (or without the sources) cards simply render without photos.
    from PIL import Image
except ImportError:  # pragma: no cover
    Image = None

ROOT = pathlib.Path(__file__).resolve().parent.parent
d = json.loads((ROOT / "data" / "outdoors.json").read_text(encoding="utf-8"))
tpl = (ROOT / "scripts" / "outdoors_template.html").read_text(encoding="utf-8")
E = html.escape
URL = "https://wolfeboroevents.com/outdoors/"
SITE = "https://wolfeboroevents.com"
PHOTO_SRC = ROOT / "data" / "outdoors-photos"   # <id>.b64: a ~1200x800 JPEG, base64 (see scripts/prepare_outdoor_photo.py)
PHOTO_OUT = ROOT / "assets" / "outdoors"        # generated at build time, not committed
WIDTHS = (480, 960)
_made = {}


def make_photo(p):
    """Write 480 and 960 wide webp and jpg files for a photo. Return True if the photo can be shown."""
    pid = p["id"]
    if pid in _made:
        return _made[pid]
    src = PHOTO_SRC / (pid + ".b64")
    ok = False
    if Image is not None and src.is_file():
        im = Image.open(io.BytesIO(base64.b64decode(src.read_text()))).convert("RGB")
        PHOTO_OUT.mkdir(parents=True, exist_ok=True)
        for w in WIDTHS:
            r = im.resize((w, w * 2 // 3), Image.LANCZOS)
            r.save(PHOTO_OUT / ("%s-%d.jpg" % (pid, w)), "JPEG", quality=78, optimize=True, progressive=True)
            r.save(PHOTO_OUT / ("%s-%d.webp" % (pid, w)), "WEBP", quality=76, method=6)
        ok = True
    _made[pid] = ok
    return ok


def photo_html(p, sizes):
    """<picture> plus the small attribution line, or "" when the photo is not available."""
    if not p or not make_photo(p):
        return "", ""
    pid = p["id"]
    def ss(ext):
        return ", ".join("/assets/outdoors/%s-%d.%s %dw" % (pid, w, ext, w) for w in WIDTHS)
    pic = ('<div class="od-photo"><picture><source type="image/webp" srcset="%s" sizes="%s">'
           '<img src="/assets/outdoors/%s-960.jpg" srcset="%s" sizes="%s" width="960" height="640" alt="%s" loading="lazy" decoding="async">'
           '</picture></div>') % (ss("webp"), sizes, pid, ss("jpg"), sizes, E(p["alt"]))
    lic = ('<a href="%s" target="_blank" rel="noopener">%s</a>' % (E(p["license_url"]), E(p["license"]))
           if p.get("license_url") else E(p["license"]))
    credit = ('<p class="od-credit">Photo: <a href="%s" target="_blank" rel="noopener">%s</a> by %s, %s, via Wikimedia Commons. Cropped and resized.</p>'
              % (E(p["page"]), E(p["title"]), E(p["author"]), lic))
    return pic, credit

CARD_SIZES = "(max-width: 700px) calc(100vw - 3rem), 360px"
FEATURE_SIZES = "(max-width: 760px) calc(100vw - 2rem), 520px"

def require_name(i, where):
    name = (i.get("name") or "").strip()
    if not name:
        raise SystemExit("outdoors item is missing a title (%s)" % where)
    return name


def card(i):
    name = require_name(i, "card")
    pic, credit = photo_html(i.get("photo"), CARD_SIZES)
    out = ['<article class="od-card%s">' % (" has-photo" if pic else ""), pic,
           '<div class="od-head"><h3>%s</h3><span class="od-drive">%s</span></div>' % (E(name), E(i["drive"]))]
    if i.get("town"): out.append('<p class="od-town">%s</p>' % E(i["town"]))
    if i.get("stats"): out.append('<p class="od-stats">%s</p>' % E(i["stats"]))
    out.append('<p>%s</p>' % E(i["body"]))
    out.append('<p class="od-tip"><strong>Good to know:</strong> %s</p>' % E(i["tip"]))
    out.append('<p class="od-src">Details from <a href="%s" target="_blank" rel="noopener">%s</a></p>' % (E(i["source"][1]), E(i["source"][0])))
    out.append(credit)
    out.append('</article>')
    return "".join(out)


def feature_block(f):
    """The highlighted item near the top of the page (a nearby ski area)."""
    require_name(f, "feature")
    pic, credit = photo_html(f.get("photo"), FEATURE_SIZES)
    body = ['<div class="od-feature-body">',
            '<p class="od-kicker">%s</p>' % E(f["section_title"]),
            '<div class="od-head"><h3>%s</h3><span class="od-drive">%s</span></div>' % (E(f["name"]), E(f["drive"])),
            '<p class="od-town">%s</p>' % E(f["town"]),
            '<p>%s</p>' % E(f["body"]),
            '<p class="od-tip"><strong>Good to know:</strong> %s</p>' % E(f["tip"]),
            '<p><a class="od-link" href="%s" target="_blank" rel="noopener">%s</a></p>' % (E(f["link"][1]), E(f["link"][0]))]
    if f.get("drive_note"):
        body.append('<p class="od-src">%s</p>' % E(f["drive_note"]))
    body += [credit, '</div>']
    return ('<section class="od-sec od-feature-sec" id="%s" aria-labelledby="%s-h"><div class="wrap">'
            '<h2 class="section-title" id="%s-h">%s</h2>'
            '<article class="od-feature%s">%s%s</article></div></section>'
            % (E(f["id"]), E(f["id"]), E(f["id"]), E(f["section_title"]), " has-photo" if pic else "", pic, "".join(body)))

toc = " · ".join(([ '<a href="#%s">%s</a>' % (d["feature"]["id"], E(d["feature"]["section_title"])) ] if d.get("feature") else []) + ['<a href="#%s">%s</a>' % (s["id"], E(s["title"])) for s in d["sections"]])
parts = ['  <section class="page-head"><div class="wrap">',
         '    <p class="eyebrow">%s</p>' % E(d["eyebrow"]),
         '    <h1>%s</h1>' % E(d["h1"]),
         '    <p class="sub">%s</p>' % E(d["intro"]),
         '    <p class="toc">%s · <a href="#tips">Tips</a></p>' % toc,
         '  </div></section>']
def text_block(s):
    """A section of plain paragraphs instead of cards (used for "Getting around downtown")."""
    src = " and ".join('<a href="%s" target="_blank" rel="noopener">%s</a>' % (E(u), E(n)) for n, u in s.get("sources", []))
    return ('<div class="od-text">%s%s</div>' % ("".join("<p>%s</p>" % E(p) for p in s["paras"]),
            '<p class="od-src">Details from %s</p>' % src if src else ""))

if d.get("feature"):
    parts.append(feature_block(d["feature"]))

for s in d["sections"]:
    inner = text_block(s) if "paras" in s else '<div class="od-grid">%s</div>' % "".join(card(i) for i in s["items"])
    parts.append('<section class="od-sec" id="%s"><div class="wrap"><h2 class="section-title">%s</h2><p class="lede">%s</p>%s</div></section>'
                 % (s["id"], E(s["title"]), E(s["lede"]), inner))
parts.append('<section class="od-sec" id="tips"><div class="wrap"><h2 class="section-title">%s</h2><ul class="od-tips">%s</ul><p class="footnote" style="margin-top:1.2rem;">%s</p></div></section>'
             % (E(d["tips_title"]), "".join("<li>%s</li>" % E(t) for t in d["tips"]), d["closing"]))
main = "\n".join(parts)

items = ([{"name": d["feature"]["name"], "source": d["feature"]["link"], "photo": d["feature"].get("photo")}] if d.get("feature") else []) \
        + [i for s in d["sections"] for i in s.get("items", [])]
ld = {"@context": "https://schema.org", "@graph": [
    {"@type": "WebPage", "@id": URL + "#webpage", "name": d["title"], "description": d["description"], "url": URL, "inLanguage": "en-US", "dateModified": d["updated"]},
    {"@type": "ItemList", "name": "Outdoor things to do near Wolfeboro", "itemListElement": [
        {"@type": "ListItem", "position": n + 1, "item": dict({"@type": "TouristAttraction", "name": i["name"], "url": i["source"][1]},
                     **({"image": SITE + "/assets/outdoors/%s-960.jpg" % i["photo"]["id"]} if i.get("photo") and _made.get(i["photo"]["id"]) else {}))}
        for n, i in enumerate(items)]}]}

page = (tpl.replace("{{TITLE_H}}", E(d["title"] + " | Wolfeboro Events"))
           .replace("{{DESC_H}}", E(d["description"]))
           .replace("{{LD}}", json.dumps(ld, ensure_ascii=False).replace("</", "<\\/"))
           .replace("{{MAIN}}", main))
assert "{{" not in page
out = ROOT / "outdoors" / "index.html"
out.parent.mkdir(exist_ok=True)
out.write_text(page, encoding="utf-8")
print("outdoors: %d items, %d with photos" % (len(items), sum(1 for v in _made.values() if v)))
