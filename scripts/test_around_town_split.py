"""Checks for the Around Town split (Dec 16, 2026): hub /around-town/ plus 5 subpages.

Run after the build: python3 scripts/test_around_town_split.py
"""
import html
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import testlib  # noqa: E402

SITE = "https://wolfeboroevents.com"
pages = testlib.around_town_pages()
hub = pages["/around-town/"]
SUBS = {
    "/around-town/meetings/": ("town-meetings", "Town Meetings"),
    "/around-town/past-meetings/": ("past-meetings", "Past Meetings"),
    "/around-town/classes/": ("classes", "Classes"),
    "/around-town/library/": ("library", "Library"),
    "/around-town/rec/": ("rec", "Rec and Town Info"),
}
sitemap = (ROOT / "sitemap.xml").read_text(encoding="utf-8")


def head(p, path):
    assert '<link rel="canonical" href="%s%s" />' % (SITE, path) in p, "canonical: %s" % path
    t = re.search(r"<title>(.*?)</title>", p)
    d = re.search(r'<meta name="description" content="([^"]+)"', p)
    assert t and t.group(1).strip(), "title: %s" % path
    assert d and d.group(1).strip(), "meta description: %s" % path
    assert "noindex" not in p, "noindex on %s" % path
    assert '<a href="/around-town/" aria-current="page">Around Town</a>' in p, "Around Town marked current in nav: %s" % path
    assert 'class="nav-dd-btn"' in p and 'id="nav-dd-js"' in p and 'id="nav-dd-css"' in p, "nav dropdown: %s" % path
    for bad in ("\u2014", "\u2013"):
        assert bad not in p, "em or en dash on %s" % path
    text = html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<script.*?<\/script>", " ", p, flags=re.S)))
    assert not re.search(r"what.s on|\bbest\b|favou?rite", text, re.I), "banned wording on %s" % path
    assert "Andrew and Julie" not in p
    return t.group(1), d.group(1)


# hub: This week, one tile per subpage, no section cards moved here by mistake
head(hub, "/around-town/")
assert "<h1>Around Town</h1>" in hub
assert 'id="this-week"' in hub, "hub keeps This week"
assert "{{UPDATED}}" not in hub and "Dates checked" in hub, "hub keeps the Updated line"
tiles = re.findall(r'<li class="at-tile"><a class="at-tile-link" href="([^"]+)"', hub)
assert tiles == list(SUBS), "hub tiles: %s" % tiles
for sid in ("town-meetings", "past-meetings", "classes", "library", "rec", "town-links"):
    assert 'id="%s"' % sid not in hub or sid == "x", "section %s still on the hub" % sid
assert '<li class="ev ' not in hub, "cards on the hub outside This week"
assert "https://wolfeboroevents.com/around-town/</loc>" in sitemap

# old anchors redirect to the new pages (real ids from the old single page)
m = re.search(r"var m=(\{.*?\}),h=location\.hash", hub)
assert m, "hub hash redirect script"
rmap = json.loads(m.group(1))
for old, new in {"#town-meetings": "/around-town/meetings/", "#past-meetings": "/around-town/past-meetings/",
                 "#classes": "/around-town/classes/", "#library": "/around-town/library/", "#rec": "/around-town/rec/",
                 "#town-links": "/around-town/rec/#town-links"}.items():
    assert rmap.get(old) == new, "hash redirect %s" % old
assert "location.replace" in hub

titles, descs = set(), set()
for path, (sid, label) in SUBS.items():
    p = pages[path]
    t, d = head(p, path)
    assert t not in titles and d not in descs, "duplicate title or description: %s" % path
    titles.add(t)
    descs.add(d)
    assert '<section class="ev-sec at-sec[^"]*" id="%s"' % sid in p or re.search(r'<section class="ev-sec at-sec[^"]*" id="%s"' % sid, p), "%s missing its section %s" % (path, sid)
    assert "<h1>%s</h1>" % html.escape(label) in p, "h1 on %s" % path
    assert '<a class="at-back" href="/around-town/">Back to Around Town</a>' in p and 'class="at-crumb"' in p, "back link on %s" % path
    for other in SUBS:
        if other != path:
            assert 'href="%s"' % other in p, "%s links to %s" % (path, other)
    assert 'href="%s" aria-current="page"' % path in p, "dropdown marks %s current" % path
    assert SITE + path + "</loc>" in sitemap, "sitemap missing %s" % path
    assert "cf-turnstile" not in p and "signup-form" not in p

# sections live on the right pages only
assert 'id="town-links"' in pages["/around-town/rec/"], "Useful town links on Rec and Town Info"
assert 'href="/around-town/past-meetings/"' in pages["/around-town/meetings/"], "meetings page links to Past Meetings"
assert 'data-key="past"' in pages["/around-town/past-meetings/"], "past meetings board filter"
assert "Every week at the library" in pages["/around-town/library/"] and "Library hours" in pages["/around-town/library/"]

# nav dropdown on every site page, with the 5 subpages, Around Town still right after Outdoors
for rel in ("index.html", "join/index.html", "outdoors/index.html", "restaurants/index.html"):
    p = (ROOT / rel).read_text(encoding="utf-8")
    nav = re.search(r'<nav class="nav-links" aria-label="Site">(.*?)</nav>', p, re.S).group(1)
    labels = re.findall(r">([^<]+)</a>", nav)
    assert labels.index("Around Town") == labels.index("Outdoors") + 1, (rel, labels)
    for path in SUBS:
        assert 'href="%s"' % path in nav, "%s dropdown missing %s" % (rel, path)
    assert 'aria-expanded="false"' in nav and 'type="button"' in nav, "%s dropdown button" % rel

print("ok: around town split (hub with %d tiles, %d subpages, hash redirects, sitemap, nav dropdown)" % (len(tiles), len(SUBS)))
