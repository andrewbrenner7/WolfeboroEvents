"""Checks for Town and civic events.

Routine meetings live on Around Town only. Major civic dates (election, budget hearing,
deliberative sessions) show on both pages. The Events page has no Town and civic chip.
Run after the build: EVENTS_TODAY=2026-12-09 python3 scripts/events_component.py && python3 scripts/site_nav.py && python3 scripts/build_calendar_feed.py && python3 scripts/test_civic_events.py"""
import json
import os
import pathlib
import re
import sys as _s, pathlib as _p
_s.path.insert(0, str(_p.Path(__file__).resolve().parent))
import testlib  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
page = (ROOT / "index.html").read_text(encoding="utf-8")
at_page = (ROOT / "around-town" / "meetings" / "index.html").read_text(encoding="utf-8")
feed = (ROOT / "calendar.ics").read_text(encoding="utf-8").replace("\n ", "")
data = json.loads((ROOT / "data" / "events.json").read_text(encoding="utf-8"))
today = testlib.today().isoformat()
civic = [e for e in data["events"] if e["category"] == "civic"]
major = [e for e in civic if e.get("major")]
routine = [e for e in civic if not e.get("major")]
assert major and routine, "need both major and routine civic events"
live = lambda e: e["end"] >= today and e.get("status", "confirmed") == "confirmed"

ev_cards = re.findall(r'<li class="ev k-[^"]*"[^>]*>.*?</li>', page, re.S)
meet = re.search(r'<section class="ev-sec at-sec[^"]*" id="town-meetings".*?</section>', at_page, re.S).group(0)
at_cards = {re.search(r'data-id="([^"]+)"', l).group(1): l for l in re.findall(r'<li class="ev k-civic[^"]*"[^>]*>.*?</li>', meet, re.S)}

for e in civic:
    on_events = [l for l in ev_cards if ('href="%s"' % e["url"]) in l and e["title"].replace("&", "&amp;") in l]
    if e.get("major"):
        if e["end"] >= today:
            assert on_events, "major civic card missing on Events: %s" % e["id"]
            for li in on_events:
                head = li.split(">")[0]
                assert "ev-f-off" not in head and " data-routine" not in head, "major civic card must show in All: %s" % e["id"]
    else:
        assert not on_events, "routine meeting is on the Events page: %s" % e["id"]
    if live(e) and not testlib.has_started(e):
        assert e["id"] in at_cards, "civic card missing on Around Town: %s" % e["id"]
        assert ('href="%s"' % e["url"].replace("&", "&amp;")) in at_cards[e["id"]], "official link: %s" % e["id"]

# Events: no Town and civic chip, link to Around Town instead
assert 'data-f="civic"' not in page and ">Town and civic</button>" not in page, "Town and civic chip is still on Events"
assert 'data-f-go="civic"' not in page
if 'class="ev-filters' in page:  # no filter row in the between-seasons state
    assert "Town meetings, classes and more are on Around Town" in page

# Watch on WACM links: only where the data says so, always the same URL
watch = [e for e in civic if e.get("watch_url")]
assert watch and all(e["watch_url"] == "https://wacm-nh.org/" for e in watch)
assert at_page.count(">Watch on WACM<") == len([e for e in watch if live(e) and not testlib.has_started(e)]), "Watch on WACM link count"

# YouTube live links: exact watch?v= URLs only, new tab, labelled with the title
YT = re.compile(r"https://www\.youtube\.com/watch\?v=[A-Za-z0-9_-]{11}")
yt = [e for e in data["events"] if e.get("youtube_live_url")]
for e in yt:
    assert e["category"] == "civic" and YT.fullmatch(e["youtube_live_url"]), "bad youtube_live_url: %s" % e["id"]
    if not live(e):
        continue
    if not e.get("major") and testlib.has_started(e):
        continue
    a = '<a href="%s" target="_blank" rel="noopener">Watch live on WACM<span class="ev-sr">: %s (opens in a new tab)</span></a>' % (e["youtube_live_url"], e["title"])
    assert a in at_cards[e["id"]], "YouTube link markup: %s" % e["id"]
assert at_page.count(">Watch live on WACM<") == len([e for e in yt if live(e) and (e.get("major") or not testlib.has_started(e))]), "YouTube link count"
assert "youtube.com/playlist" not in at_page and "Breezeline" not in at_page and "Breezeline" not in page
for bad in ("https://youtu.be/prYklgEVQfQ", "http://www.youtube.com/watch?v=prYklgEVQfQ", "https://www.youtube.com/playlist?list=x"):
    assert not YT.fullmatch(bad)

# feed: major yes, routine no
for e in major:
    if e["end"] >= today:
        assert "UID:%s@wolfeboroevents.com" % e["id"] in feed, "major civic missing from feed: %s" % e["id"]
for e in routine:
    assert "UID:%s@" % e["id"] not in feed, "routine civic meeting leaked into feed: %s" % e["id"]

# routine meetings stay out of the structured data on both pages
for p in (page, at_page):
    ld = "".join(re.findall(r'<script type="application/ld\+json">(.*?)</script>', p, re.S))
    for e in routine:
        assert e["id"] not in ld
    assert "Select Board" not in ld

# copy rules
for e in civic:
    blob = json.dumps(e, ensure_ascii=False)
    assert "\u2014" not in blob and "\u2013" not in blob, "no em or en dashes: %s" % e["id"]
    assert "Gilford" not in blob
    assert e["town"] == "Wolfeboro"
for li in at_cards.values():
    assert '<p class="ev-sum">' not in li, "civic card on Around Town has summary copy"

# election card: date and official link only, no polling place or hours (both pages)
by_title = {e["title"]: e for e in major}
def upcoming_title(t):
    return t in by_title and by_title[t]["end"] >= today
for p in (page, at_page):
    elec = [l for l in re.findall(r'<li class="ev k-[^"]*"[^>]*>.*?</li>', p, re.S) if "Wolfeboro Town Election" in l and "ev-past" not in l.split(">")[0]]
    assert elec or not upcoming_title("Wolfeboro Town Election"), "election card missing"
    for li in elec:
        assert "https://www.wolfeboronh.us/333/Voting-Elections" in li
        low = li.lower()
        assert "great hall" not in low and "84 south" not in low and "8 a.m." not in low and "7 p.m." not in low and "polls" not in low, "election card still has place or hours"
        assert "ev-watch" not in li and "wacm" not in low
    for title in ("Governor Wentworth School District Deliberative Session", "Town Deliberative Session"):
        lis = [l for l in re.findall(r'<li class="ev k-[^"]*"[^>]*>.*?</li>', p, re.S) if title in l and "ev-past" not in l.split(">")[0]]
        assert lis or not upcoming_title(title), "missing card: %s" % title
        for li in lis:
            assert "ev-watch" not in li and "wacm" not in li.lower()

assert "Town and seasons" not in page
if 'class="ev k-town' in page:
    assert ">Community and seasonal</button>" in page, "Community and seasonal chip"
assert "town meetings and voting days" in feed.replace("\n ", "")
print("ok: civic events (%d major on both pages, %d routine on Around Town only)" % (len(major), len(routine)))
