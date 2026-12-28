"""Checks for the Makers Mill classes (category "classes").

Classes live on the Around Town page (/around-town/), with All classes, Adults and Kids and teens
chips. They are off the Events page (no Classes chip there) and out of calendar.ics.
Run after the build: python3 scripts/events_component.py && python3 scripts/site_nav.py && python3 scripts/build_calendar_feed.py && python3 scripts/test_classes.py"""
import datetime as dt
import json
import os
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import events_component as ec  # noqa: E402
import sys as _s, pathlib as _p
_s.path.insert(0, str(_p.Path(__file__).resolve().parent))
import testlib  # noqa: E402

page = (ROOT / "index.html").read_text(encoding="utf-8")
at_page = (ROOT / "around-town" / "classes" / "index.html").read_text(encoding="utf-8")
feed = (ROOT / "calendar.ics").read_text(encoding="utf-8").replace("\n ", "")
data_path = ROOT / "data" / "events.json"
legacy_path = ROOT / "events" / "events-wolfeboro-v2.json"
data = json.loads(data_path.read_text(encoding="utf-8"))
today = testlib.today().isoformat()

# data/events.json is the source of truth; the builder keeps the legacy copy identical to it.
assert data_path.read_bytes() == legacy_path.read_bytes(), "data/events.json and events/events-wolfeboro-v2.json differ"

classes = [e for e in data["events"] if e["category"] == "classes"]
assert classes, "no classes in the data"
assert all(e["id"].startswith("makers-mill-") for e in classes), "unexpected classes id"
assert ec.group_of("classes") == "classes"

# No Classes chip and no class cards on the Events page
assert 'data-f="classes"' not in page and ">Classes</button>" not in page, "Classes chip is still on Events"
assert "makersmill.org/events/?eid=" not in page, "a class card is on the Events page"

# Around Town: Classes section with age chips, one card per upcoming class
sec = re.search(r'<section class="ev-sec at-sec[^"]*" id="classes".*?</section>', at_page, re.S).group(0)
assert 'data-key="ages"' in sec
for k, label in (("all", "All classes"), ("adults", "Adults"), ("kids", "Kids and teens")):
    assert 'data-f="%s">%s<span class="ev-n">' % (k, label) in sec, "chip %s" % label
cards = re.findall(r'<li class="ev k-classes[^"]*"[^>]*>.*?</li>', sec, re.S)
want = {"adults": "adults", "kids": "kids", "all-ages": "adults kids"}
for e in classes:
    if e["end"] < today:
        continue
    lis = [l for l in cards if 'data-id="%s"' % e["id"] in l]
    assert len(lis) == 1, "class card missing on Around Town: %s" % e["id"]
    li = lis[0]
    assert 'data-chips="%s"' % want[e["audience"]] in li, "age chips: %s" % e["id"]
    assert e["venue"] == "Makers Mill, 23 Bay St" and e["town"] == "Wolfeboro", "place: %s" % e["id"]
    assert "Makers Mill, 23 Bay St, Wolfeboro" in li, "place line: %s" % e["id"]
    assert "against the organizer" in li, "fine print: %s" % e["id"]
    assert e.get("in_feed") is False, "classes must be in_feed false: %s" % e["id"]
    assert e["url"].startswith("https://www.makersmill.org/events/?eid="), "class link: %s" % e["id"]

# Events month chips still count exactly the cards All shows, and still fit at 360px
css = (ROOT / "assets/events/events-component.css").read_text(encoding="utf-8")
assert "position:relative" in css.split(".ev-mchip{")[1].split("}")[0], "month chip needs position:relative for the 360px fit"
for mid, n in re.findall(r'data-m="(m-\d{4}-\d{2})">[^<]*<span class="ev-n">(\d+)</span>', page):
    s = re.search(r'<section class="ev-month" id="%s".*?</section>' % mid, page, re.S).group(0)
    shown = [c for c in re.findall(r'<li class="ev k-[^"]*"[^>]*>', s) if "ev-f-off" not in c]
    assert int(n) == len(shown), "month chip count %s is %s but All shows %d" % (mid, n, len(shown))

# Kept out of the subscribed calendar feed
assert "makers-mill" not in feed and "Makers Mill" not in feed, "a Makers Mill class is in calendar.ics"

# Sold Out: a reusable "sold_out": true flag shows a visible "Sold Out" label on the class card
# (Around Town classes, and the Around Town hub "This week" list) while the class stays listed.
sold = {e["id"] for e in data["events"] if e.get("sold_out") is True}
assert all(isinstance(e.get("sold_out", False), bool) for e in data["events"]), "sold_out must be true or false"
hub = (ROOT / "around-town" / "index.html").read_text(encoding="utf-8")
week = re.search(r'<section class="ev-sec at-sec[^"]*" id="this-week".*?</section>', hub, re.S)
week = week.group(0) if week else ""
week_end = (dt.date.fromisoformat(today) + dt.timedelta(days=6)).isoformat()
for e in classes:
    if e["end"] < today:
        continue
    li = [l for l in cards if 'data-id="%s"' % e["id"] in l][0]
    if e["id"] in sold:
        assert e.get("status", "confirmed") == "confirmed", "sold out class must stay confirmed: %s" % e["id"]
        assert '<span class="ev-status ev-soldout">Sold Out</span>' in li, "Sold Out label missing: %s" % e["id"]
    else:
        assert "Sold Out" not in li, "Sold Out label on a class that is not sold out: %s" % e["id"]
    if e["start"] <= week_end and e["end"] >= today:
        rows = [w for w in re.findall(r"<li data-end=[^>]*>.*?</li>", week, re.S) if e["url"] in w]
        for w in rows:
            assert ("Sold Out" in w) == (e["id"] in sold), "This week Sold Out label mismatch: %s" % e["id"]
assert ".ev-soldout{" in css, "Sold Out label style missing"

text = json.dumps(classes, ensure_ascii=False)
assert "\u2014" not in text and "\u2013" not in text, "dash in classes copy"
assert not re.search(r"\bbest\b", text, re.I), "'best' in classes copy"
print("ok: %d classes on Around Town with age chips, none on Events, none in calendar.ics, data files identical" % len(classes))
