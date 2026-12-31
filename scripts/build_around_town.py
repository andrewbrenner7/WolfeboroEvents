#!/usr/bin/env python3
"""Build /around-town/ and /town-meetings.ics for wolfeboroevents.com.

Around Town holds the things people who live here look for: every town board meeting,
Makers Mill classes (adults and kids), library programs, rec and sports info, the
transfer station and senior info, past meetings (recordings, agendas and minutes for the
current month and the 12 before it, from data/past-meetings.json merged with past civic
entries in data/events.json) and town links. Past cards have no calendar links and are in no .ics file.

Dated entries come from data/events.json (the only source of truth): every entry whose
category is in the config's around_town_categories (civic, classes, library, rec).
Undated parts (info blocks, links, board chips) come from data/around-town.json; the past
meetings archive comes from data/past-meetings.json.

Runs from scripts/events_component.py right after the Events page (so netlify.toml does
not need a new step), or on its own: python3 scripts/build_around_town.py
The Events build writes the per-event .ics files first; this adds the Around Town ones.

Rules:
  * Civic cards show date, time, place and the official link only (no summaries).
  * Live links read "Watch live on WACM" (youtube_live_url, watch?v= only).
  * town-meetings.ics has every confirmed, upcoming civic entry (routine and major),
    whatever its in_feed value. calendar.ics is not touched.
  * Never renders note, _note, also_source, source_url or verified_on text (beyond the
    "Date checked" line every card carries).
"""
import datetime as dt
import html
import importlib.util
import json
import os
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
E = html.escape
DOMAIN = "wolfeboroevents.com"
ORIGIN = "https://" + DOMAIN
PAGE_URL = ORIGIN + "/around-town/"
FEED_URL = ORIGIN + "/town-meetings.ics"
TZNAME = "America/New_York"

BOARD_NAMES = {
    "select-board": "Select Board", "planning-board": "Planning Board", "zba": "Zoning Board",
    "budget-committee": "Budget Committee", "gwrsd": "School Board", "library-trustees": "Library Trustees",
    "conservation-commission": "Conservation Commission", "heritage-commission": "Heritage Commission",
    "energy-committee": "Energy Committee", "police-commission": "Police Commission",
    "trustees-of-trust-funds": "Trustees of Trust Funds", "economic-development": "Economic Development",
    "wolfeboro-waters": "Wolfeboro Waters", "supervisors-of-checklist": "Supervisors of the Checklist",
    "town": "Town",
}
AUD = {"adults": ("adults",), "kids": ("kids",), "all-ages": ("adults", "kids")}
AUD_LABEL = {"adults": "Adults", "kids": "Kids and teens", "all-ages": "Adults and youth"}
DASHES = ("\u2014", "\u2013")
BANNED = (re.compile(r"what.s on", re.I), re.compile(r"\bbest\b", re.I))


def _load_ec():
    spec = importlib.util.spec_from_file_location("events_component", ROOT / "scripts" / "events_component.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Ctx:
    pass


def dates_ahead(ec, ev, today):
    """Upcoming (date, start_time, end_time) rows, or [] if the entry is over."""
    occ = [o for o in ec.occurrences(ev) if o[0] >= today]
    if ev.get("occurrences"):
        return occ
    s, e = dt.date.fromisoformat(str(ev["start"])), dt.date.fromisoformat(str(ev["end"]))
    if e < today:
        return []
    return [(s, ec.ptime(ev.get("start_time"), ev["id"], "x"), ec.ptime(ev.get("end_time"), ev["id"], "x"))]


def build_now(today):
    """Build time in America/New_York (naive). EVENTS_NOW (YYYY-MM-DDTHH:MM) wins; with only
    EVENTS_TODAY set it is the start of that day, so tests and faked dates stay deterministic."""
    if os.environ.get("EVENTS_NOW"):
        return dt.datetime.fromisoformat(os.environ["EVENTS_NOW"])
    if os.environ.get("EVENTS_TODAY"):
        return dt.datetime.combine(today, dt.time(0, 0))
    now = dt.datetime.now(dt.timezone.utc).astimezone(_tz()).replace(tzinfo=None)
    return now if now.date() == today else dt.datetime.combine(today, dt.time(0, 0))


def _tz():
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(TZNAME)
    except Exception:  # pragma: no cover
        return dt.timezone(dt.timedelta(hours=-5))


def started(ev, now):
    """Past rule for meetings: a single-day civic entry dated today counts as past once its
    start time (ET) has passed at build time. Without a start time it stays upcoming until the
    next day's build."""
    if ev.get("occurrences") or str(ev["start"]) != now.date().isoformat() or str(ev["end"]) != str(ev["start"]):
        return False
    st = ev.get("start_time")
    return bool(st) and st <= now.strftime("%H:%M")


def card(c, ev, chips, tags, show_summary=True):
    """One card in the shared events component markup (assets/events/events-component.css)."""
    ec, today, base = c.ec, c.today, c.base
    rows = dates_ahead(ec, ev, today)
    s, e = dt.date.fromisoformat(str(ev["start"])), dt.date.fromisoformat(str(ev["end"]))
    status = ev.get("status", "confirmed")
    title = ec.clean_title(ev["title"])
    occ = bool(ev.get("occurrences"))
    show_s = rows[0][0]
    last = rows[-1][0] if occ else e
    st = rows[0][1]
    ttext = ev.get("time") or ev.get("recurrence") or ""
    place = ", ".join(x for x in [ev.get("venue"), ev.get("town")] if x)
    tl = ('<time datetime="%sT%s">%s</time>' % (show_s.isoformat(), st.strftime("%H:%M"), E(ttext))) if (ttext and st) else E(ttext)
    meta = (tl + " · " if tl else "") + E(place)
    to = ""
    if not occ and e != s and show_s >= today:
        to = '<span class="ev-to">to <time datetime="%s">%s</time></span>' % (e.isoformat(), ec.mon_d(e))
    elif occ and len(rows) > 1:
        to = '<span class="ev-to">+%d more</span>' % (len(rows) - 1)
    if not occ and s < today:
        dblock = ('<div class="ev-date ev-running"><span class="ev-mo">Thru</span><time datetime="%s">'
                  '<span class="ev-d">%d</span><span class="ev-wd">%s</span></time></div>'
                  % (e.isoformat(), e.day, ec.ABBR[e.month - 1]))
        badge = today
    else:
        dblock = ('<div class="ev-date"><time datetime="%s"><span class="ev-mo">%s</span>'
                  '<span class="ev-d">%d</span><span class="ev-wd">%s</span></time>%s</div>'
                  % (show_s.isoformat(), ec.ABBR[show_s.month - 1], show_s.day, ec.WD[show_s.weekday()], to))
        badge = show_s
    tag_html = "".join(tags)
    if status == "tentative":
        tag_html += '<span class="ev-status">Tentative</span>'
    if status == "canceled":
        tag_html += '<span class="ev-status ev-cxl">Canceled</span>'
    if ev.get("sold_out") is True:
        tag_html += '<span class="ev-status ev-soldout">Sold Out</span>'
    inner = []
    if status != "canceled":
        if ec.cal_eligible(ev):
            (c.cal_dir / (ev["id"] + ".ics")).write_bytes(ec.build_ics(ev, c.cfg, c.site, today, c.stamp).encode("utf-8"))
            inner.append(ec.cal_links_html(base + "cal/" + ev["id"] + ".ics", ec.google_link(ev, c.site, today), title))
            summ = "Add to calendar"
        else:
            inner.append('<div class="ev-cal"><a href="%s">See the schedule<span class="ev-sr"> for %s</span></a></div>' % (E(ev["url"]), E(title)))
            summ = "Schedule and details"
    else:
        summ = "Details"
    fine = []
    if ev.get("venue_url"):
        fine.append('Venue: <a href="%s">%s</a>.' % (E(ev["venue_url"]), E(ec.place_name(ev.get("venue"), ev.get("town")))))
    if ev.get("verified_on"):
        vd = dt.date.fromisoformat(str(ev["verified_on"]))
        fine.append("Date checked %s against the organizer's page. Plans change, so check their page before you go." % ec.mon_d(vd))
    if fine:
        inner.append('<p class="ev-fine">%s</p>' % " ".join(fine))
    disc = '<details class="ev-add"><summary>%s<span class="ev-sr">: %s</span></summary>%s</details>' % (summ, E(title), "".join(inner))
    wl = []
    if ev.get("watch_url"):
        wl.append('<a href="%s">%s<span class="ev-sr">: %s, live or recorded</span></a>'
                  % (E(ev["watch_url"]), E(ev.get("watch_label") or "Watch on WACM"), E(title)))
    if ev.get("youtube_live_url"):
        wl.append('<a href="%s" target="_blank" rel="noopener">Watch live on WACM<span class="ev-sr">: %s (opens in a new tab)</span></a>'
                  % (E(ev["youtube_live_url"]), E(title)))
    watch = '<p class="ev-watch">%s</p>' % "".join(wl) if wl else ""
    summary = '<p class="ev-sum">%s</p>' % ec.md(ev["summary"]) if show_summary else ""
    kcls = {"civic": "k-civic", "classes": "k-classes", "library": "k-library", "rec": "k-outdoors"}[ev["category"]]
    html_ = ('<li class="ev %s%s" data-id="%s" data-cat="%s" data-chips="%s" data-end="%s">%s<div class="ev-body"><h4><a href="%s">%s</a></h4>'
             '<p class="ev-meta">%s</p>%s<div class="ev-tags">%s</div>%s%s</div></li>'
             % (kcls, " ev-canceled" if status == "canceled" else "", E(ev["id"]), ev["category"], " ".join(chips), last.isoformat(), dblock,
                E(ev["url"]), E(title), meta, summary, tag_html, watch, disc))
    return (badge, st or dt.time(0, 0), title), html_


def month_lists(ec, items, empty_text):
    """Cards grouped under month headings, soonest first."""
    if not items:
        return '<p class="ev-empty">%s</p>' % E(empty_text)
    items = sorted(items, key=lambda x: x[0])
    out, cur = [], None
    for key, h in items:
        ym = (key[0].year, key[0].month)
        if ym != cur:
            if cur:
                out.append("</ul></div>")
            out.append('<div class="at-month"><h3 class="ev-month-h">%s %d</h3><ul class="ev-list">' % (ec.MONTHS[ym[1] - 1], ym[0]))
            cur = ym
        out.append(h)
    out.append("</ul></div>")
    return "".join(out)


def chip_bar(key, label, chips, counts):
    btns = ['<button type="button" class="ev-chip ev-fchip" aria-pressed="true" data-f="all">%s<span class="ev-n">%d</span></button>'
            % (E(chips[0][1]), counts.get("all", 0))]
    for k, lab in chips[1:]:
        btns.append('<button type="button" class="ev-chip ev-fchip" aria-pressed="false" data-f="%s">%s<span class="ev-n">%d</span></button>'
                    % (E(k), E(lab), counts.get(k, 0)))
    return ('<div class="ev-filters ev-row at-filters" role="group" aria-label="%s" data-key="%s" hidden>%s</div>'
            '<p class="ev-sr at-count" aria-live="polite"></p>' % (E(label), E(key), "".join(btns)))


def info_block(b):
    return ('<div class="at-info" id="%s"><h3><a href="%s">%s</a></h3><p>%s</p></div>'
            % (E(b["id"]), E(b["url"]), E(b["title"]), E(b["body"])))


def section(sid, title, intro, body, alt=False):
    return ('<section class="ev-sec at-sec%s" id="%s" aria-labelledby="%s-h"><div class="ev-wrap">'
            '<h2 class="section-title" id="%s-h">%s</h2>%s%s<p class="ev-nomatch" hidden></p></div></section>'
            % (" at-alt" if alt else "", sid, sid, sid, E(title), ('<p class="ev-sub">%s</p>' % E(intro)) if intro else "", body))


def town_feed(ec, data, today, civic):
    stamp = ec.latest_checked_date(data).strftime("%Y%m%dT000000Z")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Wolfeboro Events//%s town meetings feed//EN" % DOMAIN,
             "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
             "X-WR-CALNAME:Wolfeboro Town Meetings", "NAME:Wolfeboro Town Meetings",
             "X-WR-CALDESC:" + ec.ics_escape("Wolfeboro town board and committee meetings, hearings and voting days"),
             "X-WR-TIMEZONE:" + TZNAME, "SOURCE;VALUE=URI:" + FEED_URL,
             "REFRESH-INTERVAL;VALUE=DURATION:PT12H", "X-PUBLISHED-TTL:PT12H"]
    lines += ec.vtimezone(TZNAME)
    site = {"state": data.get("state", "NH")}
    ids = []
    for ev in sorted(civic, key=lambda x: (str(x["start"]), x.get("start_time") or "", x["id"])):
        if ev.get("status", "confirmed") != "confirmed":
            continue
        rows = [r for r in ec.cal_entries(ev, today) if r[1] >= today]
        if not rows:
            continue
        ids.append(ev["id"])
        desc = []
        if ev.get("time"):
            desc.append("Time: " + ev["time"])
        desc.append("Agenda and details: " + ev["url"])
        if ev.get("youtube_live_url"):
            desc.append("Watch live on WACM: " + ev["youtube_live_url"])
        if ev.get("verified_on"):
            desc.append("Date checked %s. Check the town's page before you go." % ev["verified_on"])
        desc.append("All Wolfeboro town meetings: " + PAGE_URL)
        where = ec.location_text(ev, site)
        for s, e, st, et, suf in rows:
            if e > s:
                st = et = None
            lines += ["BEGIN:VEVENT", "UID:%s%s@%s" % (ev["id"], "-" + suf if suf else "", DOMAIN), "DTSTAMP:" + stamp]
            if st:
                lines.append("DTSTART;TZID=%s:%s" % (TZNAME, dt.datetime.combine(s, st).strftime("%Y%m%dT%H%M%S")))
                if et:
                    lines.append("DTEND;TZID=%s:%s" % (TZNAME, dt.datetime.combine(s, et).strftime("%Y%m%dT%H%M%S")))
            else:
                lines.append("DTSTART;VALUE=DATE:" + s.strftime("%Y%m%d"))
                lines.append("DTEND;VALUE=DATE:" + (e + dt.timedelta(days=1)).strftime("%Y%m%d"))
            lines.append("SUMMARY:" + ec.ics_escape(ec.clean_title(ev["title"])))
            if where:
                lines.append("LOCATION:" + ec.ics_escape(where))
            lines += ["DESCRIPTION:" + ec.ics_escape("\n".join(desc)), "URL:" + ev["url"], "STATUS:CONFIRMED",
                      "TRANSP:OPAQUE" if st else "TRANSP:TRANSPARENT", "END:VEVENT"]
    lines.append("END:VCALENDAR")
    text = "\r\n".join(ec.fold(x) for x in lines) + "\r\n"
    for d in DASHES:
        text = text.replace(d, ", ")
    return text, ids


PAST_BOARD_CHIPS = [
    ("select-board", "Select Board", ("select-board",)),
    ("planning-zoning", "Planning and Zoning", ("planning-board", "zba")),
    ("budget", "Budget Committee", ("budget-committee",)),
    ("school-board", "School Board", ("gwrsd",)),
    ("police", "Police Commission", ("police-commission",)),
]
PAST_NAMES = dict(BOARD_NAMES, **{"cip-committee": "CIP Committee", "town-deliberative": "Town",
                                  "economic-development": "Economic Development Committee", "zba": "Zoning Board",
                                  "gwrsd": "School Board", "wolfeboro-waters": "Wolfeboro Waters Committee",
                                  "trustees-of-trust-funds": "Trustees of the Trust Funds"})
URL_HOSTS = ("https://www.youtube.com/watch?v=", "https://www.wolfeboronh.us/", "https://wolfeboropubliclibrary.org/",
             "https://resources.finalsite.net/", "https://www.gwrsd.org/")


def meeting_type(text, sub_type=None):
    """Merge-key meeting type from a title (events.json title, WACM title or agenda title)."""
    t = (text or "").lower()
    if sub_type:
        return sub_type
    for key, words in (("deliberative", ("deliberative",)), ("hearing", ("hearing",)),
                       ("dredge-fill", ("dredge",)), ("subcommittee", ("branch out", "sub committee", "subcommittee")),
                       ("finance-committee", ("finance committee",)), ("budget-review", ("budget review",)),
                       ("work-session", ("work session",)), ("joint", (" joint", " and heritage", " and select board")),
                       ("special", ("special",))):
        if any(w in t for w in words):
            return key
    return "regular"


def past_title(board, mtype, raw=""):
    """Plain meeting name, not the YouTube title."""
    name = PAST_NAMES.get(board, "Town")
    low = (raw or "").lower()
    if board == "town-deliberative" or (board == "town" and mtype == "deliberative"):
        return "Town Deliberative Session"
    if board == "gwrsd":
        return {"deliberative": "School District Deliberative Session", "finance-committee": "School District finance committee meeting"}.get(mtype, "School Board meeting")
    if mtype == "subcommittee":
        return "Branch Out Wolfeboro subcommittee meeting" if "branch out" in low else name + " subcommittee meeting"
    if mtype == "joint":
        if "heritage" in low and board == "planning-board":
            return "Planning Board and Heritage Commission meeting"
        if "police" in low:
            return "Police Commission and Select Board joint meeting"
        return name + " joint meeting"
    if mtype == "work-session" and "libby" in low:
        return "Select Board and Libby Trustees work session"
    return name + {"regular": " meeting", "special": " special meeting", "work-session": " work session",
                   "hearing": " public hearing", "budget-review": " budget review meeting", "dredge-fill": " dredge and fill meeting",
                   "deliberative": " deliberative session", "finance-committee": " finance committee meeting"}[mtype]


def split_meetings(ec, civic_all, today, now=None):
    """Split confirmed civic entries by build time: (upcoming, past). Past means every date is
    before today, or the meeting is today and its start time has passed (see started())."""
    now = now or dt.datetime.combine(today, dt.time(0, 0))
    upcoming, past = [], []
    for e in civic_all:
        if e.get("status", "confirmed") != "confirmed":
            continue
        (upcoming if dates_ahead(ec, e, today) and not started(e, now) else past).append(e)
    return upcoming, past


def past_cutoff(today):
    """First day of the same month a year back (Dec 2026 builds go back to Dec 1, 2025)."""
    return dt.date(today.year - 1, today.month, 1)


def past_cards(ec, past_events, pm, today, now=None):
    """Merge past events.json civic entries with the archive into one record per meeting.

    Key: board + date + meeting type. An events.json entry with no exact key match merges with
    the only archive row for that board and date, if there is exactly one, so a title wording
    difference never makes two cards. Returns (records, stats).
    """
    cutoff = past_cutoff(today)
    now = now or dt.datetime.combine(today, dt.time(0, 0))
    rows = []
    for a in pm.get("archive", []):
        mt = meeting_type(a.get("title"), a.get("sub_type"))
        rows.append({"board": a["board"], "date": a["date"], "type": mt, "title": past_title(a["board"], mt, a.get("title")),
                     "recording_url": a.get("recording_url"), "agenda_url": a.get("agenda_url"), "minutes_url": a.get("minutes_url"),
                     "from": "archive", "time": a.get("time"), "start_time": a.get("start_time"), "venue": a.get("venue")})
    for a in pm.get("agenda_only", []):
        mt = meeting_type(a.get("agenda_title"))
        rows.append({"board": a["board"], "date": a["date"], "type": mt, "title": past_title(a["board"], mt, a.get("agenda_title")),
                     "recording_url": None, "agenda_url": a.get("agenda_url"), "minutes_url": a.get("minutes_url"), "from": "agenda",
                     "time": a.get("time"), "start_time": a.get("start_time"), "venue": a.get("venue")})
    def is_past(r):
        if r["date"] < today.isoformat():
            return True
        return r["date"] == today.isoformat() and bool(r.get("start_time")) and r["start_time"] <= now.strftime("%H:%M")
    rows = [r for r in rows if cutoff.isoformat() <= r["date"] and is_past(r)]
    merged = 0
    for e in past_events:
        last = max([o[0] for o in ec.occurrences(e)] or [dt.date.fromisoformat(str(e["end"]))])
        if last < cutoff:
            continue
        b, d, mt = e["board"], last.isoformat(), meeting_type(e["title"])
        hit = [r for r in rows if (r["board"], r["date"], r["type"]) == (b, d, mt) and not r.get("event")]
        if not hit:
            same = [r for r in rows if (r["board"], r["date"]) == (b, d) and not r.get("event")]
            hit = same if len(same) == 1 else []
        rec = {"youtube_live_url": e.get("youtube_live_url"), "url": e["url"], "time": e.get("time"), "start_time": e.get("start_time"),
               "venue": e.get("venue"), "id": e["id"], "highlights_url": e.get("highlights_url")}
        if hit:
            r = hit[0]
            merged += 1
            r["event"] = rec
            for f in ("time", "venue"):
                if rec.get(f):
                    r[f] = rec[f]
            # Keep the live stream's video id as the recording link.
            if rec["youtube_live_url"]:
                r["recording_url"] = rec["youtube_live_url"]
            if not r.get("agenda_url") and "AgendaCenter" in rec["url"]:
                r["agenda_url"] = rec["url"]
        else:
            rows.append({"board": b, "date": d, "type": mt, "title": past_title(b, mt, e["title"]) if b != "town" else ec.clean_title(e["title"]),
                         "recording_url": rec["youtube_live_url"], "agenda_url": rec["url"] if "AgendaCenter" in rec["url"] else None,
                         "minutes_url": None, "official_url": None if "AgendaCenter" in rec["url"] else rec["url"], "from": "events", "event": rec})
    for r in rows:
        if r["board"] == "gwrsd":   # GWRSD cards: recording only
            r["agenda_url"] = r["minutes_url"] = None
        if r["minutes_url"] and not r["agenda_url"]:
            pass
    rows = [r for r in rows if r.get("recording_url") or r.get("agenda_url") or r.get("minutes_url") or r.get("official_url")]
    rows.sort(key=lambda r: (r["date"], (r.get("event") or {}).get("start_time") or "", r["title"]), reverse=True)
    return rows, {"merged": merged}


def past_key(r):
    return (r["board"], r["date"], r["type"])


def past_meetings_html(ec, rows, pm, now=None):
    chip_of = {b: k for k, _l, bs in PAST_BOARD_CHIPS for b in bs}
    counts = {"all": len(rows)}
    lis, cur, out = [], None, []
    for r in rows:
        d = dt.date.fromisoformat(r["date"])
        chip = chip_of.get(r["board"], "other")
        counts[chip] = counts.get(chip, 0) + 1
        ev = r.get("event") or {}
        tm, vn = ev.get("time") or r.get("time"), ev.get("venue") or r.get("venue")
        bits = [x for x in ((E(tm) if tm else ""), E(vn or "")) if x]
        links = []
        if r.get("recording_url"):
            links.append('<a href="%s" target="_blank" rel="noopener">Watch the recording<span class="ev-sr">: %s, %s (opens in a new tab)</span></a>'
                         % (E(r["recording_url"]), E(r["title"]), ec.mon_d(d)))
        if r.get("agenda_url"):
            links.append('<a href="%s">Agenda<span class="ev-sr">: %s, %s</span></a>' % (E(r["agenda_url"]), E(r["title"]), ec.mon_d(d)))
        if r.get("minutes_url"):
            links.append('<a href="%s">Minutes<span class="ev-sr">: %s, %s</span></a>' % (E(r["minutes_url"]), E(r["title"]), ec.mon_d(d)))
        if ev.get("highlights_url"):
            links.append('<a href="%s">Highlights<span class="ev-sr">: %s, %s</span></a>' % (E(ev["highlights_url"]), E(r["title"]), ec.mon_d(d)))
        ym = (d.year, d.month)
        if ym != cur:
            if cur:
                out.append("</ul></div>")
            out.append('<div class="at-month"><h3 class="ev-month-h">%s %d</h3><ul class="ev-list">' % (ec.MONTHS[d.month - 1], d.year))
            cur = ym
        has_rec = ' data-has-recording="1"' if r.get("recording_url") else ""
        out.append('<li class="ev k-civic ev-past" data-key="%s" data-chips="%s"%s><div class="ev-date"><time datetime="%s"><span class="ev-mo">%s</span>'
                   '<span class="ev-d">%d</span><span class="ev-wd">%s</span></time></div><div class="ev-body"><h4>%s</h4>%s'
                   '<div class="ev-tags"><span class="ev-cat">Town and civic</span></div>%s</div></li>'
                   % (E("|".join(past_key(r))), chip, has_rec, d.isoformat(), ec.ABBR[d.month - 1], d.day, ec.WD[d.weekday()], (('<a href="%s">%s</a>' % (E(r["official_url"]), E(r["title"]))) if r.get("official_url") else E(r["title"])),
                      ('<p class="ev-meta">%s</p>' % " · ".join(bits)) if bits else "", ('<p class="ev-watch">%s</p>' % "".join(links)) if links else ""))
    if cur:
        out.append("</ul></div>")
    rec_count = sum(1 for r in rows if r.get("recording_url"))
    rec_bar = ('<div class="ev-filters ev-row at-rec-filter" role="group" aria-label="Filter past meetings by recording" hidden>'
               '<button type="button" class="ev-chip ev-fchip at-rec-toggle" aria-pressed="false" data-rec-toggle="1">Has recording<span class="ev-n">%d</span></button>'
               '</div>' % rec_count)
    body = (chip_bar("past", "Show past meetings by board", [("all", "All boards")] + [(k, l) for k, l, _b in PAST_BOARD_CHIPS] + [("other", "Other boards")], counts)
            + rec_bar
            + ("".join(out) if rows else '<p class="ev-empty">No past meetings to show yet.</p>')
            + '<p class="at-feed">Older meetings are on <a href="%s" target="_blank" rel="noopener">WACM&#x27;s YouTube channel<span class="ev-sr"> (opens in a new tab)</span></a>.</p>'
            % E(pm.get("channel", "https://www.youtube.com/@WACM-Wolfeboro")))
    body = ('<div hidden data-built-at="%s"></div>' % now.strftime("%Y-%m-%dT%H:%M")) + body if now else body
    return section("past-meetings", "Past meetings",
                   "Missed one? WACM records most town meetings. Recordings, agendas and minutes for the last 12 months are here. Older ones are on WACM's YouTube channel.",
                   body), counts


HL_TOPICS = [
    ("demolition-review", "Demolition review ordinance", lambda t: t.startswith("Proposed demolition review")),
    ("short-term-rentals", "Short-term rentals", lambda t: t.startswith("Short-term rental")),
    ("minutes", "Meeting minutes", lambda t: t.startswith("Meeting minutes")),
]
# Display wording reviewed by Copy Humanizer (Dec 16, 2026); "Whitten Neck" follows the Dec 15 agenda spelling.
HL_TITLES = {
    6: "Question about the immediate neighborhood impact criterion",
    10: "Board discusses AI-transcribed November 10 minutes",
}
HL_SUMMARIES = {
    1: "Resident Scott Isabelle speaks against the proposed demolition review ordinance, saying it is overly broad. He says it would cover almost everything built before 1976, which he puts at about a third of residential properties.",
    2: "A board member asks whether the proposed demolition review committee would have regulatory authority. The Select Board would appoint the committee, and it would include Heritage Commission members. The board member notes that a 2016 warrant article said the Heritage Commission has no regulatory authority.",
    3: "The board talks about when to revise the ordinance. It proposes a joint meeting with the Heritage Commission on January 5, if that date works, and a public hearing on January 19. Board members' notes will go to the Heritage Commission.",
    4: "Resident Peter Schneider tells the board that the Whitten Neck Farms Homeowners Association voted unanimously at its annual meeting to tell the board it opposes the short-term rental application for 108 Whitten Neck Rd.",
    5: "Resident Lori Porter says short-term rentals are appearing across neighborhoods and asks whether Wolfeboro has decided on a cap.",
    6: "A resident asks which neighborhood the immediate neighborhood impact criterion was meant to protect, citing opposition from associations representing about 150 houses. A board member replies that it protects all neighborhoods, but neighbors don't vote on how a property is used in zoning matters.",
    7: "A board member asks whether to raise a minimum stay with the applicant. An audience member asks how that would be fair to earlier applicants. The chair says the public hearing is done and the time to speak is over.",
    9: "After a motion to approve the short-term rental application, the motion is amended to require code enforcement officer and fire safety approvals, and the chair calls for the vote. The vote is in the recording, and the minutes will confirm the result once they're posted.",
    10: "Reviewing the November 10 minutes, board members say parts don't make sense, and one says they're not in favor of AI transcription. The board moves to table those minutes to the next meeting.",
}
HL_SPEAKERS = {
    1: "Resident",
    4: "Peter Schneider, resident",
    5: "Lori Porter, resident of Whitten Neck",
    2: "Planning Board members; names not stated",
    3: "Planning Board members; names not stated",
    9: "Planning Board members and Planning Board chair; names not stated",
    10: "Planning Board members; names not stated",
}


def hl_time(sec):
    sec = int(sec)
    h, m, s = sec // 3600, (sec % 3600) // 60, sec % 60
    return "%d:%02d:%02d" % (h, m, s) if h else "%d:%02d" % (m, s)


def highlights_html(hl, agenda, heading="Meeting and public hearings", sub=None, topics=None, pb_wording=True, minutes=None, timing_note=None):
    vid = hl["video_id"]
    full = "https://www.youtube.com/watch?v=" + vid
    topics = topics or HL_TOPICS
    sub = sub or "Tuesday, December 15, 2026, 7 p.m., Wolfeboro Town Hall. Short clips from the WACM recording, grouped by topic."
    top = ['<section class="ev-sec at-sec hl-top" id="highlights" aria-labelledby="highlights-h"><div class="ev-wrap">',
           '<h2 class="section-title" id="highlights-h">%s</h2>' % E(heading),
           '<p class="ev-sub">%s</p>' % E(sub),
           '<p class="hl-links"><a class="at-btn" href="%s" target="_blank" rel="noopener">Watch the full recording<span class="ev-sr"> (opens in a new tab)</span></a>' % E(full)]
    if agenda:
        top.append('<a class="at-btn" href="%s">Agenda</a>' % E(agenda))
    if minutes:
        top.append('<a class="at-btn" href="%s">Minutes</a>' % E(minutes))
    top.append('</p><p class="hl-note">%s</p>' % E(timing_note or "Clip times can be off by a few seconds."))
    groups = {k: [] for k, _l, _f in topics}
    for c in hl["clips"]:
        for k, _l, f in topics:
            if f(c["topic"]):
                groups[k].append(c)
                break
        else:
            raise ValueError("highlight clip %s has no topic group: %s" % (c["number"], c["topic"]))
    chips = "".join('<a class="ev-chip hl-chip" href="#%s">%s<span class="ev-n">%d</span></a>' % (k, E(l), len(groups[k]))
                    for k, l, _f in topics if groups[k])
    top.append('<nav class="hl-topics" aria-label="Jump to a topic">%s</nav></div></section>' % chips)
    out = ["".join(top)]
    thumb = "https://i.ytimg.com/vi/%s/hqdefault.jpg" % vid
    for k, label, _f in topics:
        if not groups[k]:
            continue
        cards = []
        for c in groups[k]:
            n, st, en = c["number"], int(c["start_seconds"]), int(c["end_seconds"])
            title = HL_TITLES.get(n, c["title"]) if pb_wording else c["title"]
            summary = HL_SUMMARIES.get(n, c["summary"]) if pb_wording else c["summary"]
            speaker = HL_SPEAKERS.get(n, c["speaker"]) if pb_wording else c["speaker"]
            t = hl_time(st)
            embed = "https://www.youtube-nocookie.com/embed/%s?start=%d&amp;end=%d&amp;autoplay=1" % (vid, st, en)
            cards.append(
                '<li class="hl-card" data-clip="%d"><div class="hl-player">'
                '<button type="button" class="hl-play" data-embed="%s" aria-label="Play clip %d: %s, from %s in the recording">'
                '<img src="%s" alt="" loading="lazy" width="480" height="360" decoding="async">'
                '<span class="hl-play-icon" aria-hidden="true"></span><span class="hl-stamp" aria-hidden="true">%s</span></button></div>'
                '<div class="hl-body"><h4>%s</h4><p class="hl-sum">%s</p>'
                '<p class="hl-meta"><span class="hl-speaker">Speaker: %s</span>'
                '<a class="hl-time" href="%s&amp;t=%d" target="_blank" rel="noopener">%s in the full recording<span class="ev-sr"> (opens in a new tab)</span></a></p>'
                '</div></li>'
                % (n, embed, n, E(title), t, thumb, t, E(title), E(summary), E(speaker), E(full), st, t))
        out.append('<section class="ev-sec at-sec hl-topic" id="%s" aria-labelledby="%s-h"><div class="ev-wrap">'
                   '<h2 class="section-title" id="%s-h">%s</h2><ol class="hl-list">%s</ol></div></section>'
                   % (k, k, k, E(label), "".join(cards)))
    out.append('<div class="ev-wrap at-xlink"><p class="hl-note">Clips play from WACM\'s recording on YouTube. '
               '<a href="%s" target="_blank" rel="noopener">Watch the full recording<span class="ev-sr"> (opens in a new tab)</span></a>.</p></div>' % E(full))
    out.append('<script defer src="/assets/events/highlights.js"></script>')
    return "\n".join(out)


def build(cfg, today, stamp, ec=None):
    ec = ec or _load_ec()
    data, site = ec.load(cfg)
    at = json.loads((ROOT / "data" / "around-town.json").read_text(encoding="utf-8"))
    cats = set(cfg.get("around_town_categories") or ())
    c = Ctx()
    c.ec, c.today, c.base, c.cfg, c.site, c.stamp = ec, today, cfg["base_path"], cfg, site, stamp
    c.cal_dir = (ROOT / cfg["out"]).parent / "cal"
    c.cal_dir.mkdir(parents=True, exist_ok=True)
    tz = ec.tzinfo(site["timezone"])

    entries = [e for e in data.get("events", []) if e["category"] in cats]
    # Confirmed dates only: tentative and canceled entries stay in the data but are left off this page.
    now = build_now(today)
    upcoming = [e for e in entries if dates_ahead(ec, e, today) and e.get("status", "confirmed") == "confirmed"
                and not (e["category"] == "civic" and started(e, now))]
    by = lambda cat: [e for e in upcoming if e["category"] == cat]
    civic, classes, library, rec = by("civic"), by("classes"), by("library"), by("rec")
    _up, past_civic = split_meetings(ec, [e for e in entries if e["category"] == "civic"], today, now)
    pm_path = ROOT / "data" / "past-meetings.json"
    pm = json.loads(pm_path.read_text(encoding="utf-8")) if pm_path.is_file() else {}
    past_rows, past_stats = past_cards(ec, past_civic, pm, today, now)
    keys = [past_key(r) for r in past_rows]
    dup = sorted({k for k in keys if keys.count(k) > 1})
    if dup:
        raise ec.DataError("two past meeting cards share board, date and type: %s" % dup)
    for r in past_rows:
        for f in ("recording_url", "agenda_url", "minutes_url", "official_url"):
            if r.get(f) and not r[f].startswith(URL_HOSTS):
                raise ec.DataError("past meeting %s %s: unexpected %s %s" % (r["board"], r["date"], f, r[f]))
    past_html, past_counts = past_meetings_html(ec, past_rows, pm, now)

    # ----- Town meetings -----
    board_chips = at["board_chips"]
    board_to_chip = {b: ch["key"] for ch in board_chips for b in ch["boards"]}
    known = set(board_to_chip) | {"town"}
    counts = {"all": 0}
    items = []
    for ev in civic:
        b = ev.get("board")
        if b not in known:
            raise ec.DataError("civic entry %s: board %r has no chip in data/around-town.json" % (ev["id"], b))
        chips = [board_to_chip[b]] if b in board_to_chip else []
        tags = ['<span class="ev-cat">%s</span>' % E(BOARD_NAMES.get(b, "Town"))]
        if ev.get("major"):
            tags.append('<span class="ev-annualtag">%s</span>' % ("Hearing" if "hearing" in ev["id"] else "Town vote"))
        counts["all"] += 1
        for k in chips:
            counts[k] = counts.get(k, 0) + 1
        items.append(card(c, ev, chips, tags, show_summary=False))
    meet_body = (chip_bar("board", "Show meetings by board", [("all", "All boards")] + [(ch["key"], ch["label"]) for ch in board_chips], counts)
                 + month_lists(ec, items, "No town meetings are posted for the next few weeks yet.")
                 + '<p class="at-feed">Add every town meeting to your calendar: <a href="/town-meetings.ics">town meetings calendar feed (.ics)</a>.</p>')
    meet_counts = counts

    # ----- Classes -----
    counts = {"all": 0}
    items = []
    for ev in classes:
        aud = ev.get("audience")
        if aud not in AUD:
            raise ec.DataError("class %s: audience must be adults, kids or all-ages" % ev["id"])
        counts["all"] += 1
        for k in AUD[aud]:
            counts[k] = counts.get(k, 0) + 1
        tags = ['<span class="ev-cat">%s</span>' % E(AUD_LABEL[aud])]
        items.append(card(c, ev, list(AUD[aud]), tags))
    class_body = (chip_bar("ages", "Show classes by age", [("all", "All classes"), ("adults", "Adults"), ("kids", "Kids and teens")], counts)
                  + month_lists(ec, items, "No classes are posted right now."))
    class_counts = counts

    # ----- Rec and sports, Library -----
    blocks = at["info_blocks"]
    sec_blocks = lambda s: "".join(info_block(b) for b in blocks if b["section"] == s)
    rec_items = [card(c, ev, [ev.get("audience") or ""], ['<span class="ev-cat">Rec and sports</span>']) for ev in rec]
    rec_body = '<div class="at-infos">%s</div>' % sec_blocks("rec") + '<h3 class="at-h3">Races at Abenaki</h3>' + month_lists(ec, rec_items, "No races posted right now.")
    lib_items = [card(c, ev, [ev.get("audience") or ""], ['<span class="ev-cat">%s</span>' % ("Kids" if ev.get("audience") == "kids" else "Library")]) for ev in library]
    lib_body = month_lists(ec, lib_items, "No library programs posted right now.") + '<div class="at-infos">%s</div>' % sec_blocks("library")

    # ----- Useful links -----
    ul = "".join('<li><a href="%s">%s</a></li>' % (E(l["url"]), E(l["label"])) for l in at["useful_links"])
    useful_body = '<ul class="at-links">%s</ul><div class="at-infos">%s</div>' % (ul, sec_blocks("useful"))

    # ----- This week -----
    week_end = today + dt.timedelta(days=6)
    wk = []
    for ev in upcoming:
        for d, st, et in dates_ahead(ec, ev, today):
            if d > week_end:
                continue
            if d < today:
                continue
            ttext = ev.get("time") if not ev.get("occurrences") else (st.strftime("%-I:%M %p").replace(":00", "").replace("AM", "a.m.").replace("PM", "p.m.") if st else "")
            place = ev.get("venue") or ""
            bits = [E(t) for t in (ttext, place) if t]
            wk.append(((d, st or dt.time(0, 0), ev["title"]),
                       '<li data-end="%s"><time datetime="%s">%s %s</time> <a href="%s">%s</a>%s</li>'
                       % (d.isoformat(), d.isoformat(), ec.WD[d.weekday()], ec.mon_d(d), E(ev["url"]), E(ec.clean_title(ev["title"])),
                          (' <span class="ev-status ev-soldout">Sold Out</span>' if ev.get("sold_out") is True else "")
                          + ((" · " + " · ".join(bits)) if bits else ""))))
    wk.sort(key=lambda x: x[0])
    week_body = ('<ul class="at-week">%s</ul>' % "".join(h for _, h in wk)) if wk else '<p class="ev-empty">Nothing on the list for the next 7 days.</p>'

    # ----- JSON-LD: classes, library and rec only -----
    ld = []
    for ev in classes + library + rec:
        for d, st, et in dates_ahead(ec, ev, today)[:12]:
            e_end = d if ev.get("occurrences") else dt.date.fromisoformat(str(ev["end"]))
            item = {"@context": "https://schema.org", "@type": "Event", "name": ec.clean_title(ev["title"]),
                    "description": ec.plain(ev["summary"]),
                    "startDate": ec.iso_local(d, st, tz) if st else d.isoformat(),
                    "endDate": ec.iso_local(e_end, et, tz) if (st and et) else e_end.isoformat(),
                    "eventStatus": "https://schema.org/EventScheduled",
                    "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode",
                    "location": {"@type": "Place", "name": ec.place_name(ev.get("venue"), ev["town"]),
                                 "address": {"@type": "PostalAddress", "addressLocality": ev["town"],
                                             "addressRegion": site["state"], "addressCountry": "US"}},
                    "url": ev["url"]}
            if ev.get("organizer"):
                item["organizer"] = {"@type": "Organization", "name": ev["organizer"]}
            ld.append(item)

    checked = ec.latest_checked_date({"last_checked": at["verified_on"], "events": entries})
    updated = "Updated %s %d. Dates checked against each organizer's page on %s." % (ec.MONTHS[checked.month - 1], checked.year, ec.mon_d(checked))
    tpl = (ROOT / "scripts" / "around_town_template.html").read_text(encoding="utf-8")
    site_url = "https://" + DOMAIN

    def render(title, desc, path, h1, crumb, toc, body, ld_items):
        out = (tpl.replace("{{TITLE}}", E(title))
                  .replace("{{DESCRIPTION}}", E(desc))
                  .replace("{{CANONICAL}}", site_url + path)
                  .replace("{{H1}}", E(h1))
                  .replace("{{CRUMB}}", crumb)
                  .replace("{{TOC}}", toc)
                  .replace("{{UPDATED}}", E(updated))
                  .replace("{{AROUND_TOWN}}", body)
                  .replace("{{JSONLD}}", json.dumps(ld_items, ensure_ascii=False, indent=1).replace("</", "<\\/")))
        if "{{" in out:
            raise ec.DataError("around town template still has an unfilled {{placeholder}}")
        for dch in DASHES:
            if dch in out:
                raise ec.DataError("an em or en dash slipped into an Around Town page; please reword the data")
        visible_text = re.sub(r"<[^>]+>", " ", re.sub(r"<script.*?</script>", " ", out, flags=re.S))
        for pat in BANNED:
            if pat.search(html.unescape(visible_text)):
                raise ec.DataError("banned wording on an Around Town page: %s" % pat.pattern)
        dest = ROOT / path.strip("/") / "index.html"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(out, encoding="utf-8")

    built_marker = '<div hidden data-built-at="%s"></div>' % now.strftime("%Y-%m-%dT%H:%M")
    meet_sec = section("town-meetings", "Town meetings", "Every Wolfeboro board and committee meeting we know of, with the agenda link. WACM streams many of them live.", meet_body, True)
    cls_sec = section("classes", "Classes", "Hands-on classes at Makers Mill, for adults and for kids and teens.", class_body, True)
    rec_sec = section("rec", "Rec and sports", "Skiing, skating and rec programs around town.", rec_body)
    lib_sec = section("library", "Library and programs", "Talks, storytimes and book clubs at Wolfeboro Public Library.", lib_body, True)
    links_sec = section("town-links", "Useful town links", "", useful_body)
    week_sec = section("this-week", "This week", "The next 7 days of meetings, classes and programs.", week_body)

    def first_date(evs):
        ds = [d for ev in evs for d, _s, _e in dates_ahead(ec, ev, today) if d >= today]
        return min(ds) if ds else None

    def plural(n, one, many):
        return "%d %s" % (n, one if n == 1 else many)

    def tile_meta(evs, one, many, empty):
        fd = first_date(evs)
        if not evs or not fd:
            return empty
        return "%s, next on %s %s" % (plural(len(evs), one, many), ec.WD[fd.weekday()], ec.mon_d(fd))

    tiles = [
        ("meetings", "Town Meetings", "Upcoming board and committee meetings, with agenda and WACM links.",
         tile_meta(civic, "meeting", "meetings", "No town meetings are posted yet.")),
        ("past-meetings", "Past Meetings", "Recordings, agendas and minutes for the last 12 months.",
         plural(len(past_rows), "past meeting", "past meetings")),
        ("classes", "Classes", "Makers Mill classes for adults and for kids and teens.",
         tile_meta(classes, "class", "classes", "No classes are posted right now.")),
        ("library", "Library", "Library programs, weekly groups and library hours.",
         tile_meta(library, "program", "programs", "Programs and hours at Wolfeboro Public Library.")),
        ("rec", "Rec and Town Info", "Skating, skiing, leagues, Parks and Rec, plus useful town links.",
         "Rec and sports info, hours and town links"),
    ]
    tiles_html = ('<section class="ev-sec at-sec at-hub" id="around-town-pages" aria-labelledby="around-town-pages-h"><div class="ev-wrap">'
                  '<h2 class="section-title" id="around-town-pages-h">Around Town pages</h2><ul class="at-tiles">%s</ul></div></section>'
                  % "".join('<li class="at-tile"><a class="at-tile-link" href="/around-town/%s/"><span class="at-tile-title">%s</span>'
                            '<span class="at-tile-line">%s</span><span class="at-tile-meta">%s</span></a></li>'
                            % (slug, E(t), E(line), E(meta)) for slug, t, line, meta in tiles))
    hub_toc = ('<nav class="at-subnav" aria-label="Around Town pages"><a href="#this-week">This week</a>%s</nav>'
               % "".join('<a href="/around-town/%s/">%s</a>' % (slug, E(t)) for slug, t, _l, _m in tiles))
    redirect_map = {"#town-meetings": "/around-town/meetings/", "#past-meetings": "/around-town/past-meetings/",
                    "#classes": "/around-town/classes/", "#library": "/around-town/library/", "#rec": "/around-town/rec/",
                    "#town-links": "/around-town/rec/#town-links", "#rec-and-sports": "/around-town/rec/",
                    "#library-and-programs": "/around-town/library/", "#useful-town-links": "/around-town/rec/#town-links"}
    redirect = ('<script>(function(){var m=%s,h=location.hash;if(m[h])location.replace(m[h]+location.search)})();</script>'
                % json.dumps(redirect_map))
    hub_body = built_marker + "\n".join([week_sec, tiles_html]) + "\n" + redirect
    render("Around Town in Wolfeboro: Town Meetings, Classes and Programs",
           "Wolfeboro town board meetings, Makers Mill classes for adults and kids, library programs, rec and sports info, meeting recordings and town links.",
           "/around-town/", "Around Town", "", hub_toc, hub_body, [])

    pages = [
        ("meetings", "Town Meetings", "Town Meetings in Wolfeboro: Upcoming Board and Committee Meetings",
         "Upcoming Wolfeboro town board and committee meetings, with agendas, WACM live links and a town meetings calendar feed.",
         meet_sec + '\n<div class="ev-wrap at-xlink"><a class="at-btn" href="/around-town/past-meetings/">Past meetings: recordings, agendas and minutes</a></div>'),
        ("past-meetings", "Past Meetings", "Past Town Meetings in Wolfeboro: Recordings, Agendas and Minutes",
         "Recordings, agendas and minutes from Wolfeboro town board meetings over the last 12 months, filterable by board.",
         past_html + '\n<div class="ev-wrap at-xlink"><a class="at-btn" href="/around-town/meetings/">Upcoming town meetings</a></div>'),
        ("classes", "Classes", "Classes in Wolfeboro: Makers Mill Classes for Adults and Kids",
         "Hands-on classes at Makers Mill in Wolfeboro, for adults and for kids and teens.", cls_sec),
        ("library", "Library", "Wolfeboro Public Library: Programs, Weekly Groups and Hours",
         "Talks, storytimes and book clubs at Wolfeboro Public Library, plus weekly groups and library hours.", lib_sec),
        ("rec", "Rec and Town Info", "Rec, Sports and Town Info in Wolfeboro",
         "Skating, skiing, leagues and Parks and Rec programs in Wolfeboro, plus senior programs, transfer station hours and town links.",
         rec_sec + "\n" + links_sec),
    ]
    names = lambda evs: {ec.clean_title(e["title"]) for e in evs}
    ld_for = {"classes": [x for x in ld if x["name"] in names(classes)],
              "library": [x for x in ld if x["name"] in names(library)],
              "rec": [x for x in ld if x["name"] in names(rec)]}
    for slug, label, title, desc, body in pages:
        crumb = ('    <nav class="at-crumb" aria-label="Breadcrumb"><a href="/around-town/">Around Town</a>'
                 '<span aria-hidden="true"> / </span><span aria-current="page">%s</span></nav>\n' % E(label))
        others = [(s2, l2) for s2, l2, _t, _d, _b in pages if s2 != slug]
        subnav = ('<nav class="at-subnav" aria-label="Other Around Town pages"><a class="at-back" href="/around-town/">Back to Around Town</a>%s</nav>'
                  % "".join('<a href="/around-town/%s/">%s</a>' % (s2, E(l2)) for s2, l2 in others))
        render(title, desc, "/around-town/%s/" % slug, label, crumb, subnav, built_marker + body, ld_for.get(slug, []))
    print("around town: wrote hub and %d subpages" % len(pages))

    # Highlights pages: one data file per meeting, data/highlights-<slug>.json. The Planning Board Dec 15 page
    # keeps its built-in wording and topic groups; any other file carries a "page" block (slug, title, description,
    # h1, heading, sub, agenda_url, topics as [{key, label, prefixes}]). Every highlights page is unlisted.
    for hl_path in sorted((ROOT / "data").glob("highlights-*.json")):
        slug = hl_path.stem[len("highlights-"):]
        hl = json.loads(hl_path.read_text(encoding="utf-8"))
        if slug == "planning-board-2026-12-15":
            pb = next((e for e in data["events"] if e["id"] == "planning-board-hearing-wolfeboro-2026-12-15"), None)
            agenda = pb["url"] if pb else None
            body = highlights_html(hl, agenda, minutes=hl.get("minutes_url"))
            title = "Wolfeboro Planning Board Highlights, Dec 15, 2026"
            desc = "Short clips from the Dec 15, 2026 Wolfeboro Planning Board meeting and public hearings, grouped by topic, with speakers and timestamps in the full WACM recording."
            h1 = "Planning Board highlights, Dec 15"
        else:
            pg = hl["page"]
            if pg["slug"] != slug:
                raise ec.DataError("highlights file %s: page.slug is %s" % (hl_path.name, pg["slug"]))
            topics = [(t["key"], t["label"], (lambda t: (lambda s: any(s.startswith(p) for p in t["prefixes"])))(t)) for t in pg["topics"]]
            body = highlights_html(hl, pg.get("agenda_url"), pg["heading"], pg["sub"], topics, pb_wording=False, minutes=pg.get("minutes_url"), timing_note=hl.get("timing_note"))
            title, desc, h1 = pg["title"], pg["description"], pg["h1"]
        crumb = ('    <nav class="at-crumb" aria-label="Breadcrumb"><a href="/around-town/">Around Town</a>'
                 '<span aria-hidden="true"> / </span><a href="/around-town/past-meetings/">Past Meetings</a>'
                 '<span aria-hidden="true"> / </span><span aria-current="page">%s</span></nav>\n' % E(h1))
        subnav = ('<nav class="at-subnav" aria-label="Around Town pages"><a class="at-back" href="/around-town/past-meetings/">Back to Past Meetings</a>'
                  '<a href="/around-town/meetings/">Town Meetings</a></nav>')
        render(title, desc, "/around-town/past-meetings/%s/" % slug, h1, crumb, subnav,
               built_marker + body, [])
        print("around town: wrote highlights page %s (%d clips)" % (slug, len(hl["clips"])))
        # Unlisted (Andrew, Dec 16, 2026): the highlights page stays live but is hidden from search engines.
        hp = ROOT / "around-town" / "past-meetings" / slug / "index.html"
        ht = hp.read_text(encoding="utf-8")
        if 'name="robots"' not in ht:
            ht = ht.replace("</title>", '</title>\n  <meta name="robots" content="noindex, nofollow, noarchive" />', 1)
            hp.write_text(ht, encoding="utf-8")

    feed, feed_ids = town_feed(ec, data, today, [e for e in entries if e["category"] == "civic" and not started(e, now)])
    (ROOT / "town-meetings.ics").write_bytes(feed.encode("utf-8"))
    print("around town: wrote around-town/index.html (%d meetings %s, %d classes %s, %d library, %d rec, %d info blocks, %d links, %d this week)"
          % (len(civic), json.dumps(meet_counts), len(classes), json.dumps(class_counts), len(library), len(rec), len(blocks),
             len(at["useful_links"]), len(wk)))
    print("around town: %d past meeting cards %s, %d merged with events.json, %d recording, %d agenda, %d minutes links"
          % (len(past_rows), json.dumps(past_counts), past_stats["merged"], sum(1 for r in past_rows if r.get("recording_url")),
             sum(1 for r in past_rows if r.get("agenda_url")), sum(1 for r in past_rows if r.get("minutes_url"))))
    print("around town: wrote town-meetings.ics (%d meetings, %d VEVENTs)" % (len(feed_ids), feed.count("BEGIN:VEVENT")))


def main():
    ec = _load_ec()
    config = json.loads((ROOT / "scripts" / "events_component_config.json").read_text(encoding="utf-8"))
    now = dt.datetime.now(dt.timezone.utc)
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    for cfg in config:
        if not cfg.get("around_town_categories"):
            continue
        today = now.astimezone(ec.tzinfo(cfg.get("timezone", TZNAME))).date()
        if os.environ.get("EVENTS_TODAY"):
            today = dt.date.fromisoformat(os.environ["EVENTS_TODAY"])
        try:
            build(cfg, today, stamp, ec)
        except ec.DataError as err:
            sys.exit("around town build FAILED: %s" % err)


if __name__ == "__main__":
    main()
