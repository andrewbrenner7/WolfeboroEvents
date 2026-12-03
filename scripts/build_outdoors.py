#!/usr/bin/env python3
"""Build /outdoors/index.html from data/outdoors.json and scripts/outdoors_template.html.

data/outdoors.json is the source of truth; wolfeborostays.com reuses the built page's <main>.
Run before site_nav.py and apply_turnstile_pages.py (see netlify.toml).

The page is ordered by season. The current season comes from the build date in America/New_York (override with
OUTDOORS_TODAY=YYYY-MM-DD for tests and previews). `python3 scripts/build_outdoors.py --season` prints the current season and exits."""
import base64, datetime, html, io, json, os, pathlib, sys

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

# --- seasons (kept in this file because the Stays build fetches only a fixed list of Events files; scripts/test_outdoors_seasons.py loads this block) ---
CYCLE = ("winter", "spring", "summer", "fall")     # calendar order: winter is Dec to Feb
YEAR_ROUND = "year-round"


def season_for(day):
    """Season name for a date: winter Dec to Feb, spring Mar to May, summer Jun to Aug, fall Sep to Nov."""
    m = day.month
    return "winter" if m in (12, 1, 2) else "spring" if m in (3, 4, 5) else "summer" if m in (6, 7, 8) else "fall"


def today_et():
    """Build date in America/New_York. OUTDOORS_TODAY=YYYY-MM-DD overrides it (tests and previews)."""
    forced = os.environ.get("OUTDOORS_TODAY", "").strip()
    if forced:
        return datetime.date.fromisoformat(forced)
    try:
        from zoneinfo import ZoneInfo
        return datetime.datetime.now(ZoneInfo("America/New_York")).date()
    except Exception:  # no tz database on the build image: fall back to US Eastern standard time
        return (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=5)).date()


def season_order(cur):
    """Section order: the current season, then year-round, then the other seasons in calendar order starting with the next."""
    i = CYCLE.index(cur)
    return [cur, YEAR_ROUND] + [CYCLE[(i + k) % 4] for k in range(1, 4)]


def feature_card(f):
    """The feature as an ordinary card, for seasons when the Ski Gunstock band is not shown."""
    return {"name": f["name"], "seasons": f["seasons"], "town": f.get("town"), "drive": f["drive"], "body": f["body"],
            "tip": f["tip"], "source": f["link"], "photo": f.get("photo")}


def place_items(sections, feature, cur):
    """Return (band, groups). band is the feature to show as the winter highlight (only when cur is winter), else None.
    groups is a list of (key, items) in page order for every non-empty season group. A card with several seasons
    appears once, under the earliest group in season_order(cur) that its tags include. Sections with rotate false are skipped."""
    order = season_order(cur)
    placed = {k: [] for k in order}
    def put(item):
        tags = item.get("seasons")
        if not tags or not isinstance(tags, list):
            raise SystemExit("outdoors item %r has no seasons list" % item.get("name"))
        bad = [t for t in tags if t not in order]
        if bad:
            raise SystemExit("outdoors item %r has an unknown season %r" % (item.get("name"), bad[0]))
        if YEAR_ROUND in tags and len(tags) > 1:
            raise SystemExit("outdoors item %r: year-round cannot be combined with other seasons" % item.get("name"))
        for k in order:
            if k in tags:
                placed[k].append(item)
                return
    band = None
    if feature:
        if cur == "winter":
            if feature.get("seasons") != ["winter"]:
                raise SystemExit("the feature must be tagged winter only")
            band = feature
        else:
            put(feature_card(feature))
    for s in sections:
        if s.get("rotate") is False:
            continue
        for i in s["items"]:
            put(i)
    return band, [(k, placed[k]) for k in order if placed[k]]
# --- end seasons ---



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
    """The Ski Gunstock highlight band. Shown only in winter, inside the "This winter" section."""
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
    return ('<article class="od-feature%s" id="%s">%s%s</article>'
            % (" has-photo" if pic else "", E(f["id"]), pic, "".join(body)))

if "--season" in sys.argv:
    print(season_for(today_et()))
    sys.exit(0)

cur = season_for(today_et())
SS = d["season_sections"]
band, groups = place_items(d["sections"], d.get("feature"), cur)
pinned = [x for x in d["sections"] if x.get("rotate") is False]
toc_links = [(k, SS[k]["now_title"] if k == cur else SS[k]["title"]) for k, _ in groups] + [(x["id"], x["title"]) for x in pinned]
toc = " · ".join('<a href="#%s">%s</a>' % (i, E(t)) for i, t in toc_links)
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

for k, its in groups:
    c = SS[k]
    lead = feature_block(band) if (band and k == "winter") else ""
    parts.append('<section class="od-sec" id="%s"><div class="wrap"><h2 class="section-title">%s</h2><p class="lede">%s</p>%s<div class="od-grid">%s</div></div></section>'
                 % (k, E(c["now_title"] if k == cur else c["title"]), E(c["lede"]), lead, "".join(card(i) for i in its)))

for x in pinned:
    inner = text_block(x) if "paras" in x else '<div class="od-grid">%s</div>' % "".join(card(i) for i in x["items"])
    parts.append('<section class="od-sec" id="%s"><div class="wrap"><h2 class="section-title">%s</h2><p class="lede">%s</p>%s</div></section>'
                 % (x["id"], E(x["title"]), E(x["lede"]), inner))
parts.append('<section class="od-sec" id="tips"><div class="wrap"><h2 class="section-title">%s</h2><ul class="od-tips">%s</ul><p class="footnote" style="margin-top:1.2rem;">%s</p></div></section>'
             % (E(d["tips_title"]), "".join("<li>%s</li>" % E(t) for t in d["tips"]), d["closing"]))
main = "\n".join(parts)

items = ([{"name": band["name"], "source": band["link"], "photo": band.get("photo")}] if band else []) \
        + [i for _, its in groups for i in its] + [i for x in pinned for i in x.get("items", [])]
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
print("outdoors: %s, %d items, %d with photos" % (cur, len(items), sum(1 for v in _made.values() if v)))
