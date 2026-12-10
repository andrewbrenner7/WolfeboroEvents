#!/usr/bin/env python3
"""Checks the Menu link on /restaurants/ (data/restaurants.json "menu_url", rendered by scripts/build_restaurants.py).
Menu sits in the rs-contact line right after Website (or Facebook page / Menu and ordering) and before Book on Resy,
is absent when a place has no menu_url, and never repeats a link already on the card (except La Boca, whose Menu link
is its homepage by decision). Run: python3 scripts/test_restaurant_menus.py
"""
import copy, html, json, pathlib, re, subprocess, sys, tempfile

root = pathlib.Path(__file__).resolve().parent.parent
data = json.loads((root / "data" / "restaurants.json").read_text(encoding="utf-8"))
places = {r["id"]: r for r in data["restaurants"]}

def build(d):
    """Build /restaurants/ from a data dict into a temp copy of the repo layout, return the page HTML."""
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="rs-menu-test-"))
    for sub in ("data", "scripts"):
        (tmp / sub).mkdir()
    (tmp / "data" / "restaurants.json").write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    for f in ("build_restaurants.py", "restaurants_template.html"):
        (tmp / "scripts" / f).write_text((root / "scripts" / f).read_text(encoding="utf-8"), encoding="utf-8")
    p = subprocess.run([sys.executable, str(tmp / "scripts" / "build_restaurants.py")], capture_output=True, text=True)
    return p, (tmp / "restaurants" / "index.html")

def cards(h):
    out = {}
    for m in re.finditer(r'<li class="rs" id="([^"]+)"(.*?)(?=<li class="rs" id="|</ul>)', h, re.S):
        c = re.search(r'<p class="rs-contact">(.*?)</p>', m.group(2), re.S)
        links = re.findall(r'<a ([^>]*)>(.*?)</a>', c.group(1)) if c else []
        out[m.group(1)] = [(html.unescape(t), dict(re.findall(r'(\w+)="([^"]*)"', a))) for a, t in links]
    return out

# 1. Real data builds, and every place with a menu_url gets exactly one Menu link in the right spot.
p, page = build(data)
assert p.returncode == 0, p.stderr
cs = cards(page.read_text(encoding="utf-8"))
assert len(cs) == len(places)
with_menu = {i for i, r in places.items() if r.get("menu_url")}
shown = set()
for i, links in cs.items():
    labels = [t for t, _ in links]
    n = labels.count("Menu")
    assert n <= 1, "%s: Menu link appears %d times" % (i, n)
    if i in with_menu:
        assert n == 1, "%s: has menu_url but no Menu link" % i
        k = labels.index("Menu")
        site_idx = [j for j, t in enumerate(labels) if t in ("Website", "Facebook page", "Menu and ordering")]
        if site_idx:
            assert k == site_idx[0] + 1, "%s: Menu is not right after the website link: %s" % (i, labels)
        if "Book on Resy" in labels:
            assert k < labels.index("Book on Resy"), "%s: Menu is after Book on Resy: %s" % (i, labels)
        attrs = links[k][1]
        assert html.unescape(attrs.get("href", "")) == places[i]["menu_url"], (i, attrs)
        assert attrs.get("target") == "_blank" and attrs.get("rel") == "noopener", (i, attrs)
        shown.add(i)
    else:
        assert n == 0, "%s: shows Menu without menu_url" % i
assert shown == with_menu

# 2. The Barn at Pickering House has Website, Menu and Book on Resy, in that order.
barn = [t for t, _ in cs["the-barn-at-pickering-house"]]
assert barn.index("Website") < barn.index("Menu") < barn.index("Book on Resy"), barn

# 3. Places whose Website link is already the menu have no Menu link.
for i in ("wolfes-tavern", "hucks-hoagies", "saka"):
    assert "Menu" not in [t for t, _ in cs[i]], i
# 4. Grocery and farmers market cards (no_hours) have no Menu link.
for i, r in places.items():
    if r.get("no_hours"):
        assert "Menu" not in [t for t, _ in cs[i]], i

# 5. No Menu link points at the same URL as another link on the same card, except La Boca (homepage by decision).
norm = lambda u: html.unescape(u).rstrip("/")
for i, links in cs.items():
    menu = [a.get("href", "") for t, a in links if t == "Menu"]
    if not menu or i == "la-boca":
        continue
    others = [a.get("href", "") for t, a in links if t != "Menu"]
    assert norm(menu[0]) not in {norm(o) for o in others}, "%s: Menu repeats another link on the card" % i

# 6. Made-up data: removing menu_url removes the link; a bad menu_url fails the build.
d2 = copy.deepcopy(data)
for r in d2["restaurants"]:
    r.pop("menu_url", None)
p2, page2 = build(d2)
assert p2.returncode == 0, p2.stderr
assert ">Menu</a>" not in page2.read_text(encoding="utf-8")
d3 = copy.deepcopy(data)
for r in d3["restaurants"]:
    if r["id"] == "trenta":
        r["menu_url"] = "http://example.com/menu"
p3, _ = build(d3)
assert p3.returncode != 0 and "menu_url" in (p3.stderr + p3.stdout), "a non-https menu_url should fail the build"

print("ok: %d Menu links, each after Website and before Book on Resy; none without menu_url; none duplicated" % len(shown))
