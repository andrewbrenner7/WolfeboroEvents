#!/usr/bin/env python3
# events-component v1.2 2026-10
"""Shared events component (identical file on wolfeborooaks.com and sandcastletime.net).

Renders the events page, the schema.org JSON-LD and one static .ics file per event
from events/*.json at build time (Python stdlib only). The only per-site inputs are
the data file and the region settings in scripts/events_config.json.

Page parts: Plan ahead (annual list), Coming up (month-grouped list with a month bar
and category filters), add-to-calendar (.ics + Google Calendar). Styles live in
assets/events/events-component.css and the optional script in
assets/events/events-component.js (same version on both sites).

Optional data fields (all have fallbacks): top level timezone, state, guide_url;
per event start_time, end_time (HH:MM), occurrences (list of YYYY-MM-DD or
{date, start_time, end_time}), rrule, exdates, organizer, related_links;
per annual item next_start, next_end, next_text, title_note.
Civic items (category "civic"): "major": true shows the card in the default view and
in the calendar feed; without it the card is a routine meeting that stays hidden until the
Town and civic filter is on. Optional watch_url (and watch_label) adds a watch link; optional youtube_live_url
(https://www.youtube.com/watch?v= only) adds a "Watch live on WACM" link.
Around Town: categories listed in the config's around_town_categories (civic, classes, library,
rec) live on /around-town/ (scripts/build_around_town.py) and are left off this page, except
civic items with "major": true and items with "also_on_events": true, which show on both.
The filter chips for groups that only hold Around Town categories (Classes, Town and civic)
are dropped, and a link to Around Town takes their place.
Never renders note, watch_list, source_url text or comments.
Config: scripts/events_component_config.json. Rebuild after each monthly data update and weekly so past events drop off.
"""
import datetime as dt
import hashlib
import html
import json
import os
import pathlib
import re
import sys
import urllib.parse

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None

VERSION = "events-component v1.2 2026-10"
E = html.escape
ROOT = pathlib.Path(__file__).resolve().parent.parent
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]
ABBR = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
WD = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

# Display groups (R8). Unknown categories fall into "town".
GROUPS = [
    ("arts", "Music and arts", ("music", "arts", "theater", "film")),
    ("market", "Markets", ("market",)),
    ("family", "Family and holidays", ("family", "holiday")),
    ("outdoors", "Outdoors and winter", ("outdoors", "winter", "race", "rec")),
    ("town", "Community and seasonal", ("community", "school", "seasonal")),
    ("classes", "Classes", ("classes",)),
    ("civic", "Town and civic", ("civic",)),
    ("library", "Library", ("library",)),
]
GROUP_LABEL = {k: label for k, label, _ in GROUPS}
REGION_DEFAULTS = {
    "wolfeboro": {"timezone": "America/New_York", "state": "NH"},
    "port-townsend": {"timezone": "America/Los_Angeles", "state": "WA", "guide_url": "/port-townsend/"},
}
VTZ = {
    "America/New_York": ("-0500", "-0400", "EST", "EDT"),
    "America/Los_Angeles": ("-0800", "-0700", "PST", "PDT"),
}
STATUSES = ("confirmed", "tentative", "canceled")
MDL = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")


class DataError(Exception):
    pass


# ---------- small helpers ----------

def group_of(cat):
    for k, _, cats in GROUPS:
        if cat in cats:
            return k
    return "town"


def pdate(v, eid, field):
    try:
        return dt.date.fromisoformat(str(v))
    except Exception:
        raise DataError("event %s: %s %r is not a YYYY-MM-DD date" % (eid, field, v))


def ptime(v, eid, field):
    if v in (None, ""):
        return None
    m = re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)", str(v))
    if not m:
        raise DataError("event %s: %s %r is not HH:MM (24-hour)" % (eid, field, v))
    return dt.time(int(m.group(1)), int(m.group(2)))


def mon_d(d):
    return "%s %d" % (ABBR[d.month - 1], d.day)


def fmt_range(a, b):
    if a == b:
        return "%s %d, %d" % (ABBR[a.month - 1], a.day, a.year)
    if a.year == b.year and a.month == b.month:
        return "%s %d to %d, %d" % (ABBR[a.month - 1], a.day, b.day, a.year)
    if a.year == b.year:
        return "%s %d to %s %d, %d" % (ABBR[a.month - 1], a.day, ABBR[b.month - 1], b.day, a.year)
    return "%s %d, %d to %s %d, %d" % (ABBR[a.month - 1], a.day, a.year, ABBR[b.month - 1], b.day, b.year)


def fmt_text_dates(s):
    s = re.sub(r"(\d{4}-\d{2}-\d{2}) to (\d{4}-\d{2}-\d{2})",
               lambda m: fmt_range(dt.date.fromisoformat(m.group(1)), dt.date.fromisoformat(m.group(2))), s)
    return re.sub(r"\d{4}-\d{2}-\d{2}", lambda m: fmt_range(*(dt.date.fromisoformat(m.group(0)),) * 2), s)


def md(text):
    """Escape text and turn [label](url) into links."""
    out, i = [], 0
    for m in MDL.finditer(text):
        out.append(E(text[i:m.start()]))
        out.append('<a href="%s">%s</a>' % (E(m.group(2)), E(m.group(1))))
        i = m.end()
    out.append(E(text[i:]))
    return "".join(out)


def plain(text):
    return MDL.sub(r"\1", text or "")


def clean_title(t):
    return re.sub(r"\s*\(tentative\)\s*$", "", t, flags=re.I)


def short_title(t):
    return re.sub(r"\s*\([^)]*\)\s*$", "", clean_title(t))


def place_name(venue, town):
    """Venue name without street numbers (no street address in schema)."""
    if not venue:
        return town
    v = re.sub(r"\s*\([^)]*\d[^)]*\)", "", venue)
    parts = [p.strip() for p in v.split(",") if p.strip() and not re.match(r"\d", p.strip())]
    return ", ".join(parts) or town


def tzinfo(name):
    if ZoneInfo:
        try:
            return ZoneInfo(name)
        except Exception:
            pass
    std, dst, _, _ = VTZ.get(name, ("+0000", "+0000", "UTC", "UTC"))

    class _Fixed(dt.tzinfo):  # fallback: US DST rules
        def utcoffset(self, d):
            return self._off(d)

        def dst(self, d):
            return dt.timedelta(0)

        def _off(self, d):
            y = d.year
            start = dt.datetime(y, 3, 8 + (6 - dt.date(y, 3, 8).weekday()) % 7, 2)
            end = dt.datetime(y, 11, 1 + (6 - dt.date(y, 11, 1).weekday()) % 7, 2)
            s = dst if start <= d.replace(tzinfo=None) < end else std
            return dt.timedelta(hours=int(s[:3]), minutes=int(s[0] + s[3:]))
    return _Fixed()


def iso_local(d, t, tz):
    """ISO date-time with the correct offset for that date."""
    x = dt.datetime.combine(d, t).replace(tzinfo=tz)
    off = x.utcoffset()
    mins = int(off.total_seconds() // 60)
    sign = "-" if mins < 0 else "+"
    mins = abs(mins)
    return "%sT%s:00%s%02d:%02d" % (d.isoformat(), t.strftime("%H:%M"), sign, mins // 60, mins % 60)


# ---------- validation and normalising ----------


def sync_events_sources(data_path, legacy_path):
    """Keep the legacy copy equal to data/events.json. Never replace data/events.json."""
    data_path = pathlib.Path(data_path)
    legacy_path = pathlib.Path(legacy_path)
    if data_path.exists() and legacy_path.exists():
        # data/events.json is the source of truth. Do not compare file mtimes:
        # a git checkout can make the older legacy copy look newer and replace current data.
        if data_path.read_bytes() != legacy_path.read_bytes():
            legacy_path.write_bytes(data_path.read_bytes())


def load(cfg):
    data_path = ROOT / cfg["data"]
    legacy_path = ROOT / "events" / "events-wolfeboro-v2.json"
    sync_events_sources(data_path, legacy_path)
    data = json.loads(data_path.read_text(encoding="utf-8"))
    region = data.get("region", "")
    rd = REGION_DEFAULTS.get(region, {})
    site = {
        "timezone": data.get("timezone") or cfg.get("timezone") or rd.get("timezone", "America/New_York"),
        "state": data.get("state") or cfg.get("state") or rd.get("state", ""),
        "guide_url": data.get("guide_url") or cfg.get("guide_url") or rd.get("guide_url", "/"),
    }
    if "last_checked" not in data:
        raise DataError("top level: last_checked is missing")
    pdate(data["last_checked"], "(top level)", "last_checked")
    seen = set()
    for ev in data.get("events", []):
        eid = ev.get("id") or "(no id: %s)" % ev.get("title", "?")
        for f in ("id", "title", "start", "end", "town", "category", "summary", "url"):
            if not ev.get(f):
                raise DataError("event %s: required field %s is missing" % (eid, f))
        if eid in seen:
            raise DataError("event %s: id is used twice" % eid)
        seen.add(eid)
        s, e = pdate(ev["start"], eid, "start"), pdate(ev["end"], eid, "end")
        if e < s:
            raise DataError("event %s: end %s is before start %s" % (eid, e, s))
        if ev.get("status", "confirmed") not in STATUSES:
            raise DataError("event %s: status %r must be confirmed, tentative or canceled" % (eid, ev.get("status")))
        ptime(ev.get("start_time"), eid, "start_time")
        ptime(ev.get("end_time"), eid, "end_time")
        if ev.get("verified_on"):
            pdate(ev["verified_on"], eid, "verified_on")
        for o in ev.get("occurrences") or []:
            od = o if not isinstance(o, dict) else o.get("date")
            pdate(od, eid, "occurrences")
            if isinstance(o, dict):
                ptime(o.get("start_time"), eid, "occurrences start_time")
                ptime(o.get("end_time"), eid, "occurrences end_time")
        for x in ev.get("exdates") or []:
            pdate(x, eid, "exdates")
        yt = ev.get("youtube_live_url")
        if yt is not None and not re.fullmatch(r"https://www\.youtube\.com/watch\?v=[A-Za-z0-9_-]{11}", str(yt)):
            raise DataError("event %s: youtube_live_url must be https://www.youtube.com/watch?v=<id>, got %r" % (eid, yt))
    for a in data.get("annual", []):
        aid = a.get("title", "(untitled annual item)")
        if not a.get("title") or not a.get("source_url"):
            raise DataError("annual %s: title and source_url are required" % aid)
        for f in ("next_start", "next_end"):
            if a.get(f):
                pdate(a[f], aid, f)
    return data, site


def occurrences(ev):
    out = []
    for o in ev.get("occurrences") or []:
        if isinstance(o, dict):
            out.append((dt.date.fromisoformat(str(o["date"])), ptime(o.get("start_time"), ev["id"], "x") or ptime(ev.get("start_time"), ev["id"], "x"),
                        ptime(o.get("end_time"), ev["id"], "x") or ptime(ev.get("end_time"), ev["id"], "x")))
        else:
            out.append((dt.date.fromisoformat(str(o)), ptime(ev.get("start_time"), ev["id"], "x"), ptime(ev.get("end_time"), ev["id"], "x")))
    return sorted(out)


# ---------- calendar output ----------

def ics_escape(s):
    return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r\n", "\\n").replace("\n", "\\n")


def fold(line):
    b = line.encode("utf-8")
    if len(b) <= 75:
        return line
    out, cur, limit = [], b"", 75
    for ch in line:
        cb = ch.encode("utf-8")
        if len(cur) + len(cb) > limit:
            out.append(cur.decode("utf-8"))
            cur, limit = b" ", 75
        cur += cb
    out.append(cur.decode("utf-8"))
    return "\r\n".join(out)


def vtimezone(name):
    std, dst, sn, dn = VTZ[name]
    return ["BEGIN:VTIMEZONE", "TZID:" + name,
            "BEGIN:DAYLIGHT", "TZOFFSETFROM:" + std, "TZOFFSETTO:" + dst, "TZNAME:" + dn,
            "DTSTART:19700308T020000", "RRULE:FREQ=YEARLY;BYMONTH=3;BYDAY=2SU", "END:DAYLIGHT",
            "BEGIN:STANDARD", "TZOFFSETFROM:" + dst, "TZOFFSETTO:" + std, "TZNAME:" + sn,
            "DTSTART:19701101T020000", "RRULE:FREQ=YEARLY;BYMONTH=11;BYDAY=1SU", "END:STANDARD",
            "END:VTIMEZONE"]


def location_text(ev, site):
    return ", ".join(x for x in [ev.get("venue"), ev.get("town"), site["state"]] if x)


def cal_entries(ev, today):
    """List of (start_date, end_date_inclusive, start_time, end_time, uid_suffix)."""
    occ = occurrences(ev)
    if occ:
        return [(d, d, st, et, d.strftime("%Y%m%d")) for d, st, et in occ if d >= today]
    s, e = dt.date.fromisoformat(str(ev["start"])), dt.date.fromisoformat(str(ev["end"]))
    st, et = ptime(ev.get("start_time"), ev["id"], "x"), ptime(ev.get("end_time"), ev["id"], "x")
    if ev.get("rrule"):
        return [(s, s, st, et, "")]
    return [(s, e, st, et, "")]


def cal_eligible(ev):
    if ev.get("status") == "canceled":
        return False
    if ev.get("occurrences") or ev.get("rrule"):
        return True
    s, e = dt.date.fromisoformat(str(ev["start"])), dt.date.fromisoformat(str(ev["end"]))
    return (e - s).days < 7  # spans of more than 7 days get "See the schedule" instead


BANNER_CSS = "    .home-banner + .page-head { padding: 1.6rem 0 1.8rem; }\n    /* Seasonal home banner. Swap the photo through data/home-banner.json and assets/home/. */\n    .home-banner { position: relative; padding: 0; background: #0b0d10; }\n    .home-banner-media picture, .home-banner-media img { display: block; width: 100%; height: auto; }\n    .home-banner-copy {\n      position: absolute; top: 0; right: 0;\n      width: min(36rem, 46%);\n      padding: 1.6rem 4vw 3.2rem 2.2rem;\n      text-align: right;\n      color: #f6f1e8;\n      background: linear-gradient(210deg, rgba(8,10,14,0.55) 0%, rgba(8,10,14,0.22) 58%, rgba(8,10,14,0) 100%);\n    }\n    .home-banner-copy .eyebrow { color: #f6f1e8; opacity: 0.9; }\n    .home-banner-copy h1 {\n      font-family: 'Cormorant Garamond', Georgia, serif;\n      font-weight: 600;\n      font-size: clamp(1.85rem, 3.2vw, 2.7rem);\n      line-height: 1.12;\n      margin: 0 0 0.55rem;\n      color: #f6f1e8;\n      text-shadow: 0 1px 2px rgba(0,0,0,0.45);\n    }\n    .home-banner-copy .sub { margin: 0; color: rgba(246,241,232,0.9); font-size: 0.95rem; text-shadow: 0 1px 2px rgba(0,0,0,0.4); text-wrap: balance; }\n    .home-banner-cap {\n      position: absolute; right: 4vw; bottom: 0.7rem; left: auto;\n      margin: 0;\n      color: rgba(246,241,232,0.88);\n      font-size: 0.78rem;\n      letter-spacing: 0.01em;\n      text-shadow: 0 1px 2px rgba(0,0,0,0.65);\n      width: auto; height: auto; overflow: visible; clip: auto; white-space: normal;\n    }\n    @media (max-width: 720px) {\n      .home-banner { background: var(--cream); display: flex; flex-direction: column; }\n      .home-banner-media { order: 1; }\n      .home-banner-cap {\n        order: 2; position: static;\n        padding: 0.5rem 1rem 0;\n        color: var(--muted);\n        text-shadow: none;\n        font-size: 0.82rem;\n      }\n      .home-banner-copy {\n        order: 3; position: static; width: auto;\n        padding: 1.15rem 1rem 0.2rem;\n        text-align: left;\n        color: var(--ink);\n        background: none;\n      }\n      .home-banner-copy .eyebrow { color: var(--pine); opacity: 1; }\n      .home-banner-copy h1 { color: var(--ink); text-shadow: none; font-size: clamp(2rem, 7vw, 2.6rem); }\n      .home-banner-copy .sub { color: var(--muted); text-shadow: none; }\n    }\n"

def home_banner():
    """Photo banner for the Events home page only.

    Stays and other consumers fetch this script and the template, but not
    data/home-banner.json. If that file is missing, keep the original heading
    and omit the banner CSS and markup.
    """
    lead = (
        '<p class="eyebrow">Wolfeboro, New Hampshire · Lakes Region</p>\n'
        '    <h1>What&#x27;s happening in Wolfeboro</h1>\n'
        '    <p class="sub">{{UPDATED}}</p>\n    '
    )
    path = ROOT / "data" / "home-banner.json"
    if not path.is_file():
        return "", "", "", lead
    data = json.loads(path.read_text(encoding="utf-8"))
    stem = data["stem"]
    directory = data.get("dir", "assets/home").strip("/")
    widths = data["widths"]
    caption = data["caption"].strip()
    alt = data["alt"].strip()
    low = " ".join((caption, alt, stem, directory)).lower()
    if "photo by" in low or "credit" in low:
        raise DataError("home banner caption, alt and filenames should not include a photo credit")
    def srcset(ext):
        return ", ".join("/%s/%s-%d.%s %dw" % (directory, stem, w, ext, w) for w in widths)
    default = 1600 if 1600 in widths else widths[-1]
    w, h = int(data["width"]), int(data["height"])
    webp, jpg = srcset("webp"), srcset("jpg")
    default_webp = "/%s/%s-%d.webp" % (directory, stem, default)
    default_jpg = "/%s/%s-%d.jpg" % (directory, stem, default)
    for ext in ("webp", "jpg"):
        for width in widths:
            fp = ROOT / directory / ("%s-%d.%s" % (stem, width, ext))
            if not fp.is_file():
                raise DataError("missing home banner image %s" % fp.relative_to(ROOT))
    preload = ('<link rel="preload" as="image" type="image/webp" href="%s" imagesrcset="%s" imagesizes="100vw" fetchpriority="high" />'
               % (E(default_webp), E(webp))) + "\n"
    banner_css = "<style>\n" + BANNER_CSS + "  </style>\n"
    banner = (
        '<section class="home-banner" aria-label="%s">'
        '<div class="home-banner-media"><picture>'
        '<source type="image/webp" srcset="%s" sizes="100vw" />'
        '<img src="%s" srcset="%s" sizes="100vw" width="%d" height="%d" alt="%s" fetchpriority="high" decoding="async" />'
        '</picture></div>'
        '<p class="home-banner-cap">%s</p>'
        '<div class="home-banner-copy">'
        '<p class="eyebrow">Wolfeboro, New Hampshire · Lakes Region</p>'
        '<h1>What&#x27;s happening in Wolfeboro</h1>'
        '<p class="sub">{{UPDATED}}</p>'
        '</div></section>\n'
    ) % (E(caption), E(webp), E(default_jpg), E(jpg), w, h, E(alt, quote=True), E(caption))
    return preload, banner_css, banner, ""



def build_ics(ev, cfg, site, today, stamp):
    tzn = site["timezone"]
    tz = tzinfo(tzn)
    status = ev.get("status", "confirmed")
    title = clean_title(ev["title"])
    summary = ("Tentative: " if status == "tentative" else "") + title
    checked = ev.get("verified_on") or ""
    desc = "%s\nDetails: %s\nDate checked %s. Check the organizer's page before you go." % (plain(ev["summary"]), ev["url"], checked)
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//%s//events//EN" % cfg["domain"],
             "CALSCALE:GREGORIAN", "METHOD:PUBLISH"]
    entries = cal_entries(ev, today)
    timed = any(x[2] for x in entries)
    if timed:
        lines += vtimezone(tzn)
    for s, e, st, et, suf in entries:
        uid = "%s%s@%s" % (ev["id"], "-" + suf if suf else "", cfg["domain"])
        lines += ["BEGIN:VEVENT", "UID:" + uid, "DTSTAMP:" + stamp]
        if st:
            lines.append("DTSTART;TZID=%s:%s" % (tzn, dt.datetime.combine(s, st).strftime("%Y%m%dT%H%M%S")))
            if et:
                lines.append("DTEND;TZID=%s:%s" % (tzn, dt.datetime.combine(e if e != s and not ev.get("rrule") else s, et).strftime("%Y%m%dT%H%M%S")))
        else:
            lines.append("DTSTART;VALUE=DATE:" + s.strftime("%Y%m%d"))
            lines.append("DTEND;VALUE=DATE:" + (e + dt.timedelta(days=1)).strftime("%Y%m%d"))
        if ev.get("rrule"):
            rule = str(ev["rrule"]).replace("RRULE:", "")
            if "UNTIL=" not in rule and "COUNT=" not in rule:
                end = dt.date.fromisoformat(str(ev["end"]))
                if st:
                    u = dt.datetime.combine(end, dt.time(23, 59, 59)).replace(tzinfo=tz).astimezone(dt.timezone.utc)
                    rule += ";UNTIL=" + u.strftime("%Y%m%dT%H%M%SZ")
                else:
                    rule += ";UNTIL=" + end.strftime("%Y%m%d")
            lines.append("RRULE:" + rule)
            for x in ev.get("exdates") or []:
                xd = dt.date.fromisoformat(str(x))
                if st:
                    lines.append("EXDATE;TZID=%s:%s" % (tzn, dt.datetime.combine(xd, st).strftime("%Y%m%dT%H%M%S")))
                else:
                    lines.append("EXDATE;VALUE=DATE:" + xd.strftime("%Y%m%d"))
        lines += ["SUMMARY:" + ics_escape(summary),
                  "LOCATION:" + ics_escape(location_text(ev, site)),
                  "DESCRIPTION:" + ics_escape(desc),
                  "URL:" + ev["url"],
                  "STATUS:" + {"confirmed": "CONFIRMED", "tentative": "TENTATIVE", "canceled": "CANCELLED"}[status],
                  "TRANSP:TRANSPARENT" if not st else "TRANSP:OPAQUE",
                  "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return "\r\n".join(fold(x) for x in lines) + "\r\n"


def google_link(ev, site, today):
    entries = cal_entries(ev, today)
    if not entries:
        return None
    s, e, st, et, _ = entries[0]
    if st:
        a = dt.datetime.combine(s, st).strftime("%Y%m%dT%H%M%S")
        b = dt.datetime.combine(e if not ev.get("rrule") else s, et).strftime("%Y%m%dT%H%M%S") if et else a
    else:
        a, b = s.strftime("%Y%m%d"), (e + dt.timedelta(days=1)).strftime("%Y%m%d")
    status = ev.get("status", "confirmed")
    q = [("action", "TEMPLATE"),
         ("text", ("Tentative: " if status == "tentative" else "") + clean_title(ev["title"])),
         ("dates", a + "/" + b), ("ctz", site["timezone"]),
         ("details", "%s\nDetails: %s" % (plain(ev["summary"]), ev["url"])),
         ("location", location_text(ev, site))]
    if ev.get("rrule"):
        rule = str(ev["rrule"]).replace("RRULE:", "")
        if "UNTIL=" not in rule and "COUNT=" not in rule:
            rule += ";UNTIL=" + dt.date.fromisoformat(str(ev["end"])).strftime("%Y%m%d")
        q.append(("recur", "RRULE:" + rule))
    return "https://calendar.google.com/calendar/render?" + urllib.parse.urlencode(q, quote_via=urllib.parse.quote)


def cal_links_html(ics_href, gurl, title):
    return ('<div class="ev-cal"><a href="%s" download>Apple or Outlook (.ics)<span class="ev-sr"> file for %s</span></a>'
            '<a href="%s" target="_blank" rel="noopener">Google Calendar<span class="ev-sr"> for %s (opens in a new tab)</span></a></div>'
            % (E(ics_href), E(title), E(gurl), E(title)))


# ---------- page ----------

_WDN = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def recur_weekdays(text):
    """Weekdays named in plural form ("Tuesdays and Thursdays"), as 0..6."""
    t = (text or "").lower()
    return {i for i, n in enumerate(_WDN) if re.search(r"\b%ss\b" % n, t)}


_M_ORD = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "last": -1,
          "1st": 1, "2nd": 2, "3rd": 3, "4th": 4, "5th": 5}
_M_ORD_RE = r"(?:first|second|third|fourth|fifth|last|1st|2nd|3rd|4th|5th)"
_M_DAY_RE = r"(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)"
_M_PATTERN = re.compile(
    r"\b(%s(?:\s*(?:,\s*(?:and\s+)?|and\s+|&\s*|/)\s*%s)*)\s+(%s)s?\b"
    % (_M_ORD_RE, _M_ORD_RE, _M_DAY_RE))
_M_NAMES = (r"(?:january|february|march|april|may|june|july|august|september|october|november|december|"
            r"jan|feb|mar|apr|jun|jul|aug|sept|sep|oct|nov|dec)")
_M_DAYNUM = r"\d{1,2}(?![\d:]|\.\d)(?:st|nd|rd|th)?\b(?!\s*(?:a\.m\.|p\.m\.|am\b|pm\b|to\b))"
_M_DATE = re.compile(
    r"\b(%s)\.?\s+(%s)((?:\s*(?:,\s*(?:and\s+)?|and\s+|&\s*)%s)*)(?:,?\s+(20\d{2})\b)?"
    % (_M_NAMES, _M_DAYNUM, _M_DAYNUM))
_M_TIME = re.compile(
    r"\b(?:\d{1,2}(?::\d{2})?\s*(?:a\.m\.|p\.m\.|am\b|pm\b)?\s*(?:to|-)\s*)?"
    r"\d{1,2}(?::\d{2})?\s*(?:a\.m\.|p\.m\.|am\b|pm\b)")


def is_monthly(text):
    """Whether a recurrence describes a monthly series rather than a weekly one."""
    t = (text or "").lower()
    return bool(_M_PATTERN.search(t) or re.search(
        r"\b(?:monthly|bimonthly|bi-monthly|(?:each|every|of the|other|once a)\s+months?)\b", t))


def _monthly_dates(part, s, e):
    """Read a complete list of written dates; return None if any part is unclear."""
    part = ' '.join(part.split())
    while ' ,' in part:
        part = part.replace(' ,', ',')
    part = part.strip(' .,;')
    if not part:
        return None
    dates = set()
    pos = 0
    while pos < len(part):
        sep = re.match(r"\s*(?:,\s*(?:and\s+)?|;\s*|and\s+|&\s*)?\s*", part[pos:])
        if pos and (not sep.group(0).strip()):
            return None
        if not pos and sep.group(0).strip():
            return None
        pos += len(sep.group(0))
        # An optional written weekday may precede a date.
        wd = re.match(r"(?:mon|tue|wed|thu|fri|sat|sun)(?:day|sday|nesday|rsday|urday)?\.?,?\s+", part[pos:])
        weekday = None
        if wd:
            weekday = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"].index(wd.group(0)[:3])
            pos += len(wd.group(0))
        m = _M_DATE.match(part, pos)
        if not m:
            return None
        month = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"].index(m.group(1)[:3]) + 1
        days = [int(re.match(r"\d+", m.group(2)).group(0))]
        days += [int(x) for x in re.findall(r"\d{1,2}", m.group(3) or "")]
        if weekday is not None and len(days) > 1:
            return None
        for j, day in enumerate(days):
            year = m.group(4) if j == 0 else None
            candidates = []
            for y in ([int(year)] if year else range(s.year, e.year + 1)):
                try:
                    d = dt.date(y, month, day)
                except ValueError:
                    continue
                if s <= d <= e:
                    candidates.append(d)
            if len(candidates) != 1:
                return None
            d = candidates[0]
            if weekday is not None and d.weekday() != weekday:
                return None
            dates.add(d)
        pos = m.end()
    return dates or None


def next_monthly(ev, today):
    """Next monthly meeting from the listing itself; None when it cannot be read reliably."""
    t = (ev.get("recurrence") or "").lower().strip()
    s, e = dt.date.fromisoformat(str(ev["start"])), dt.date.fromisoformat(str(ev["end"]))
    excluded = {str(x) for x in (ev.get("exdates") or [])}
    t = _M_TIME.sub(" ", t)

    # Split off a written date list, ignoring colons within times such as 19:00.
    parts = re.split(r"(?<!\d):|:(?!\d)", t, maxsplit=1)
    prefix = parts[0]
    dates = None
    if len(parts) == 2:
        dates = _monthly_dates(parts[1], s, e)
        if dates is None:
            return None
    else:
        first = re.search(r"\b%s\.?\s+\d" % _M_NAMES, t)
        if first:
            dates = _monthly_dates(t[first.start():], s, e)
            if dates is None:
                return None
            prefix = t[:first.start()]

    patterns = []
    for m in _M_PATTERN.finditer(prefix):
        for ordinal in re.findall(r"\b%s\b" % _M_ORD_RE, m.group(1)):
            patterns.append((_M_ORD[ordinal], _WDN.index(m.group(2))))
    rest = _M_PATTERN.sub(" ", prefix)
    rest = re.sub(r"\b(?:every|each|of|the|on|at|meets|meeting|monthly|once|a|month|and|from|noon)\b", " ", rest)
    rest = re.sub(r"\b(?:\d{1,2}:\d{2})(?:\s*(?:to|-)\s*\d{1,2}:\d{2})?\b", " ", rest)
    rest = re.sub(r"[\s,;.&()/-]+", "", rest)
    if rest:
        return None

    if dates is not None:
        return next((d for d in sorted(dates) if d >= today and d.isoformat() not in excluded), None)
    if not patterns:
        return None

    candidates = set()
    y, mth = max(s, today).year, max(s, today).month
    while (y, mth) <= (e.year, e.month):
        for n, wd in patterns:
            if n == 5:
                d = _nth_wd(y, mth, wd, 1) + dt.timedelta(weeks=4)
            else:
                d = _nth_wd(y, mth, wd, n)
            if d.month == mth and max(s, today) <= d <= e and d.isoformat() not in excluded:
                candidates.add(d)
        y, mth = (y + 1, 1) if mth == 12 else (y, mth + 1)
    return min(candidates) if candidates else None


def next_recurring(ev, today):
    """Next meeting date of an ongoing weekly or monthly event (start..end), else None."""
    if is_monthly(ev.get("recurrence")):
        return next_monthly(ev, today)
    wds = recur_weekdays(ev.get("recurrence"))
    if not wds:
        return None
    s, e = dt.date.fromisoformat(str(ev["start"])), dt.date.fromisoformat(str(ev["end"]))
    d = max(s, today)
    while d <= e:
        if d.weekday() in wds:
            return d
        d += dt.timedelta(days=1)
    return None


_MON = {n: i + 1 for i, n in enumerate(["january", "february", "march", "april", "may", "june", "july",
                                        "august", "september", "october", "november", "december"])}
_QUAL_DAY = {"early": 5, "mid": 15, "late": 25}
_ORD = {"first": 1, "second": 2, "third": 3, "fourth": 4, "last": -1}


def _nth_wd(y, m, wd, n):
    """n-th weekday wd (0=Mon) of month m; n=-1 for the last one."""
    if n > 0:
        d = dt.date(y, m, 1)
        d += dt.timedelta(days=(wd - d.weekday()) % 7)
        return d + dt.timedelta(weeks=n - 1)
    d = dt.date(y + (m == 12), m % 12 + 1, 1) - dt.timedelta(days=1)
    return d - dt.timedelta(days=(d.weekday() - wd) % 7)


def _holiday(text, y):
    """(start, end) for holiday phrases in text, or None."""
    t = text.lower()
    if "columbus day" in t or "indigenous peoples" in t:
        mon = _nth_wd(y, 10, 0, 2)
        return (mon - dt.timedelta(days=2), mon) if "weekend" in t else (mon, mon)
    if "thanksgiving" in t:
        th = _nth_wd(y, 11, 3, 4)
        if "saturday after" in t:
            return (th + dt.timedelta(days=2),) * 2
        return (th, th)
    if "memorial day" in t:
        mon = _nth_wd(y, 5, 0, -1)
        return (mon - dt.timedelta(days=2), mon) if "weekend" in t else (mon, mon)
    return None


def _labor_day(y):
    return _nth_wd(y, 9, 0, 1)


def typical_range(text, y):
    """Best-guess (start, end) in year y from a phrase like 'late May', 'early February,
    3 days', 'July to early September', 'second weekend of August'. None if no clue."""
    t = (text or "").lower()
    h = _holiday(t, y)
    if h:
        return h
    m = re.search(r"\b(first|second|third|fourth|last) weekend (?:of|in) (\w+)", t)
    if m and m.group(2) in _MON:
        sat = _nth_wd(y, _MON[m.group(2)], 5, _ORD[m.group(1)])
        return sat - dt.timedelta(days=1), sat + dt.timedelta(days=1)
    # month mentions, each with an optional early/mid/late qualifier
    pts = []
    for mm in re.finditer(r"\b(?:(early|mid|late)[- ])?(%s)\b" % "|".join(_MON), t):
        q, mon = mm.group(1), _MON[mm.group(2)]
        pts.append((q, mon, mm.start()))
    if "labor day" in t:
        pts.append(("labor", 9, t.index("labor day")))
    pts.sort(key=lambda x: x[2])
    if not pts:
        if "summer" in t:
            return dt.date(y, 6, 21), _labor_day(y)
        if "spring" in t:
            return dt.date(y, 3, 20), dt.date(y, 6, 20)
        return None

    def pt(q, mon, end):
        if q == "labor":
            return _labor_day(y)
        if q:
            return dt.date(y, mon, _QUAL_DAY[q])
        if end:  # month only, as an end: last day of the month
            return dt.date(y + (mon == 12), mon % 12 + 1, 1) - dt.timedelta(days=1)
        return dt.date(y, mon, 1)
    q, mon, _ = pts[0]
    start = pt(q, mon, False)
    if len(pts) > 1 and re.search(r"\bto\b|through|-", t[pts[0][2]:pts[1][2]]):
        end = pt(pts[1][0], pts[1][1], True)
    else:
        nd = re.search(r"(\d+) days", t)
        if nd:
            end = start + dt.timedelta(days=int(nd.group(1)) - 1)
        elif q is None and "saturday" not in t:
            end = pt(None, mon, True)   # month only: the whole month
        else:
            end = start
    if end < start:
        end = end.replace(year=end.year + 1)
    return start, end


def annual_next(a, today):
    """(next start, next end, source) for an annual event, as of today.
    Posted dates win if any posted segment has not ended; otherwise the typical
    date, rolled to next year once it has passed."""
    segs = []
    for part in str(a.get("next_confirmed", "")).split(";"):
        ds = re.findall(r"\d{4}-\d{2}-\d{2}", part)
        if ds:
            segs.append((dt.date.fromisoformat(ds[0]), dt.date.fromisoformat(ds[-1])))
    if a.get("next_start"):
        s0 = dt.date.fromisoformat(str(a["next_start"]))
        segs.append((s0, dt.date.fromisoformat(str(a.get("next_end") or s0))))
    live = sorted(x for x in segs if x[1] >= today)
    if live:
        return live[0][0], live[0][1], "posted"
    for y in (today.year, today.year + 1, today.year + 2):
        r = typical_range(a.get("typical", ""), y)
        if r is None:
            break
        if r[1] >= today:
            return r[0], r[1], "typical"
    return dt.date.max, dt.date.max, "unknown"


def month_key(d):
    return (d.year, d.month)


def next_month(ym):
    y, m = ym
    return (y + 1, 1) if m == 12 else (y, m + 1)


def around_town_cats(cfg):
    return set(cfg.get("around_town_categories") or ())


def on_events_page(ev, cfg):
    """True if the card belongs on the Events page (False: Around Town only)."""
    if ev["category"] not in around_town_cats(cfg):
        return True
    return bool((ev["category"] == "civic" and ev.get("major")) or ev.get("also_on_events"))


def around_town_href(cfg):
    """Relative link on the Events build, absolute where the page is reused (Stays)."""
    if (ROOT / "data" / "around-town.json").is_file():
        return "/around-town/"
    return cfg.get("around_town_url", "https://wolfeboroevents.com/around-town/")


def latest_checked_date(data):
    """Newest checked date for the home header.

    Uses the later of the top-level last_checked and any event verified_on,
    so the header cannot lag behind a card that was rechecked later.
    """
    dates = []
    if data.get("last_checked"):
        dates.append(dt.date.fromisoformat(str(data["last_checked"])))
    for ev in data.get("events") or []:
        v = ev.get("verified_on")
        if v:
            dates.append(dt.date.fromisoformat(str(v)))
    if not dates:
        raise DataError("no last_checked or verified_on date to show in the header")
    return max(dates)


def search_attr(ev, title, g, place):
    """Public fields only: title, description, place and category."""
    fields = [title, plain(ev.get("summary")), place, GROUP_LABEL[g], ev.get("category")]
    return ' data-search="%s"' % E(" ".join(str(x) for x in fields if x), quote=True)


SEARCH_HTML = '<div class="ev-search" id="ev-search" role="search" aria-label="Search upcoming events" hidden><label for="ev-search-input">Search events</label><div class="ev-search-field"><input id="ev-search-input" type="search" name="q" enterkeyhint="search" autocomplete="off" placeholder="Event, place or category" /><button type="button" class="ev-search-x" id="ev-search-x" data-search-clear aria-label="Clear search" hidden><svg aria-hidden="true" focusable="false" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M6 6l12 12M18 6L6 18"/></svg></button></div><div class="ev-search-month" id="ev-search-month" hidden><span id="ev-search-month-text"></span><button type="button" class="ev-linkbtn" id="ev-search-all">Show all months</button></div></div>'
SEARCH_EMPTY_HTML = '<div class="ev-search-empty" id="ev-search-empty" hidden><p>No events match your search. Try another search or change the filters.</p><button type="button" class="ev-chip" data-search-clear>Clear</button></div>'


def build(cfg, today, stamp):
    data, site = load(cfg)
    tz = tzinfo(site["timezone"])
    base = cfg["base_path"]
    cal_dir = (ROOT / cfg["out"]).parent / "cal"
    cal_dir.mkdir(parents=True, exist_ok=True)
    for old in cal_dir.glob("*.ics"):
        old.unlink()
    town_label = cfg["town_label"]

    # ----- Plan ahead -----
    # STANDING RULE from Andrew (2026-10-25): Plan ahead is ordered by each event's next occurrence from the build date (posted date if still ahead, else the typical date phrase, rolled to next year after its end date).
    # Do not change this ordering without his OK. Checked by scripts/test_plan_ahead_order.py.
    # Soonest next occurrence first, computed from the build date (posted date if
    # one is still ahead, else the typical date rolled forward). Nightly rebuilds
    # keep the order current.
    annual = sorted(data.get("annual", []), key=lambda a: (annual_next(a, today)[:2], a["title"]))
    cards = []
    for i, a in enumerate(annual):
        nxt = str(a.get("next_confirmed", "")).strip()
        past = a.get("next_end") and dt.date.fromisoformat(str(a["next_end"])) < today
        if past or not nxt or "not posted" in nxt.lower():
            next_html = '<p class="ev-next ev-tba">%s</p>' % E(cfg.get("not_posted_text", "Next year's date isn't out yet"))
        else:
            next_html = '<p class="ev-next">%s</p>' % E(a.get("next_text") or ("Next: " + fmt_text_dates(nxt)))
        add = ""
        if a.get("next_start") and not past and dt.date.fromisoformat(str(a["next_start"])) >= today:
            aid = "annual-" + re.sub(r"[^a-z0-9]+", "-", a["title"].lower()).strip("-")
            pseudo = {"id": aid, "title": a["title"], "start": a["next_start"], "end": a.get("next_end") or a["next_start"],
                      "summary": a.get("typical", ""), "url": a["source_url"], "town": a.get("town", ""),
                      "status": "confirmed", "verified_on": data["last_checked"]}
            (cal_dir / (aid + ".ics")).write_bytes(build_ics(pseudo, cfg, site, today, stamp).encode("utf-8"))
            add = ('<details class="ev-add"><summary>Add to calendar</summary>%s</details>'
                   % cal_links_html(base + "cal/" + aid + ".ics", google_link(pseudo, site, today), a["title"]))
        note = (" " + E(a["title_note"])) if a.get("title_note") else ""
        cls = ' class="ev-more"' if i >= 6 else ""
        cards.append('<li%s data-next="%s"><h3><a href="%s">%s</a>%s</h3><p class="ev-typ">%s</p>%s%s</li>' % (
            cls, annual_next(a, today)[0].isoformat(), E(a["source_url"]), E(a["title"]), note, E(a.get("typical", "")), next_html, add))
    extra = len(annual) - 6
    more = ('<details class="ev-showmore"><summary>Show %d more annual event%s</summary></details>' % (extra, "" if extra == 1 else "s")
            if extra > 0 else "")
    plan_html = ('<section class="ev-sec ev-pa" id="plan-ahead" aria-labelledby="plan-ahead-h"><div class="ev-wrap">'
                 '<h2 class="section-title" id="plan-ahead-h">Plan ahead</h2>'
                 '<p class="ev-sub">The big annual events. Where organizers have posted next year&#x27;s dates, they&#x27;re here.</p>'
                 '<ul class="ev-annual">%s</ul>%s</div></section>' % ("".join(cards), more))

    # ----- Coming up: decide what is visible and where it goes -----
    rows = {}      # (y, m) -> list of (sort_key, html, ev)
    still = {}     # (y, m) -> list of html
    ld = []
    last_month = month_key(today)
    groups_used = set()
    civic_now = 0   # civic cards (major and routine) in the current month
    visible = 0
    for ev in data.get("events", []):
        if not on_events_page(ev, cfg):
            continue   # lives on /around-town/
        s, e = dt.date.fromisoformat(str(ev["start"])), dt.date.fromisoformat(str(ev["end"]))
        status = ev.get("status", "confirmed")
        occ = [o for o in occurrences(ev) if o[0] >= today]
        if ev.get("occurrences"):
            if not occ:
                continue
            placements = []
            for ym in sorted({month_key(o[0]) for o in occ}):
                mo = [o for o in occ if month_key(o[0]) == ym]
                placements.append((ym, mo[0][0], mo[-1][0], mo))
            last = occ[-1][0]
        else:
            if e < today:
                continue
            nxt = next_recurring(ev, today) if s < today else None
            if nxt:
                # Ongoing weekly event: badge and sort use the next meeting date.
                placements = [(month_key(nxt), nxt, e, None)]
            else:
                placements = [(month_key(max(s, today)), s, e, None)]
            ym = placements[0][0]
            last = e
        if status == "canceled" and placements[0][0] < month_key(today):
            continue
        visible += 1
        g = group_of(ev["category"])
        groups_used.add(g)
        title = clean_title(ev["title"])
        eligible = cal_eligible(ev)
        ics_href = base + "cal/" + ev["id"] + ".ics"
        if eligible:
            (cal_dir / (ev["id"] + ".ics")).write_bytes(build_ics(ev, cfg, site, today, stamp).encode("utf-8"))
            gurl = google_link(ev, site, today)
        last_month = max(last_month, month_key(last), *(p[0] for p in placements))
        tier = ev.get("tier", 3)
        # Hidden under All until their filter chip is tapped: routine civic meetings and classes.
        routine = (ev["category"] == "civic" and not ev.get("major")) or ev["category"] == "classes"
        for ym, show_s, show_e, mo in placements:
            # time line
            st = ptime(ev.get("start_time"), ev["id"], "x")
            if mo:
                st = mo[0][1]
            ttext = ev.get("time") or ev.get("recurrence") or ""
            if mo and len(occ) > 1 and not ev.get("time"):
                ttext = (ev.get("recurrence") or "")
            place = ", ".join(x for x in [ev.get("venue"), ev.get("town")] if x)
            if ttext and st:
                tl = '<time datetime="%sT%s">%s</time>' % (show_s.isoformat(), st.strftime("%H:%M"), E(ttext))
            else:
                tl = E(ttext)
            meta = (tl + " · " if tl else "") + E(place)
            if mo and len(mo) > 1:
                meta = E("Dates this month: " + ", ".join(mon_d(o[0]) for o in mo)) + "<br>" + meta
            # date block
            to = ""
            if show_e != show_s and not mo:
                to = '<span class="ev-to">to <time datetime="%s">%s</time></span>' % (show_e.isoformat(), mon_d(show_e))
            elif mo and len(mo) > 1:
                to = '<span class="ev-to">+%d more</span>' % (len(mo) - 1)
            if show_s < today and not mo:
                # Already running: show the end date, not a start date in the past.
                dblock = ('<div class="ev-date ev-running"><span class="ev-mo">Thru</span><time datetime="%s">'
                          '<span class="ev-d">%d</span><span class="ev-wd">%s</span></time></div>'
                          % (show_e.isoformat(), show_e.day, ABBR[show_e.month - 1]))
            else:
                dblock = ('<div class="ev-date"><time datetime="%s"><span class="ev-mo">%s</span>'
                          '<span class="ev-d">%d</span><span class="ev-wd">%s</span></time>%s</div>'
                          % (show_s.isoformat(), ABBR[show_s.month - 1], show_s.day, WD[show_s.weekday()], to))
            tags = ['<span class="ev-cat">%s</span>' % GROUP_LABEL[g]]
            monthly_next = nxt if not ev.get("occurrences") and s < today and is_monthly(ev.get("recurrence")) else None
            if s < today and not mo and not monthly_next:
                tags.append('<span class="ev-status">Running now</span>')
            if status == "tentative":
                tags.append('<span class="ev-status">Tentative</span>')
            if status == "canceled":
                tags.append('<span class="ev-status ev-cxl">Canceled</span>')
            if ev.get("sold_out") is True:
                tags.append('<span class="ev-status ev-soldout">Sold Out</span>')
            if tier in (1, 2):
                tags.append('<span class="ev-annualtag">Annual</span>')
            # disclosure
            inner = []
            if status == "canceled":
                pass
            elif eligible:
                inner.append(cal_links_html(ics_href, gurl, title))
            else:
                inner.append('<div class="ev-cal"><a href="%s">See the schedule<span class="ev-sr"> for %s</span></a></div>' % (E(ev["url"]), E(title)))
            fine = []
            if ev.get("venue_url"):
                fine.append('Venue: <a href="%s">%s</a>.' % (E(ev["venue_url"]), E(place_name(ev.get("venue"), ev.get("town")))))
            for name, u in (ev.get("related_links") or {}).items():
                fine.append('<a href="%s">%s</a>.' % (E(u), E(name)))
            if ev.get("verified_on"):
                vd = dt.date.fromisoformat(str(ev["verified_on"]))
                fine.append("Date checked %s against the organizer's page. Plans change, so check their page before you go." % mon_d(vd))
            if fine:
                inner.append('<p class="ev-fine">%s</p>' % " ".join(fine))
            summ = "Add to calendar" if status != "canceled" else "Details"
            if status != "canceled" and not eligible:
                summ = "Schedule and details"
            disc = '<details class="ev-add"><summary>%s<span class="ev-sr">: %s</span></summary>%s</details>' % (summ, E(title), "".join(inner))
            cls = "ev k-%s%s%s" % (g, " ev-canceled" if status == "canceled" else "", " ev-f-off" if routine else "")
            watch = ""
            wlinks = []
            if ev.get("watch_url"):
                wl = ev.get("watch_label") or "Watch on WACM"
                wlinks.append('<a href="%s">%s<span class="ev-sr">: %s, live or recorded</span></a>'
                              % (E(ev["watch_url"]), E(wl), E(title)))
            if ev.get("youtube_live_url"):
                wlinks.append('<a href="%s" target="_blank" rel="noopener">Watch live on WACM'
                              '<span class="ev-sr">: %s (opens in a new tab)</span></a>'
                              % (E(ev["youtube_live_url"]), E(title)))
            if wlinks:
                watch = '<p class="ev-watch">%s</p>' % "".join(wlinks)
            row = ('<li class="%s" data-cat="%s" data-end="%s"%s%s>%s<div class="ev-body"><h4><a href="%s">%s</a></h4>'
                   '<p class="ev-meta">%s</p><p class="ev-sum">%s</p><div class="ev-tags">%s</div>%s%s</div></li>'
                   % (cls, g, (mo[-1][0] if mo else show_e).isoformat(), " data-routine" if routine else "",
                      search_attr(ev, title, g, place), dblock,
                      E(ev["url"]), E(title), meta, md(ev["summary"]), "".join(tags), watch, disc))
            rows.setdefault(ym, []).append(((show_s, tier, title), row, routine))
            if g == "civic" and status != "canceled" and ym == month_key(today):
                civic_now += 1
        # still running (no occurrences, spans later months)
        if not ev.get("occurrences") and status != "canceled":
            ym = next_month(placements[0][0])
            while ym <= month_key(e):
                rec = ev.get("recurrence") or ""
                rec = re.split(r"\s*[;(]|:\s", rec)[0].strip().rstrip(",") if rec else ""
                bits = '<a href="%s">%s</a>%s (through %s)' % (E(ev["url"]), E(short_title(ev["title"])), (", " + E(rec)) if rec else "", mon_d(e))
                still.setdefault(ym, []).append((s, bits, g, search_attr(ev, title, g, ", ".join(
                    x for x in [ev.get("venue"), ev.get("town")] if x))))
                ym = next_month(ym)
        # JSON-LD
        entries = [(o[0], o[0], o[1], o[2]) for o in occ][:12] if ev.get("occurrences") else [(s, e, ptime(ev.get("start_time"), ev["id"], "x"), ptime(ev.get("end_time"), ev["id"], "x"))]
        for a, b, st, et in ([] if (routine and ev["category"] != "classes") else entries):   # classes are hidden under All but still listed in the structured data
            item = {"@context": "https://schema.org", "@type": "Event", "name": title,
                    "description": plain(ev["summary"]),
                    "startDate": iso_local(a, st, tz) if st else a.isoformat(),
                    "endDate": iso_local(b, et, tz) if (st and et) else b.isoformat(),
                    "eventStatus": "https://schema.org/EventCancelled" if status == "canceled" else "https://schema.org/EventScheduled",
                    "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode",
                    "location": {"@type": "Place", "name": place_name(ev.get("venue"), ev["town"]),
                                 "address": {"@type": "PostalAddress", "addressLocality": ev["town"],
                                             "addressRegion": site["state"], "addressCountry": "US"}},
                    "url": ev["url"]}
            if ev.get("organizer"):
                item["organizer"] = {"@type": "Organization", "name": ev["organizer"]}
            ld.append(item)

    # ----- month bar + sections -----
    months = []
    ym = month_key(today)
    while ym <= last_month:
        months.append(ym)
        ym = next_month(ym)
    chips, secs = [], []
    prev_year = None
    for (y, m) in months:
        mid = "m-%04d-%02d" % (y, m)
        month_rows = rows.get((y, m), [])
        # STANDING RULE from Andrew (2026-10-25): ongoing recurring events sort and badge by their next meeting date, so every month is in badge-date order.
        # Do not change this ordering without his OK. Checked by scripts/test_events_sort.py.
        # Soonest first by the date on the badge. Ongoing weekly events carry their
        # next meeting date. Other running events count as today and go after
        # items dated today. Past events are dropped above.
        def sort_key(k):
            show_s, tier, title = k
            return (max(show_s, today), 1 if show_s < today else 0, tier, title)
        ordered = sorted(month_rows, key=lambda x: sort_key(x[0]))
        items = [r for _, r, _rt in ordered]
        n = sum(1 for _, _r, rt in ordered if not rt)   # routine civic and classes cards are hidden by default
        label = ABBR[m - 1] + (" %d" % y if prev_year is not None and y != prev_year else "")
        prev_year = y
        chips.append('<li><a class="ev-chip ev-mchip%s" href="#%s" data-m="%s">%s<span class="ev-n">%d</span>'
                     '<span class="ev-sr"> events</span></a></li>' % (" ev-zero" if n == 0 else "", mid, mid, label, n))
        sec = ['<section class="ev-month" id="%s" aria-labelledby="%s-h"><h3 class="ev-month-h" id="%s-h">%s %d</h3>' % (mid, mid, mid, MONTHS[m - 1], y)]
        st_items = sorted(still.get((y, m), []))
        if st_items:
            sec.append('<p class="ev-still"><strong>Still running:</strong> %s</p>'
                       % " · ".join('<span data-cat="%s"%s>%s</span>' % (g, sa, b) for _, b, g, sa in st_items))
        empty_msg = ('<p class="ev-empty">Nothing on our list for %s yet. We add events on the first Monday of each month. '
                     'In the meantime, see <a href="#plan-ahead">Plan ahead</a> for the big annual events.</p>'
                     % MONTHS[m - 1])
        if not n:
            sec.append(empty_msg)
        if items:
            sec.append('<ul class="ev-list">%s</ul>' % "".join(items))
        sec.append('<p class="ev-nomatch" hidden></p></section>')
        secs.append("".join(sec))

    filt = ['<button type="button" class="ev-chip ev-fchip" aria-pressed="true" data-f="all">All</button>']
    at_cats = around_town_cats(cfg)
    for k, label, cats in GROUPS:
        if at_cats and set(cats) <= at_cats:
            continue   # Classes and Town and civic chips live on Around Town
        if k in groups_used:
            filt.append('<button type="button" class="ev-chip ev-fchip k-%s" aria-pressed="false" data-f="%s">'
                        '<span class="ev-dot" aria-hidden="true"></span>%s</button>' % (k, k, label))
    civic_line = ""
    if at_cats:
        civic_line = ('<p class="ev-civic-line ev-at-line"><a href="%s">Town meetings, classes and more are on Around Town</a></p>'
                      % E(around_town_href(cfg)))
    elif "civic" in groups_used:
        lbl = ("Town meetings this month (%d)" % civic_now) if civic_now else "Town meetings and elections"
        civic_line = ('<p class="ev-civic-line" id="ev-civic-line" hidden><button type="button" class="ev-linkbtn" data-f-go="civic">%s'
                      '<span class="ev-sr">: show Town and civic events</span></button></p>'
                      '<noscript><p class="ev-civic-line">Town meetings and elections are on the '
                      '<a href="%s">Town of Wolfeboro calendar</a>.</p></noscript>'
                      % (E(lbl), E(cfg.get("civic_calendar_url", "https://www.wolfeboronh.us/Calendar.aspx"))))
    if visible:
        secs.insert(0, SEARCH_EMPTY_HTML)
        body = SEARCH_HTML + ('<nav class="ev-bar" aria-label="Jump to month"><ul class="ev-row">%s</ul></nav>'
                '<div class="ev-filters ev-row" role="group" aria-label="Show events by type" hidden>%s</div>'
                '%s<p class="ev-sr" aria-live="polite" id="ev-count"></p>%s'
                % ("".join(chips), "".join(filt), civic_line, "".join(secs)))
    else:
        body = "<p class=\"ev-empty\">We&#x27;re between seasons. New events go up on the first Monday of each month.</p>"
    coming_html = ('<section class="ev-sec ev-cu" id="coming-up" aria-labelledby="coming-up-h"><div class="ev-wrap">'
                   '<h2 class="section-title" id="coming-up-h">Coming up</h2>%s</div></section>' % body)

    component = "<!-- %s -->\n%s\n%s\n" % (VERSION, plan_html, coming_html)
    tpl = (ROOT / cfg["template"]).read_text(encoding="utf-8")
    header_checked = latest_checked_date(data)
    updated = "Updated %s %d. Dates checked against the organizer's page on %s." % (MONTHS[header_checked.month - 1], header_checked.year, mon_d(header_checked))
    jsonld = json.dumps(ld, ensure_ascii=False, indent=1).replace("</", "<\\/")
    preload, banner_css, banner, lead = home_banner()
    out = (tpl.replace("{{BANNER_PRELOAD}}", preload)
              .replace("{{BANNER_CSS}}", banner_css)
              .replace("{{HOME_BANNER}}", banner)
              .replace("{{PAGE_HEAD_LEAD}}", lead)
              .replace("{{UPDATED}}", E(updated))
              .replace("{{EVENTS_COMPONENT}}", component)
              .replace("{{JSONLD}}", jsonld))
    if "{{" in out:
        raise DataError("template %s still has an unfilled {{placeholder}}" % cfg["template"])
    if "\u2014" in out:
        raise DataError("an em dash slipped into the page; please reword the data")
    for ext in ("css", "js"):
        asset = ROOT / "assets" / "events" / ("events-component." + ext)
        if asset.is_file():
            version = hashlib.sha256(asset.read_bytes()).hexdigest()[:10]
            ref = "/assets/events/events-component." + ext + '"'
            out = out.replace(ref, "/assets/events/events-component." + ext + "?v=" + version + '"')
    dest = ROOT / cfg["out"]
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(out, encoding="utf-8")
    n_ics = len(list(cal_dir.glob("*.ics")))
    print("events: wrote %s (%d visible events, %d months, %d JSON-LD events, %d .ics files)"
          % (cfg["out"], visible, len(months), len(ld), n_ics))


def main():
    config = json.loads((ROOT / "scripts" / "events_component_config.json").read_text(encoding="utf-8"))
    now = dt.datetime.now(dt.timezone.utc)
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    for cfg in config:
        tzname = cfg.get("timezone", "America/New_York")
        today = now.astimezone(tzinfo(tzname)).date()
        if os.environ.get("EVENTS_TODAY"):
            today = dt.date.fromisoformat(os.environ["EVENTS_TODAY"])
        try:
            build(cfg, today, stamp)
        except DataError as err:
            sys.exit("events build FAILED (%s): %s" % (cfg["data"], err))
        # Around Town page and town-meetings.ics. Only on the Events build: Stays pulls this
        # script but not build_around_town.py or data/around-town.json, so this is skipped there.
        at_script = ROOT / "scripts" / "build_around_town.py"
        if cfg.get("around_town_categories") and at_script.is_file() and (ROOT / "data" / "around-town.json").is_file():
            import importlib.util
            spec = importlib.util.spec_from_file_location("build_around_town", at_script)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            try:
                mod.build(cfg, today, stamp, sys.modules[__name__])
            except DataError as err:
                sys.exit("around town build FAILED: %s" % err)


if __name__ == "__main__":
    main()
