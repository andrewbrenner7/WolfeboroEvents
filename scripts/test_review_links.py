"""Checks for the review links code in scripts/build_restaurants.py and the Reviews line on /restaurants/. Run: python3 scripts/test_review_links.py
Unit checks use made-up data; the data check reads data/restaurants.json."""
import json
import pathlib
import re
import sys

here = pathlib.Path(__file__).resolve().parent
import html
import types

# The review links code sits between two marker comments in build_restaurants.py (so the Stays build, which fetches only that
# file, keeps working). Load just that block; importing the whole script would rebuild the page.
src = (here / "build_restaurants.py").read_text(encoding="utf-8")
block = src.split("# --- review links", 1)[1].split("# --- end review links ---", 1)[0]
block = block.split("\n", 1)[1]
ns = {"E": html.escape}
exec(block, ns)
rl = types.SimpleNamespace(**{k: ns[k] for k in ("validate", "line_html")})



class _Flag:  # lets the test flip SHOW_TRIPADVISOR inside the loaded block
    @staticmethod
    def set(v): ns["SHOW_TRIPADVISOR"] = v


G = "https://www.google.com/maps/search/?api=1&query=Thing+Wolfeboro+NH"
Y = "https://www.yelp.com/biz/thing-wolfeboro"
T = "https://www.tripadvisor.com/Restaurant_Review-g46278-d1-Reviews-Thing-Wolfeboro_New_Hampshire.html"


def place(**rv):
    return {"id": "x", "reviews": rv}


# line: only platforms with a URL, in order, plain links in a new tab, none -> no line
line = rl.line_html(place(google=G, yelp=Y, tripadvisor=T))
assert line.startswith('<p class="rs-reviews">Reviews: '), line
assert [m for m in re.findall(r">(Google|Yelp|Tripadvisor)</a>", line)] == ["Google", "Yelp", "Tripadvisor"]
assert line.count('target="_blank" rel="noopener"') == 3
assert rl.line_html(place(google=G)).count("<a ") == 1 and "Yelp" not in rl.line_html(place(google=G))
assert rl.line_html(place()) == "" and rl.line_html({"id": "x"}) == ""

# Tripadvisor switch
_Flag.set(False)
off = rl.line_html(place(google=G, tripadvisor=T))
assert "Tripadvisor" not in off and "Google" in off
assert rl.line_html(place(tripadvisor=T)) == ""
_Flag.set(True)

# validation
rl.validate([place(google=G, yelp=Y, tripadvisor=T)])
for k, bad in (("google", "http://www.google.com/maps/search/?api=1&query=x"), ("google", "https://example.com/maps/x"),
               ("google", "https://www.google.com/search?q=x"), ("yelp", "https://www.yelp.com/search?find_desc=x"),
               ("yelp", "https://example.com/biz/x"), ("tripadvisor", "https://www.tripadvisor.com/Hotel_Review-g1-d1.html"),
               ("tripadvisor", "http://www.tripadvisor.com/Restaurant_Review-g1-d1-Reviews-X.html"), ("bing", "https://bing.com/x")):
    try:
        rl.validate([place(**{k: bad})])
    except AssertionError:
        continue
    raise SystemExit("validate accepted a bad URL: %s %s" % (k, bad))

# data: every URL passes, none has tracking params
d = json.loads((here.parent / "data" / "restaurants.json").read_text(encoding="utf-8"))
rl.validate(d["restaurants"])
for r in d["restaurants"]:
    for k, u in (r.get("reviews") or {}).items():
        assert "utm_" not in u and "?start=" not in u and "#" not in u, (r["id"], u)
        assert "\u2014" not in u and "\u2013" not in u

# built page, when present
f = here.parent / "restaurants" / "index.html"
if f.exists():
    h = f.read_text(encoding="utf-8")
    cards = re.findall(r'<li class="rs" id="([^"]+)".*?</li>', h, re.S)
    assert len(cards) == len(d["restaurants"]), (len(cards), len(d["restaurants"]))
    n = 0
    for m in re.finditer(r'<li class="rs" id="([^"]+)".*?</li>', h, re.S):
        if 'class="rs-reviews"' in m.group(0):
            n += 1
            assert m.group(0).index('class="rs-reviews"') > m.group(0).index('class="rs-contact"') or "rs-contact" not in m.group(0)
    want = sum(1 for r in d["restaurants"] if any(r.get("reviews", {}).get(k) for k in ("google", "yelp", "tripadvisor")))
    assert n == want, (n, want)
    print("ok: %d cards, %d with a Reviews line" % (len(cards), n))
print("ok: review links")
