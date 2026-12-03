#!/usr/bin/env python3
"""Build /outdoors/index.html from data/outdoors.json and scripts/outdoors_template.html.

data/outdoors.json is the source of truth; wolfeborostays.com reuses the built page's <main>.
Run before site_nav.py and apply_turnstile_pages.py (see netlify.toml).

The page is a hand-set seasonal edition (data/outdoors.json "season": "winter", or spring, summer, fall).
Override with OUTDOORS_SEASON for tests. `python3 scripts/build_outdoors.py --season` prints the edition and exits."""
import base64, html, io, json, os, pathlib, sys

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
CYCLE = ("winter", "spring", "summer", "fall")
YEAR_ROUND = "year-round"
VALID_SEASONS = set(CYCLE) | {YEAR_ROUND}


def edition_of(data):
    """The edition to build: OUTDOORS_SEASON if set, otherwise data['season']. Both must be winter, spring, summer or fall."""
    forced = os.environ.get("OUTDOORS_SEASON", "").strip().lower()
    if forced:
        if forced not in CYCLE:
            raise SystemExit("OUTDOORS_SEASON must be winter, spring, summer or fall")
        return forced
    cur = (data.get("season") or "").strip().lower()
    if cur not in CYCLE:
        raise SystemExit('data/outdoors.json needs "season": "winter" (or spring, summer, fall)')
    if cur not in data.get("editions", {}):
        raise SystemExit("data/outdoors.json is missing editions.%s" % cur)
    return cur


def seasons_of(item):
    tags = item.get("seasons")
    name = item.get("name")
    if not tags or not isinstance(tags, list):
        raise SystemExit("outdoors item %r has no seasons list" % name)
    bad = [t for t in tags if t not in VALID_SEASONS]
    if bad:
        raise SystemExit("outdoors item %r has an unknown season %r" % (name, bad[0]))
    if YEAR_ROUND in tags and len(tags) > 1:
        raise SystemExit("outdoors item %r: year-round cannot be combined with other seasons" % name)
    return tags


def in_season(item, cur):
    tags = seasons_of(item)
    return YEAR_ROUND in tags or cur in tags


def feature_card(f):
    """The feature as an ordinary card, for editions when the Ski Gunstock band is not shown."""
    return {"name": f["name"], "seasons": f["seasons"], "highlights": f.get("highlights") or [],
            "town": f.get("town"), "drive": f["drive"], "body": f["body"],
            "tip": f["tip"], "source": f["link"], "photo": f.get("photo")}


def later_groups(items, cur):
    """Group leftover cards by the next seasons in calendar order. Each card appears once, under the earliest later season it fits."""
    nxt = [CYCLE[(CYCLE.index(cur) + k) % 4] for k in range(1, 4)]
    buckets = {k: [] for k in nxt}
    for i in items:
        tags = seasons_of(i)
        if YEAR_ROUND in tags:
            raise SystemExit("%r is year-round but was left for later in the year" % i["name"])
        for k in nxt:
            if k in tags:
                buckets[k].append(i)
                break
        else:
            raise SystemExit("%r has no later season to go in" % i["name"])
    return [(k, buckets[k]) for k in nxt if buckets[k]]


def layout(data, cur):
    """Place every card for one edition.

    Returns (band, highlights, anytime, rainy, later). band is the Gunstock feature when cur is winter, else None.
    A card appears in exactly one of: the band, highlights, good any time, rainy day, or the later list.
    later is a list of (season, items)."""
    ed = data["editions"][cur]
    by_name = {}
    for s in data["sections"]:
        for i in s.get("items") or []:
            n = i["name"]
            if n in by_name:
                raise SystemExit("duplicate card %r" % n)
            seasons_of(i)
            by_name[n] = i
    feature = data.get("feature")
    band = None
    if feature:
        seasons_of(feature)
        if cur == "winter":
            if feature.get("seasons") != ["winter"]:
                raise SystemExit("the feature must be tagged winter only")
            band = feature
        else:
            fc = feature_card(feature)
            if fc["name"] in by_name:
                raise SystemExit("feature name clashes with a card")
            by_name[fc["name"]] = fc

    used = set()
    highlights = []
    for name in ed["highlights"]:
        if name not in by_name:
            raise SystemExit("highlight %r is not a card" % name)
        if not in_season(by_name[name], cur):
            raise SystemExit("highlight %r is out of season for %s" % (name, cur))
        highlights.append(by_name[name])
        used.add(name)

    for n, i in by_name.items():
        hl = i.get("highlights") or []
        if cur in hl and n not in used:
            raise SystemExit("card %r is a %s highlight but is missing from editions.%s.highlights" % (n, cur, cur))
        if n in used and cur not in hl:
            raise SystemExit("card %r is in editions.%s.highlights but its highlights list does not include %s" % (n, cur, cur))

    anytime, rainy, leftover = [], [], []
    for n, i in by_name.items():
        if n in used:
            continue
        if in_season(i, cur):
            if i.get("place") == "rainy-day":
                rainy.append(i)
            elif YEAR_ROUND in i["seasons"]:
                anytime.append(i)
            else:
                raise SystemExit("%r is in season for %s but is not in highlights, good any time, or rainy day" % (n, cur))
        else:
            leftover.append(i)
    later = later_groups(leftover, cur)
    return band, highlights, anytime, rainy, later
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
    """The Ski Gunstock highlight band. Shown only in the winter edition, just under the intro."""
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


def text_block(s):
    """A section of plain paragraphs instead of cards (used for "Getting around downtown")."""
    src = " and ".join('<a href="%s" target="_blank" rel="noopener">%s</a>' % (E(u), E(n)) for n, u in s.get("sources", []))
    return ('<div class="od-text">%s%s</div>' % ("".join("<p>%s</p>" % E(p) for p in s["paras"]),
            '<p class="od-src">Details from %s</p>' % src if src else ""))


def grid_section(sec_id, title, lede, items):
    if not items:
        return ""
    return ('<section class="od-sec" id="%s"><div class="wrap"><h2 class="section-title">%s</h2><p class="lede">%s</p><div class="od-grid">%s</div></div></section>'
            % (sec_id, E(title), E(lede), "".join(card(i) for i in items)))


def later_block(groups, ed):
    if not groups:
        return ""
    labels = {"winter": "Winter", "spring": "Spring", "summer": "Summer", "fall": "Fall"}
    bits = []
    for k, its in groups:
        names = ", ".join(E(i["name"]) for i in its)
        bits.append("<p><strong>%s:</strong> %s.</p>" % (labels[k], names))
    return ('<section class="od-sec" id="later"><div class="wrap"><details class="od-later">'
            "<summary>%s</summary><p class=\"lede\">%s</p>%s</details></div></section>"
            % (E(ed["later_title"]), E(ed["later_lede"]), "".join(bits)))


cur = edition_of(d)
if "--season" in sys.argv:
    print(cur)
    sys.exit(0)

ed = d["editions"][cur]
band, highlights, anytime, rainy, later = layout(d, cur)
downtown = next(s for s in d["sections"] if s["id"] == "downtown")
rainy_sec = next(s for s in d["sections"] if s["id"] == "rainy-day")

toc_links = []
if band:
    toc_links.append((band["id"], band["section_title"]))
if highlights:
    toc_links.append(("highlights", ed["highlights_title"]))
if anytime:
    toc_links.append(("anytime", ed["anytime_title"]))
if rainy:
    toc_links.append(("rainy-day", rainy_sec["title"]))
toc_links.append(("downtown", downtown["title"]))
toc_links.append(("tips", "Tips"))
if later:
    toc_links.append(("later", ed["later_title"]))
toc = " · ".join('<a href="#%s">%s</a>' % (i, E(t)) for i, t in toc_links)

parts = ['  <section class="page-head"><div class="wrap">',
         '    <p class="eyebrow">%s</p>' % E(d["eyebrow"]),
         '    <h1>%s</h1>' % E(d["h1"]),
         '    <p class="sub">%s</p>' % E(ed["intro"]),
         '    <p class="toc">%s</p>' % toc,
         '  </div></section>']
if band:
    parts.append(feature_block(band))
parts.append(grid_section("highlights", ed["highlights_title"], ed["highlights_lede"], highlights))
parts.append(grid_section("anytime", ed["anytime_title"], ed["anytime_lede"], anytime))
if rainy:
    parts.append(grid_section("rainy-day", rainy_sec["title"], rainy_sec["lede"], rainy))
parts.append('<section class="od-sec" id="downtown"><div class="wrap"><h2 class="section-title">%s</h2><p class="lede">%s</p>%s</div></section>'
             % (E(downtown["title"]), E(downtown["lede"]), text_block(downtown)))
parts.append('<section class="od-sec" id="tips"><div class="wrap"><h2 class="section-title">%s</h2><ul class="od-tips">%s</ul><p class="footnote" style="margin-top:1.2rem;">%s</p></div></section>'
             % (E(d["tips_title"]), "".join("<li>%s</li>" % E(t) for t in d["tips"]), d["closing"]))
parts.append(later_block(later, ed))
main = "\n".join(p for p in parts if p)

items = (([{"name": band["name"], "source": band["link"], "photo": band.get("photo")}] if band else [])
         + highlights + anytime + rainy)
desc = ed.get("description") or d["description"]
ld = {"@context": "https://schema.org", "@graph": [
    {"@type": "WebPage", "@id": URL + "#webpage", "name": d["title"], "description": desc, "url": URL, "inLanguage": "en-US", "dateModified": d["updated"]},
    {"@type": "ItemList", "name": "Outdoor things to do near Wolfeboro", "itemListElement": [
        {"@type": "ListItem", "position": n + 1, "item": dict({"@type": "TouristAttraction", "name": i["name"], "url": i["source"][1]},
                     **({"image": SITE + "/assets/outdoors/%s-960.jpg" % i["photo"]["id"]} if i.get("photo") and _made.get(i["photo"]["id"]) else {}))}
        for n, i in enumerate(items)]}]}

page = (tpl.replace("{{TITLE_H}}", E(d["title"] + " | Wolfeboro Events"))
           .replace("{{DESC_H}}", E(desc))
           .replace("{{LD}}", json.dumps(ld, ensure_ascii=False).replace("</", "<\\/"))
           .replace("{{MAIN}}", main))
assert "{{" not in page
out = ROOT / "outdoors" / "index.html"
out.parent.mkdir(exist_ok=True)
out.write_text(page, encoding="utf-8")
print("outdoors: %s, %d items, %d with photos" % (cur, len(items), sum(1 for v in _made.values() if v)))
