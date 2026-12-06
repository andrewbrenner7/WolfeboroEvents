#!/usr/bin/env python3
"""Checks that every Places to Eat card has map coordinates and a pin on the built page.
Run after the restaurants build: python3 scripts/build_restaurants.py && python3 scripts/test_restaurants_map.py
"""
import json, pathlib, re

here = pathlib.Path(__file__).resolve()
root = here.parent.parent
data = json.loads((root / "data" / "restaurants.json").read_text(encoding="utf-8"))
places = data["restaurants"]
# Wolfeboro area, with a little room for South Wolfeboro and North Main
BOX = (43.54, 43.62, -71.24, -71.16)

missing = [r["id"] for r in places if not isinstance(r.get("lat"), (int, float)) or not isinstance(r.get("lng"), (int, float))]
assert not missing, "missing lat/lng: %s" % missing
outside = [r["id"] for r in places if not (BOX[0] <= r["lat"] <= BOX[1] and BOX[2] <= r["lng"] <= BOX[3])]
assert not outside, "lat/lng outside Wolfeboro area: %s" % outside
pairs = [(round(r["lat"], 7), round(r["lng"], 7)) for r in places]
dups = [p for p in set(pairs) if pairs.count(p) > 1]
assert not dups, "duplicate coordinates: %s" % dups
assert len(places) >= 44

page = root / "restaurants" / "index.html"
if page.exists():
    h = page.read_text(encoding="utf-8")
    cards = re.findall(r'<li class="rs" id="([^"]+)"[^>]*>', h)
    assert len(cards) == len(places), (len(cards), len(places))
    pinned = re.findall(r'<li class="rs" id="([^"]+)"[^>]*data-lat="([^"]+)" data-lng="([^"]+)"', h)
    assert len(pinned) == len(places), "built page is missing pins: have %d, want %d" % (len(pinned), len(places))
    ids = {r["id"] for r in places}
    assert {p[0] for p in pinned} == ids
    assert 'id="rs-map"' in h
    assert '\u2014' not in h and '\u2013' not in h
    print("ok: %d map pins, all in the Wolfeboro area" % len(pinned))
else:
    print("ok: %d places have lat/lng (built page not present)" % len(places))
