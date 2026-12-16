"""Checks for the Around Town page (/around-town/) and the town meetings feed.

Run after the build:
  EVENTS_TODAY=2026-12-09 python3 scripts/events_component.py && python3 scripts/site_nav.py \
    && python3 scripts/build_calendar_feed.py && python3 scripts/test_around_town.py
Optional: CALENDAR_REF=<path to calendar.ics built from main> also checks calendar.ics byte for byte.
"""
import datetime as dt
import html
import json
import os
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import events_component as ec  # noqa: E402
import build_calendar_feed as feedmod  # noqa: E402

import sys as _s, pathlib as _p
_s.path.insert(0, str(_p.Path(__file__).resolve().parent))
import testlib  # noqa: E402
TODAY = testlib.today()
cfg = json.loads((ROOT / "scripts" / "events_component_config.json").read_text(encoding="utf-8"))[0]
CATS = set(cfg["around_town_categories"])
assert CATS == {"civic", "classes", "library", "rec"}, CATS
data = json.loads((ROOT / "data" / "events.json").read_text(encoding="utf-8"))
at = json.loads((ROOT / "data" / "around-town.json").read_text(encoding="utf-8"))
events_page = (ROOT / "index.html").read_text(encoding="utf-8")
hub = (ROOT / "around-town" / "index.html").read_text(encoding="utf-8")
page = testlib.around_town_all()
_m = __import__("re").search(r'data-built-at="([^"]+)"', page)
NOW = dt.datetime.fromisoformat(_m.group(1)) if _m else dt.datetime.combine(TODAY, dt.time(0, 0))
cal = (ROOT / "calendar.ics").read_bytes()
town = (ROOT / "town-meetings.ics").read_bytes().decode("utf-8")
town_u = town.replace("\r\n ", "")


def upcoming(e):
    if e.get("occurrences"):
        return any(str(o["date"] if isinstance(o, dict) else o) >= TODAY.isoformat() for o in e["occurrences"])
    return str(e["end"]) >= TODAY.isoformat()


ev = [e for e in data["events"] if e["category"] in CATS]
live = [e for e in ev if upcoming(e) and e.get("status", "confirmed") == "confirmed"]
by = lambda c: [e for e in live if e["category"] == c]
civic, classes, library, rec = by("civic"), by("classes"), by("library"), by("rec")
civic = [e for e in civic if not testlib.has_started(e)]
major = [e for e in civic if e.get("major")]


def section(sid):
    m = re.search(r'<section class="ev-sec at-sec[^"]*" id="%s".*?</section>' % sid, page, re.S)
    assert m, "section missing: %s" % sid
    return m.group(0)


def cards(block):
    return re.findall(r'<li class="ev k-[^"]*"[^>]*>.*?</li>', block, re.S)


def ids(block):
    return [re.search(r'data-id="([^"]+)"', c).group(1) for c in cards(block)]


# ---- nav and page basics
assert '<a href="/around-town/" aria-current="page">Around Town</a>' in page, "Around Town nav (current)"
assert '<a href="/around-town/">Around Town</a>' in events_page, "Around Town in the Events nav"
nav = re.search(r'<nav class="nav-links" aria-label="Site">(.*?)</nav>', events_page).group(1)
labels = re.findall(r">([^<]+)</a>", nav)
assert labels.index("Around Town") == labels.index("Outdoors") + 1, labels
assert "<h1>Around Town</h1>" in page
assert '<link rel="canonical" href="https://wolfeboroevents.com/around-town/" />' in page
assert "https://wolfeboroevents.com/around-town/" in (ROOT / "sitemap.xml").read_text()
assert "__TURNSTILE_SITE_KEY__" in (ROOT / "scripts" / "events_component_template.html").read_text(), "Turnstile placeholder kept in the template"
assert "cf-turnstile" not in page and "signup-form" not in page, "Around Town has no signup form"

# ---- section counts match the data
sec_meet, sec_cls, sec_lib, sec_rec = section("town-meetings"), section("classes"), section("library"), section("rec")
assert sorted(ids(sec_meet)) == sorted(e["id"] for e in civic), "meetings section"
assert sorted(ids(sec_cls)) == sorted(e["id"] for e in classes), "classes section"
assert sorted(ids(sec_lib)) == sorted(e["id"] for e in library), "library section"
assert sorted(ids(sec_rec)) == sorted(e["id"] for e in rec), "rec section"
assert all(e["id"] not in page for e in ev if e.get("status", "confirmed") != "confirmed"), "unconfirmed entry on Around Town"
assert len(re.findall(r'<div class="at-info"', page)) == len(at["info_blocks"]) == 9, "info blocks"
for sid, want in (("rec", "rec"), ("library", "library"), ("town-links", "useful")):
    assert len(re.findall(r'<div class="at-info"', section(sid))) == len([b for b in at["info_blocks"] if b["section"] == want]), sid
assert "id=\"recordings\"" not in page, "Past meetings replaces the recordings block"
assert len(re.findall(r"<li><a href=", section("town-links"))) == len(at["useful_links"]) == 9, "town links"

# meeting chips: label set, and each count matches the cards it filters
chips = re.findall(r'data-f="([a-z-]+)">([^<]+)<span class="ev-n">(\d+)</span>', sec_meet)
assert [c[1] for c in chips] == ["All boards", "Select Board", "Planning and Zoning", "Budget", "School Board", "Library Trustees", "Other boards"], chips
for key, _lab, n in chips:
    got = len(cards(sec_meet)) if key == "all" else len([c for c in cards(sec_meet) if key in re.search(r'data-chips="([^"]*)"', c).group(1).split()])
    assert got == int(n), "meeting chip %s says %s, cards %d" % (key, n, got)
cchips = re.findall(r'data-f="([a-z-]+)">([^<]+)<span class="ev-n">(\d+)</span>', sec_cls)
assert [c[1] for c in cchips] == ["All classes", "Adults", "Kids and teens"], cchips
for key, _lab, n in cchips:
    got = len(cards(sec_cls)) if key == "all" else len([c for c in cards(sec_cls) if key in re.search(r'data-chips="([^"]*)"', c).group(1).split()])
    assert got == int(n), "class chip %s" % key
kids = [e for e in classes if e["audience"] == "kids"]
assert all(re.search(r"\$\d", e["summary"]) for e in kids), "kids classes state their price"
for e in data["events"]:
    if e["category"] == "civic":
        assert e.get("board"), "civic entry needs board: %s" % e["id"]
    if e["category"] in ("classes", "library", "rec"):
        assert e.get("audience") in ("adults", "kids", "all-ages"), "audience: %s" % e["id"]

# ---- Events page: no Classes or Town and civic chips, Around Town link instead
assert 'data-f="classes"' not in events_page and ">Classes</button>" not in events_page, "Classes chip still on Events"
assert 'data-f="civic"' not in events_page and ">Town and civic</button>" not in events_page, "Town and civic chip still on Events"
if 'class="ev-filters' in events_page:  # no filter row in the between-seasons state
    assert '<a href="/around-town/">Town meetings, classes and more are on Around Town</a>' in events_page
ev_cards = re.findall(r'<li class="ev k-[^"]*"[^>]*>.*?</li>', events_page, re.S)
for e in ev:
    shown = [c for c in ev_cards if ('href="%s"' % html.escape(e["url"])) in c and html.escape(e["title"]) in c]
    should = bool(e["category"] == "civic" and e.get("major")) or bool(e.get("also_on_events"))
    if should and upcoming(e):
        assert shown, "should be on Events too: %s" % e["id"]
        assert all("ev-f-off" not in c.split(">")[0] for c in shown), "shared card hidden on Events: %s" % e["id"]
    elif not should:
        assert not shown, "Around Town only, but on Events: %s" % e["id"]

# ---- big civic dates on both pages
assert {e["id"] for e in major} <= {"town-election-wolfeboro-2027-03-09", "town-budget-public-hearing-wolfeboro-2027-01-04",
                                      "gwrsd-deliberative-session-2027-01-30", "town-deliberative-session-wolfeboro-2027-02-02"}
for e in major:
    assert e["id"] in ids(sec_meet), "major civic missing on Around Town: %s" % e["id"]
if "abenaki-boxer-short-race-2027-01-17" in {e["id"] for e in rec}:
    assert "abenaki-boxer-short-race-2027-01-17" in ids(sec_rec)

# ---- calendar.ics: the Around Town entries cannot change it
full, _, _ = feedmod.build_feed(data, TODAY)
assert cal == full.encode("utf-8"), "calendar.ics is not the current feed build"
base = dict(data)
base["events"] = [e for e in data["events"] if e["category"] not in CATS or (e["category"] == "civic" and e.get("major"))]
without, _, _ = feedmod.build_feed(base, TODAY)
assert full == without, "an Around Town entry changed calendar.ics"
for e in ev:
    if not (e["category"] == "civic" and e.get("major")):
        assert e.get("in_feed") is False or e["category"] == "civic", "Around Town entry must be in_feed false: %s" % e["id"]
ref = os.environ.get("CALENDAR_REF")
if ref:
    assert cal == pathlib.Path(ref).read_bytes(), "calendar.ics differs from %s" % ref

# ---- town-meetings.ics: every confirmed upcoming civic entry
uids = re.findall(r"^UID:(.*)$", town_u, re.M)
assert sorted(u.split("@")[0] for u in uids) == sorted(e["id"] for e in civic if not e.get("occurrences")), "town-meetings.ics meetings"
assert len(uids) == len(set(uids))
assert "X-WR-CALNAME:Wolfeboro Town Meetings" in town_u and town.endswith("END:VCALENDAR\r\n")
assert all(len(l.encode()) <= 75 for l in town.split("\r\n")), "folded"
for e in civic:
    blk = re.search(r"UID:%s@.*?END:VEVENT" % re.escape(e["id"]), town_u, re.S).group(0)
    if e.get("youtube_live_url"):
        assert "Watch live on WACM: " + e["youtube_live_url"] in blk
    assert ("URL:" + e["url"]) in blk
assert '<a href="/town-meetings.ics">' in page
assert "/around-town/" in town_u or not uids

# ---- past meetings: placeholder container, split by build date, never in any feed
import build_around_town as bat  # noqa: E402
up, past = bat.split_meetings(ec, [e for e in data["events"] if e["category"] == "civic"], TODAY, NOW)
assert sorted(e["id"] for e in up) == sorted(e["id"] for e in civic), "upcoming split"
for e in past:
    assert str(e["end"]) < TODAY.isoformat() or testlib.has_started(e)
    assert ("UID:%s@" % e["id"]) not in town_u, "past meeting in town-meetings.ics: %s" % e["id"]
    assert ("UID:%s@" % e["id"]).encode() not in cal, "past meeting in calendar.ics: %s" % e["id"]
assert re.search(r'<section class="ev-sec at-sec[^"]*" id="past-meetings"', page), "Past meetings section"

# ---- WACM labels
yt = [e for e in civic if e.get("youtube_live_url")]
assert page.count(">Watch live on WACM<") == len(yt), "Watch live on WACM count"
for e in yt:
    c = [x for x in cards(sec_meet) if 'data-id="%s"' % e["id"] in x][0]
    assert '<a href="%s" target="_blank" rel="noopener">Watch live on WACM<span class="ev-sr">' % e["youtube_live_url"] in c
assert "Watch live on YouTube" not in page and "Breezeline" not in page

# ---- civic copy: date, time, place and official link only
for c in cards(sec_meet):
    assert '<p class="ev-sum">' not in c, "civic card has summary copy"

# ---- JSON-LD: no civic on Around Town
ld = "".join(re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S))
for e in civic:
    assert e["id"] not in ld and html.escape(e["title"]) not in ld

# ---- copy rules (page text and data)
text = html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<script.*?</script>", " ", page, flags=re.S)))
blob = json.dumps(ev, ensure_ascii=False) + json.dumps(at, ensure_ascii=False)
for t in (page, town, blob, events_page):
    assert "\u2014" not in t and "\u2013" not in t, "em or en dash"
assert not re.search(r"what.s on", text, re.I) and not re.search(r"\bbest\b", text, re.I)
assert not re.search(r"\bbest\b", blob, re.I) and not re.search(r"what.s on", blob, re.I)
for e in ev:
    assert e.get("url") and e.get("source_url"), "url and source_url: %s" % e["id"]
# Heritage Commission Jan 13 was held on Dec 9 (year typo); the Lead confirmed it from the Dec 9 draft minutes and added it on Dec 14.
for skip in ("Teen Advisory", "Caregiver", "Friends of the Library", "Libby Museum"):
    assert skip not in page, "held or skipped item on the page: %s" % skip
assert "maps.google" not in page and "google.com/maps" not in page, "no invented map links"

print("ok: around town (%d meetings, %d classes [%d adults, %d kids, %d all ages], %d library, %d rec, %d info blocks, %d links); "
      "Events has no Classes or Town and civic chips; %d big civic dates on both pages; calendar.ics unchanged; town-meetings.ics %d meetings"
      % (len(civic), len(classes), len([e for e in classes if e["audience"] == "adults"]), len(kids),
         len([e for e in classes if e["audience"] == "all-ages"]), len(library), len(rec), len(at["info_blocks"]),
         len(at["useful_links"]), len(major), len(uids)))
