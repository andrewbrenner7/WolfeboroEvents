"""Checks for the Town and civic category on the built events page and calendar feed.
Run after the build: EVENTS_TODAY=2026-12-04 python3 scripts/events_component.py && python3 scripts/build_calendar_feed.py && python3 scripts/test_civic_events.py"""
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import testlib  # noqa: E402
page = (ROOT / "index.html").read_text(encoding="utf-8")
feed = (ROOT / "calendar.ics").read_text(encoding="utf-8").replace("\r\n ", "")
data = json.loads((ROOT / "data" / "events.json").read_text(encoding="utf-8"))
# Only events the builder still shows are expected on the page; past ones drop off on their own.
today = testlib.today().isoformat()
civic = [e for e in data["events"] if e["category"] == "civic" and testlib.is_live(e)]
major = [e for e in civic if e.get("major")]
routine = [e for e in civic if not e.get("major")]

cards = {}
for li in re.findall(r'<li class="ev k-[^"]*"[^>]*>.*?</li>', page, re.S):
    m = re.search(r'<h4><a href="([^"]+)">', li)
    cards.setdefault(m.group(1), []).append(li)

for e in civic:
    lis = [l for l in cards.get(e["url"], []) if 'data-cat="civic"' in l and e["title"].replace("&", "&amp;") in l]
    assert lis, "civic card missing on the page: %s" % e["id"]
    for li in lis:
        off = "ev-f-off" in li.split(">")[0]
        has_flag = " data-routine" in li.split(">")[0]
        if e.get("major"):
            assert not off and not has_flag, "major civic card must show in All: %s" % e["id"]
        else:
            assert off and has_flag, "routine civic card must be hidden by default: %s" % e["id"]

# filter chip and the "Town meetings" line (the group only shows while a civic card is on the page)
if civic:
    assert 'data-f="civic"' in page and ">Town and civic</button>" in page, "Town and civic chip"
    assert 'id="ev-civic-line"' in page and 'data-f-go="civic"' in page and "Town meetings" in page, "Town meetings line"
    assert "<noscript><p class=\"ev-civic-line\">" in page, "no-JS fallback line"

# Watch on WACM links: only where the data says so, always the same URL
watch = [e for e in civic if e.get("watch_url")]
assert all(e["watch_url"] == "https://wacm-nh.org/" for e in watch)
assert page.count(">Watch on WACM<") == len(watch), "Watch on WACM link count"

# YouTube live links: exact watch?v= URLs only, new tab, labelled with the title
YT = re.compile(r"https://www\.youtube\.com/watch\?v=[A-Za-z0-9_-]{11}")
yt = [e for e in civic if e.get("youtube_live_url")]
for e in yt:
    assert e["category"] == "civic" and YT.fullmatch(e["youtube_live_url"]), "bad youtube_live_url: %s" % e["id"]
    lis = [l for l in cards.get(e["url"], []) if e["title"] in l]
    assert lis, "card missing: %s" % e["id"]
    for li in lis:
        a = '<a href="%s" target="_blank" rel="noopener">Watch live on WACM<span class="ev-sr">: %s (opens in a new tab)</span></a>' % (e["youtube_live_url"].replace("&", "&amp;"), e["title"])
        assert a in li, "YouTube link markup: %s" % e["id"]
        if e.get("watch_url"):
            assert ">Watch on WACM<" in li
assert page.count(">Watch live on WACM<") == len(yt), "YouTube link count"
assert "youtube.com/playlist" not in page and "Breezeline" not in page
# the builder refuses anything that is not a watch?v= URL
import importlib.util
spec = importlib.util.spec_from_file_location("ec", ROOT / "scripts" / "events_component.py")
ec = importlib.util.module_from_spec(spec); spec.loader.exec_module(ec)
for bad in ("https://youtu.be/prYklgEVQfQ", "http://www.youtube.com/watch?v=prYklgEVQfQ", "https://www.youtube.com/playlist?list=x"):
    assert not YT.fullmatch(bad)

# month chip counts leave out hidden routine cards
for m in re.finditer(r'<section class="ev-month" id="(m-[\d-]+)"(.*?)</section>', page, re.S):
    shown = len([l for l in re.findall(r'<li class="ev k.*?</li>', m.group(2), re.S) if "data-routine" not in l.split(">")[0]])
    chip = re.search(r'data-m="%s">[^<]*<span class="ev-n">(\d+)</span>' % m.group(1), page)
    assert chip and int(chip.group(1)) == shown, "month chip count for %s" % m.group(1)

# feed: major yes, routine no
for e in major:
    if e["end"] >= today:
        assert "UID:%s@wolfeboroevents.com" % e["id"] in feed, "major civic missing from feed: %s" % e["id"]
for e in routine:
    assert "UID:%s@" % e["id"] not in feed, "routine civic meeting leaked into feed: %s" % e["id"]

# routine meetings stay out of the structured data
ld = "".join(re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S))
for e in routine:
    assert e["id"] not in ld
assert "Select Board" not in ld

# copy rules
for e in civic:
    blob = json.dumps(e, ensure_ascii=False)
    assert "\u2014" not in blob and "\u2013" not in blob, "no em or en dashes: %s" % e["id"]
    assert "Gilford" not in blob
    assert e["town"] == "Wolfeboro"

# chip labels
assert "Town and seasons" not in page
town_live = [e for e in data["events"] if e["category"] in ("community", "school", "seasonal") and testlib.is_live(e)]
assert not town_live or ">Community and seasonal</button>" in page, "Community and seasonal chip"
assert not civic or ">Town and civic</button>" in page

# election card: date and official link only, no polling place or hours
elec = [l for l in re.findall(r'<li class="ev k-[^"]*"[^>]*>.*?</li>', page, re.S) if "Wolfeboro Town Election" in l]
if any(e["title"] == "Wolfeboro Town Election" for e in civic):
    assert elec, "election card missing"
for li in elec:
    assert "https://www.wolfeboronh.us/333/Voting-Elections" in li
    low = li.lower()
    assert "great hall" not in low and "84 south" not in low and "8 a.m." not in low and "7 p.m." not in low and "polls" not in low, "election card still has place or hours"
    assert "ev-watch" not in li and "wacm" not in low

# no WACM links on either Deliberative Session
for title in ("Governor Wentworth School District Deliberative Session", "Town Deliberative Session"):
    lis = [l for l in re.findall(r'<li class="ev k-[^"]*"[^>]*>.*?</li>', page, re.S) if title in l]
    if not any(e["title"] == title for e in civic):
        continue
    assert lis, "missing card: %s" % title
    for li in lis:
        assert "ev-watch" not in li and "wacm" not in li.lower()

# feed description (unfolded 75-octet lines)
assert "town meetings and voting days" in feed.replace("\n ", "")

print("ok: civic events (%d major, %d routine)" % (len(major), len(routine)))
