#!/usr/bin/env python3
"""Build /around-town/ and /town-meetings.ics for wolfeboroevents.com.

Around Town holds the things people who live here look for: every town board meeting,
Makers Mill classes (adults and kids), library programs, rec and sports info, the
transfer station and senior info, recent WACM meeting recordings and town links.

Dated entries come from data/events.json (the only source of truth): every entry whose
category is in the config's around_town_categories (civic, classes, library, rec).
Undated parts (info blocks, recordings, links, board chips) come from data/around-town.json.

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


def recording_name(t):
    t = re.sub(r"^\d{1,2} [A-Z][a-z]+ \d{4} ", "", t)
    return t.replace("Wolfeboro ", "", 1)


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
    upcoming = [e for e in entries if dates_ahead(ec, e, today) and e.get("status", "confirmed") == "confirmed"]
    by = lambda cat: [e for e in upcoming if e["category"] == cat]
    civic, classes, library, rec = by("civic"), by("classes"), by("library"), by("rec")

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

    # ----- Recordings -----
    recs = sorted(at["recordings"], key=lambda r: r["meeting_date"], reverse=True)[:10]
    rl = []
    for r in recs:
        d = dt.date.fromisoformat(r["meeting_date"])
        links = ['<a href="%s" target="_blank" rel="noopener">Watch the recording<span class="ev-sr">: %s (opens in a new tab)</span></a>'
                 % (E(r["watch_url"]), E(recording_name(r["title"])))]
        if r.get("agenda_url"):
            links.append('<a href="%s">Agenda</a>' % E(r["agenda_url"]))
        if r.get("minutes_url"):
            links.append('<a href="%s">Minutes</a>' % E(r["minutes_url"]))
        rl.append('<li><time datetime="%s">%s</time> <span class="at-rec-name">%s</span><span class="at-rec-links">%s</span></li>'
                  % (d.isoformat(), ec.mon_d(d), E(recording_name(r["title"])), "".join(links)))
    rec_list = '<ul class="at-recs">%s</ul>' % "".join(rl)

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
                          (" · " + " · ".join(bits)) if bits else "")))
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

    secs = [
        section("this-week", "This week", "The next 7 days of meetings, classes and programs.", week_body),
        section("town-meetings", "Town meetings", "Every Wolfeboro board and committee meeting we know of, with the agenda link. WACM streams many of them live.", meet_body, True),
        section("classes", "Classes", "Hands-on classes at Makers Mill, for adults and for kids and teens.", class_body),
        section("rec", "Rec and sports", "Skiing, skating and rec programs around town.", rec_body, True),
        section("library", "Library and programs", "Talks, storytimes and book clubs at Wolfeboro Public Library.", lib_body),
        section("recordings", "Recent meeting recordings", "Missed a meeting? WACM records most of them. Here are the latest, with the agenda for each.", rec_list, True),
        section("town-links", "Useful town links", "", useful_body),
    ]
    checked = ec.latest_checked_date({"last_checked": at["verified_on"], "events": entries})
    updated = "Updated %s %d. Dates checked against each organizer's page on %s." % (ec.MONTHS[checked.month - 1], checked.year, ec.mon_d(checked))
    tpl = (ROOT / "scripts" / "around_town_template.html").read_text(encoding="utf-8")
    out = (tpl.replace("{{UPDATED}}", E(updated))
              .replace("{{AROUND_TOWN}}", "\n".join(secs))
              .replace("{{JSONLD}}", json.dumps(ld, ensure_ascii=False, indent=1).replace("</", "<\\/")))
    if "{{" in out:
        raise ec.DataError("around town template still has an unfilled {{placeholder}}")
    for d in DASHES:
        if d in out:
            raise ec.DataError("an em or en dash slipped into the Around Town page; please reword the data")
    visible_text = re.sub(r"<[^>]+>", " ", re.sub(r"<script.*?<\/script>", " ", out, flags=re.S))
    for pat in BANNED:
        if pat.search(html.unescape(visible_text)):
            raise ec.DataError("banned wording on the Around Town page: %s" % pat.pattern)
    dest = ROOT / "around-town" / "index.html"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(out, encoding="utf-8")
    feed, feed_ids = town_feed(ec, data, today, [e for e in entries if e["category"] == "civic"])
    (ROOT / "town-meetings.ics").write_bytes(feed.encode("utf-8"))
    print("around town: wrote around-town/index.html (%d meetings %s, %d classes %s, %d library, %d rec, %d info blocks, %d recordings, %d links, %d this week)"
          % (len(civic), json.dumps(meet_counts), len(classes), json.dumps(class_counts), len(library), len(rec), len(blocks), len(recs),
             len(at["useful_links"]), len(wk)))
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
