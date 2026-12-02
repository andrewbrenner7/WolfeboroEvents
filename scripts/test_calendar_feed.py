"""Checks for scripts/build_calendar_feed.py. Run: python3 scripts/test_calendar_feed.py
Uses small made-up data, so it does not depend on the live events file."""
import datetime as dt
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import build_calendar_feed as feed  # noqa: E402

TODAY = dt.date(2026, 12, 2)


def ev(**kw):
    base = {"id": "x", "title": "Thing", "start": "2026-12-10", "end": "2026-12-10", "town": "Wolfeboro",
            "category": "music", "summary": "A, B; C\nnew line", "url": "https://example.org/e", "status": "confirmed",
            "verified_on": "2026-12-01", "venue": "Town Hall, 84 Main St"}
    base.update(kw)
    return base


DATA = {"last_checked": "2026-12-02", "state": "NH", "events": [
    ev(id="timed", start_time="19:00", end_time="21:00", time="7 to 9 p.m."),
    ev(id="start-only", start_time="16:00"),
    ev(id="allday", time="Evening; time TBA"),
    ev(id="range", start="2026-12-04", end="2026-12-06", start_time="11:00", time="Fri to Sun"),
    ev(id="tentative", status="tentative"),
    ev(id="canceled", status="canceled"),
    ev(id="past", start="2026-11-01", end="2026-11-01"),
    ev(id="long", start="2026-12-01", end="2026-12-20", recurrence="Sat and Sun only"),
    ev(id="occ", start="2026-11-28", end="2026-12-12", occurrences=["2026-11-28", "2026-12-05", "2026-12-12"], start_time="10:00"),
    ev(id="dashy", title="A \u2014 B", summary="x \u2013 y"),
    ev(id="nifeed", in_feed=False),
], "annual": []}

text, included, skipped = feed.build_feed(DATA, TODAY)
skipped = dict(skipped)

assert text.endswith("END:VCALENDAR\r\n") and "\n" not in text.replace("\r\n", ""), "CRLF only"
assert all(len(l.encode()) <= 75 for l in text.split("\r\n")), "lines folded to 75 octets"
assert set(included) == {"timed", "start-only", "allday", "range", "occ", "dashy"}, included
assert "tentative" in skipped["tentative"] and "canceled" in skipped["canceled"] and "long run" in skipped["long"]
assert "in_feed" in skipped["nifeed"]
assert skipped["past"] == "already over"
for must in ("X-WR-CALNAME:Wolfeboro Events", "X-WR-TIMEZONE:America/New_York", "REFRESH-INTERVAL;VALUE=DURATION:PT12H",
             "X-PUBLISHED-TTL:PT12H", "TZID:America/New_York", "BEGIN:VTIMEZONE"):
    assert must in text, must
unfolded = text.replace("\r\n ", "")
assert "UID:timed@wolfeboroevents.com" in unfolded
assert "DTSTART;TZID=America/New_York:20261210T190000" in unfolded and "DTEND;TZID=America/New_York:20261210T210000" in unfolded
block = re.search(r"UID:start-only@.*?END:VEVENT", unfolded, re.S).group(0)
assert "DTSTART;TZID=America/New_York:20261210T160000" in block and "DTEND" not in block, "no invented end time"
block = re.search(r"UID:allday@.*?END:VEVENT", unfolded, re.S).group(0)
assert "DTSTART;VALUE=DATE:20261210" in block and "DTEND;VALUE=DATE:20261211" in block and "Time: Evening\\; time TBA" in block
block = re.search(r"UID:range@.*?END:VEVENT", unfolded, re.S).group(0)
assert "DTSTART;VALUE=DATE:20261204" in block and "DTEND;VALUE=DATE:20261207" in block, "multi-day is all-day, end is exclusive"
assert "UID:occ-20261205@wolfeboroevents.com" in unfolded and "UID:occ-20261212@wolfeboroevents.com" in unfolded
assert "occ-20261128" not in unfolded, "past occurrence dropped"
assert "A\\, B\\; C\\nnew line" in unfolded, "escaping"
assert "\u2014" not in text and "\u2013" not in text, "no em or en dashes"
uids = re.findall(r"^UID:(.*)$", unfolded, re.M)
assert len(uids) == len(set(uids)), "UIDs unique"
text2, _, _ = feed.build_feed(DATA, TODAY)
assert text == text2, "same input gives the same bytes (stable DTSTAMP)"
print("ok: calendar feed (%d events, %d VEVENTs)" % (len(included), len(uids)))
