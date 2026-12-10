"""Checks for the Makers Mill classes (category "classes") on the built events page and calendar feed.
Run after the build: python3 scripts/events_component.py && python3 scripts/build_calendar_feed.py && python3 scripts/test_classes.py"""
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import events_component as ec  # noqa: E402
import testlib  # noqa: E402

page = (ROOT / "index.html").read_text(encoding="utf-8")
feed = (ROOT / "calendar.ics").read_text(encoding="utf-8").replace("\r\n ", "")
data_path = ROOT / "data" / "events.json"
legacy_path = ROOT / "events" / "events-wolfeboro-v2.json"
data = json.loads(data_path.read_text(encoding="utf-8"))

# The builder's legacy sync copies whichever of the two data files is newer over the other,
# so they must stay byte-identical or a build can drop content.
assert data_path.read_bytes() == legacy_path.read_bytes(), "data/events.json and events/events-wolfeboro-v2.json differ"

all_classes = [e for e in data["events"] if e["category"] == "classes"]
assert all(e["id"].startswith("makers-mill-") for e in all_classes), "unexpected classes id"
# Past classes drop off the page on their own, so only classes the builder still shows are expected on it.
classes = [e for e in all_classes if testlib.is_live(e)]

# Classes is its own filter group
assert ("classes", "Classes", ("classes",)) in ec.GROUPS, "Classes missing from GROUPS"
assert ec.group_of("classes") == "classes"
if classes:
    assert '<button type="button" class="ev-chip ev-fchip k-classes" aria-pressed="false" data-f="classes">' in page, "Classes chip"
    assert 'data-f="classes"><span class="ev-dot" aria-hidden="true"></span>Classes</button>' in page, "Classes chip label"
else:
    assert 'data-f="classes"' not in page, "Classes chip shown with no classes on the page"
css = (ROOT / "assets/events/events-component.css").read_text(encoding="utf-8")
assert ".k-classes{" in css, "Classes color missing"

cards = re.findall(r'<li class="ev k-[^"]*"[^>]*>.*?</li>', page, re.S)
for e in classes:
    lis = [l for l in cards if 'data-cat="classes"' in l.split(">")[0] and ('href="%s"' % e["url"].replace("&", "&amp;")) in l]
    assert lis, "classes card missing on the page: %s" % e["id"]
    for li in lis:
        head = li.split(">")[0]
        # Classes stay hidden under All (like routine town meetings) and show when the Classes chip is tapped
        assert "ev-f-off" in head and " data-routine" in head, "classes card must be hidden under All: %s" % e["id"]
        assert e["venue"] == "Makers Mill, 23 Bay St" and e["town"] == "Wolfeboro", "place: %s" % e["id"]
        assert "Makers Mill, 23 Bay St, Wolfeboro" in li, "place line: %s" % e["id"]
        assert "against the organizer" in li, "fine print: %s" % e["id"]
    assert e.get("in_feed") is False, "classes must be in_feed false: %s" % e["id"]
    assert e["url"].startswith("https://www.makersmill.org/events/?eid="), "class link: %s" % e["id"]

# Month chip counts leave out the hidden classes, so they match what All shows
assert "position:relative" in css.split(".ev-mchip{")[1].split("}")[0], "month chip needs position:relative for the 360px fit"
all_visible = [c for c in cards if "ev-f-off" not in c.split(">")[0]]
assert not [c for c in all_visible if 'data-cat="classes"' in c.split(">")[0]], "a class is visible under All"

# Each month chip counts exactly the cards that show under All
for mid, n in re.findall(r'data-m="(m-\d{4}-\d{2})">[^<]*<span class="ev-n">(\d+)</span>', page):
    sec = re.search(r'<section class="ev-month" id="%s".*?</section>' % mid, page, re.S).group(0)
    shown = [c for c in re.findall(r'<li class="ev k-[^"]*"[^>]*>', sec) if "ev-f-off" not in c]
    assert int(n) == len(shown), "month chip count %s is %s but All shows %d" % (mid, n, len(shown))

# Kept out of the subscribed calendar feed
assert "makers-mill" not in feed, "a Makers Mill class is in calendar.ics"
assert "Makers Mill" not in feed, "Makers Mill appears in calendar.ics"

text = json.dumps(classes, ensure_ascii=False)
assert "\u2014" not in text and "\u2013" not in text, "dash in classes copy"
assert not re.search(r"\bbest\b", text, re.I), "'best' in classes copy"
print("ok: %d live classes, Classes chip present, classes hidden under All, none in calendar.ics, data files identical" % len(classes))
