#!/usr/bin/env python3
"""Build /calendar.ics, a subscribable feed of upcoming Wolfeboro events.

Reads data/events.json and writes calendar.ics at the site root. Run it after
events_component.py (see netlify.toml); the nightly rebuild keeps it fresh.
Stays does not pull this script, so it cannot affect that build.

Which events go in the feed (all must be true):
  1. status is "confirmed" (tentative and canceled events are left out)
  2. in_feed is not false, and a "civic" event is flagged "major": true. Routine
     civic meetings (Select Board, Planning Board and so on) never go in the feed.
     Set "in_feed": false on an event in data/events.json
     to keep it on the site (and in its per-event .ics file) but leave it out of
     this subscribed feed. Use this for events that should stay listed but not
     be pushed to people's calendars.
  3. it has something still to come (end date today or later; for events with an
     explicit occurrences list, at least one occurrence today or later)
  4. it is a single day, a short run (under 7 days), or has an explicit
     occurrences list. Longer runs with only a "Sat and Sun, ..." style schedule
     note are left out, because one all-day block across weeks would claim days
     that are not event days. This is the same rule the site uses for its own
     per-event Add to calendar buttons. Add an occurrences list to an event in
     data/events.json and it joins the feed automatically.
Annual "Plan ahead" items join the feed when they carry a posted next_start.

How each event is written:
  * single day with start_time: timed event in America/New_York (TZID), with a
    DTEND only when end_time is set
  * anything else (no time, or more than one day): all-day, VALUE=DATE, with the
    exclusive end day the format requires; the human time text goes in the description
  * UID is <id>@wolfeboroevents.com (plus -YYYYMMDD for explicit occurrences)
  * DTSTAMP is the data's last_checked date, so the file only changes when the data does
"""
import datetime as dt
import importlib.util
import json
import os
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
DOMAIN = "wolfeboroevents.com"
ORIGIN = "https://" + DOMAIN
FEED_URL = ORIGIN + "/calendar.ics"
CAL_NAME = "Wolfeboro Events"
TZNAME = "America/New_York"
MAX_RUN_DAYS = 7  # runs this long or longer need an occurrences list


def _load_component():
    spec = importlib.util.spec_from_file_location("events_component", ROOT / "scripts" / "events_component.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ec = _load_component()


def clean(s):
    """Keep the feed free of em and en dashes even if a data row slips one in."""
    return (s or "").replace("\u2014", ", ").replace("\u2013", "-")


def date_value(d):
    return d.strftime("%Y%m%d")


def local_value(d, t):
    return dt.datetime.combine(d, t).strftime("%Y%m%dT%H%M%S")


def description(ev):
    parts = [ec.plain(ev.get("summary", ""))]
    if ev.get("time"):
        parts.append("Time: " + ev["time"])
    if ev.get("recurrence"):
        parts.append("Schedule: " + ev["recurrence"])
    parts.append("Details: " + ev["url"])
    if ev.get("verified_on"):
        parts.append("Date checked %s. Check the organizer's page before you go." % ev["verified_on"])
    parts.append("All Wolfeboro events: " + ORIGIN + "/")
    return "\n".join(clean(p) for p in parts if p)


def entries_for(ev, today):
    """(start, end_inclusive, start_time, end_time, uid_suffix) rows for the feed."""
    occ = ec.cal_entries(ev, today)
    rows = []
    for s, e, st, et, suf in occ:
        if e < today:
            continue
        if e > s:  # multi-day: all-day range, never a timed point on day one
            st = et = None
        rows.append((s, e, st, et, suf))
    return rows


def eligible(ev):
    """Return (ok, reason)."""
    if ev.get("status", "confirmed") != "confirmed":
        return False, "not confirmed (%s)" % ev.get("status")
    if ev.get("in_feed", True) is False:
        return False, "excluded from the feed (in_feed is false)"
    if ev.get("category") == "civic" and not ev.get("major"):
        return False, "routine civic meeting (only major civic items are in the feed)"
    if ev.get("occurrences"):
        return True, ""
    s, e = dt.date.fromisoformat(str(ev["start"])), dt.date.fromisoformat(str(ev["end"]))
    if (e - s).days >= MAX_RUN_DAYS:
        return False, "long run (%d days) with no occurrences list" % ((e - s).days + 1)
    return True, ""


def annual_events(data, today):
    out = []
    for a in data.get("annual", []):
        if not a.get("next_start"):
            continue
        end = dt.date.fromisoformat(str(a.get("next_end") or a["next_start"]))
        if end < today:
            continue
        nxt = str(a.get("next_confirmed", "")).lower()
        if "not posted" in nxt and "schedule not posted" not in nxt:
            continue
        aid = "annual-" + re.sub(r"[^a-z0-9]+", "-", a["title"].lower()).strip("-")
        out.append({"id": aid, "title": a["title"], "start": str(a["next_start"]), "end": str(end),
                    "summary": a.get("typical", ""), "url": a["source_url"], "town": a.get("town", ""),
                    "status": "confirmed", "verified_on": data.get("last_checked", "")})
    return out


def build_feed(data, today):
    """Return (ics_text, included, skipped) where skipped is a list of (id, reason)."""
    site = {"state": data.get("state", "NH")}
    stamp = dt.date.fromisoformat(str(data["last_checked"])).strftime("%Y%m%dT000000Z")
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0",
        "PRODID:-//Wolfeboro Events//%s calendar feed//EN" % DOMAIN,
        "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
        "X-WR-CALNAME:" + CAL_NAME, "NAME:" + CAL_NAME,
        "X-WR-CALDESC:" + ec.ics_escape("Concerts, markets, holiday events and winter festivals in Wolfeboro and the Lakes Region."),
        "X-WR-TIMEZONE:" + TZNAME,
        "SOURCE;VALUE=URI:" + FEED_URL,
        "REFRESH-INTERVAL;VALUE=DURATION:PT12H", "X-PUBLISHED-TTL:PT12H",
    ]
    lines += ec.vtimezone(TZNAME)
    included, skipped = [], []
    items = list(data.get("events", [])) + annual_events(data, today)
    for ev in sorted(items, key=lambda x: (str(x["start"]), x["id"])):
        ok, why = eligible(ev)
        if not ok:
            skipped.append((ev["id"], why))
            continue
        try:
            rows = entries_for(ev, today)
        except Exception as err:  # one bad row should not sink the feed
            skipped.append((ev["id"], "could not read dates: %s" % err))
            continue
        if not rows:
            skipped.append((ev["id"], "already over"))
            continue
        included.append(ev["id"])
        title = clean(ec.clean_title(ev["title"]))
        where = clean(ec.location_text(ev, site))
        desc = description(ev)
        for s, e, st, et, suf in rows:
            uid = "%s%s@%s" % (ev["id"], "-" + suf if suf else "", DOMAIN)
            lines += ["BEGIN:VEVENT", "UID:" + uid, "DTSTAMP:" + stamp]
            if st:
                lines.append("DTSTART;TZID=%s:%s" % (TZNAME, local_value(s, st)))
                if et:
                    lines.append("DTEND;TZID=%s:%s" % (TZNAME, local_value(s, et)))
            else:
                lines.append("DTSTART;VALUE=DATE:" + date_value(s))
                lines.append("DTEND;VALUE=DATE:" + date_value(e + dt.timedelta(days=1)))
            lines += ["SUMMARY:" + ec.ics_escape(title)]
            if where:
                lines.append("LOCATION:" + ec.ics_escape(where))
            lines += ["DESCRIPTION:" + ec.ics_escape(desc), "URL:" + ev["url"], "STATUS:CONFIRMED",
                      "TRANSP:OPAQUE" if st else "TRANSP:TRANSPARENT", "END:VEVENT"]
    lines.append("END:VCALENDAR")
    text = "\r\n".join(ec.fold(x) for x in lines) + "\r\n"
    return text, included, skipped


def main():
    data = json.loads((ROOT / "data" / "events.json").read_text(encoding="utf-8"))
    tz = ec.tzinfo(data.get("timezone") or TZNAME)
    today = dt.datetime.now(dt.timezone.utc).astimezone(tz).date()
    if os.environ.get("EVENTS_TODAY"):
        today = dt.date.fromisoformat(os.environ["EVENTS_TODAY"])
    text, included, skipped = build_feed(data, today)
    out = ROOT / "calendar.ics"
    out.write_bytes(text.encode("utf-8"))
    total = len(data.get("events", []))
    print("calendar feed: wrote calendar.ics (%d of %d events, %d VEVENTs, %d bytes)"
          % (len(included), total, text.count("BEGIN:VEVENT"), len(text.encode("utf-8"))))
    for eid, why in skipped:
        if why != "already over":
            print("  left out %s: %s" % (eid, why))


if __name__ == "__main__":
    try:
        main()
    except Exception as err:
        sys.exit("calendar feed FAILED: %s" % err)
