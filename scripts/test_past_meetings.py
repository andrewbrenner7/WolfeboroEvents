"""Checks for the Past meetings section on Around Town.

Date-robust: expectations come from data/past-meetings.json, data/events.json and EVENTS_TODAY.
Run after the build:
  EVENTS_TODAY=2026-12-10 python3 scripts/events_component.py && python3 scripts/site_nav.py \
    && python3 scripts/build_calendar_feed.py && python3 scripts/test_past_meetings.py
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
import build_around_town as bat  # noqa: E402

import sys as _s, pathlib as _p
_s.path.insert(0, str(_p.Path(__file__).resolve().parent))
import testlib  # noqa: E402
TODAY = testlib.today()
page = (ROOT / "around-town" / "past-meetings" / "index.html").read_text(encoding="utf-8")
_m = __import__("re").search(r'data-built-at="([^"]+)"', page)
NOW = dt.datetime.fromisoformat(_m.group(1)) if _m else dt.datetime.combine(TODAY, dt.time(0, 0))
data = json.loads((ROOT / "data" / "events.json").read_text(encoding="utf-8"))
pm = json.loads((ROOT / "data" / "past-meetings.json").read_text(encoding="utf-8"))
sec = re.search(r'<section class="ev-sec at-sec[^"]*" id="past-meetings".*?</section>', page, re.S)
assert sec, "Past meetings section missing"
sec = sec.group(0)
cards = re.findall(r'<li class="ev k-civic ev-past"[^>]*>.*?</li>', sec, re.S)
keys = [re.search(r'data-key="([^"]+)"', c).group(1) for c in cards]

# one card per board + date + meeting type (the builder also refuses duplicates)
assert len(keys) == len(set(keys)), "two past cards share a key: %s" % sorted({k for k in keys if keys.count(k) > 1})

# expected records, recomputed from the data
civic = [e for e in data["events"] if e["category"] == "civic"]
_up, past_ev = bat.split_meetings(ec, civic, TODAY, NOW)
rows, stats = bat.past_cards(ec, past_ev, pm, TODAY, NOW)
assert sorted(keys) == sorted("|".join(bat.past_key(r)) for r in rows), "past cards differ from the data"
cutoff = bat.past_cutoff(TODAY)
for k in keys:
    d = k.split("|")[1]
    assert cutoff.isoformat() <= d <= TODAY.isoformat() and (d < TODAY.isoformat() or NOW.date() == TODAY), "past card outside the window: %s" % k

# an events.json meeting never makes a second card when the archive has that board and date
for e in past_ev:
    if e["end"] < cutoff.isoformat():
        continue
    same_day_archive = [a for a in pm["archive"] + pm["agenda_only"] if a["board"] == e["board"] and a["date"] == e["end"]]
    on_page = [k for k in keys if k.startswith("%s|%s|" % (e["board"], e["end"]))]
    # one card per events.json meeting that board held that day (a special meeting before a regular one is two meetings)
    same_day_events = [x for x in past_ev if x["board"] == e["board"] and x["end"] == e["end"]]
    if len(same_day_archive) <= 1:
        assert len(on_page) == len(same_day_events), "events.json meeting %s made %d cards" % (e["id"], len(on_page))
    # the live stream id stays the recording link
    if e.get("youtube_live_url"):
        assert e["youtube_live_url"] in sec, "live stream id not kept as the recording: %s" % e["id"]

# links: labels, order, Minutes only when posted, no calendar links
ALLOWED = bat.URL_HOSTS
for c in cards:
    assert "ev-cal" not in c and ".ics" not in c and "Add to calendar" not in c and "calendar.google" not in c, "calendar link on a past card"
    w = re.search(r'<p class="ev-watch">(.*?)</p>', c, re.S)
    labels = re.findall(r'<a href="[^"]+"[^>]*>([A-Za-z ]+)<', w.group(1)) if w else []
    assert labels or re.search(r"<h4><a href=", c), "past card with no link"
    assert labels == [l for l in ("Watch the recording", "Agenda", "Minutes", "Highlights") if l in labels], "link order: %s" % labels
    assert "pending" not in c.lower()
    for u in re.findall(r'<a href="([^"]+)"', c):
        u = html.unescape(u)
        # official links, or an internal Highlights page under /around-town/
        assert u.startswith(ALLOWED) or (u.startswith("/around-town/") and ">Highlights<" in c), "unexpected link host: %s" % u
    if 'data-chips="school-board"' in c:
        assert "Agenda" not in labels and "Minutes" not in labels, "GWRSD cards have the recording only"
for r in rows:
    k = "|".join(bat.past_key(r))
    c = cards[keys.index(k)]
    assert ("Minutes" in c) == bool(r.get("minutes_url")), "Minutes link only when posted: %s" % k
    if r.get("recording_url"):
        assert ('href="%s"' % r["recording_url"]) in c

# never in any calendar file
ics_text = ""
for f in [ROOT / "calendar.ics", ROOT / "town-meetings.ics"] + sorted((ROOT / "cal").glob("*.ics")):
    ics_text += f.read_bytes().decode("utf-8").replace("\r\n ", "")
for r in rows:
    for f in ("recording_url", "minutes_url"):
        if r.get(f):
            assert r[f] not in ics_text, "past meeting link in an .ics file: %s" % r[f]
for e in past_ev:
    assert ("UID:%s@" % e["id"]) not in ics_text, "past meeting in an .ics file: %s" % e["id"]
    assert not (ROOT / "cal" / (e["id"] + ".ics")).exists(), "per-event .ics for a past meeting: %s" % e["id"]

# months newest first, days newest first inside a month
months = re.findall(r'<h3 class="ev-month-h">([A-Z][a-z]+ \d{4})</h3>', sec)
mdates = [dt.datetime.strptime(m, "%B %Y").date() for m in months]
assert mdates == sorted(mdates, reverse=True) and len(set(mdates)) == len(mdates), "months newest first"
days = [re.search(r'<time datetime="([\d-]+)"', c).group(1) for c in cards]
assert days == sorted(days, reverse=True), "newest day first"

# chips: counts match the cards; WACM channel link for older meetings
chips = re.findall(r'data-f="([a-z-]+)">([^<]+)<span class="ev-n">(\d+)</span>', sec)
assert [c[1] for c in chips] == ["All boards", "Select Board", "Planning and Zoning", "Budget Committee", "School Board", "Police Commission", "Other boards"], chips
for key, _l, n in chips:
    got = len(cards) if key == "all" else len([c for c in cards if 'data-chips="%s"' % key in c])
    assert got == int(n), "chip %s says %s, cards %d" % (key, n, got)
assert '<a href="https://www.youtube.com/@WACM-Wolfeboro" target="_blank" rel="noopener">WACM&#x27;s YouTube channel' in sec

# recording filter toggle: attribute and count match the cards
rec_rows = sum(1 for r in rows if r.get("recording_url"))
rec_cards = sum(1 for c in cards if 'data-has-recording="1"' in c)
assert rec_cards == rec_rows, "data-has-recording=%d, expected %d" % (rec_cards, rec_rows)
rm = re.search(r'data-rec-toggle="1">Has recording<span class="ev-n">(\d+)</span>', sec)
assert rm and int(rm.group(1)) == rec_rows, "Has recording toggle count mismatch: %s vs %d" % (rm and rm.group(1), rec_rows)

# skipped boards and copy rules
for skip in ("Technical Review", "Joint Loss", "Reading of the Warrant"):
    assert skip not in sec
assert not any(a["board"] in ("technical-review-committee", "joint-loss-committee") for a in pm["agenda_only"])
for t in (sec, json.dumps(pm, ensure_ascii=False)):
    assert "\u2014" not in t and "\u2013" not in t, "em or en dash"
text = html.unescape(re.sub(r"<[^>]+>", " ", sec))
assert not re.search(r"what.s on|\bbest\b", text, re.I)
ld = "".join(re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S))
assert "Select Board" not in ld and "Police Commission" not in ld, "no JSON-LD for past cards"

print("ok: past meetings (%d cards, %d merged with events.json, %d recordings, %d agendas, %d minutes, %d months)"
      % (len(cards), stats["merged"], sum(1 for r in rows if r.get("recording_url")), sum(1 for r in rows if r.get("agenda_url")),
         sum(1 for r in rows if r.get("minutes_url")), len(months)))
