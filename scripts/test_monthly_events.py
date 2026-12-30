"""Regression checks for monthly events without structured occurrences."""
import contextlib
import datetime as dt
import io
import json
import pathlib
import re
import tempfile

import testlib

c = testlib.ec
D = dt.date


def ev(i, start, end, recurrence=None, **extra):
    x = {"id": i, "title": "Test " + i, "start": start, "end": end, "town": "Wolfeboro",
         "category": "arts", "summary": "Test event.", "url": "https://example.com/" + i}
    if recurrence is not None:
        x["recurrence"] = recurrence
    x.update(extra)
    return x


events = [
    ev("first", "2026-11-07", "2027-03-06", "First Saturday of each month, 5 to 8 p.m."),
    ev("third", "2026-11-17", "2027-03-16", "Third Tuesdays, 7 to 9 p.m."),
    ev("last", "2026-11-27", "2027-03-26", "Last Friday of each month, 6 p.m."),
    ev("listed", "2026-11-07", "2027-03-31",
       "First Saturday of each month: Nov 7, Dec 5, Jan 9, Feb 6, Mar 6"),
    ev("weekly", "2026-12-04", "2027-03-05", "Fridays, 6 p.m."),
    ev("continuous", "2026-11-28", "2027-03-31"),
    ev("unclear", "2026-11-28", "2027-03-31", "Third Thursdays, dates may change; see website"),
    ev("structured", "2026-11-07", "2027-03-06", "First Saturday",
       occurrences=["2026-12-05", "2027-01-15", "2027-02-18"]),
]

cases = {
    # first, third, last, listed, weekly
    "2026-12-30": ("2027-01-02", "2027-01-19", "2027-01-29", "2027-01-09", "2027-01-01"),
    "2026-12-31": ("2027-01-02", "2027-01-19", "2027-01-29", "2027-01-09", "2027-01-01"),
    "2027-01-01": ("2027-01-02", "2027-01-19", "2027-01-29", "2027-01-09", "2027-01-01"),
    "2027-01-02": ("2027-01-02", "2027-01-19", "2027-01-29", "2027-01-09", "2027-01-08"),
    "2027-01-03": ("2027-02-06", "2027-01-19", "2027-01-29", "2027-01-09", "2027-01-08"),
    "2027-01-20": ("2027-02-06", "2027-02-16", "2027-01-29", "2027-02-06", "2027-01-22"),
    "2027-02-01": ("2027-02-06", "2027-02-16", "2027-02-26", "2027-02-06", "2027-02-05"),
    "2027-03-06": ("2027-03-06", "2027-03-16", "2027-03-26", "2027-03-06", None),
}

saved = c.ROOT
try:
    with tempfile.TemporaryDirectory() as tmp:
        temp = pathlib.Path(tmp)
        (temp / "template.html").write_text("{{UPDATED}}{{EVENTS_COMPONENT}}{{JSONLD}}")
        (temp / "data.json").write_text(json.dumps({"last_checked": "2026-12-30", "events": events, "annual": []}))
        cfg = dict(json.loads((saved / "scripts/events_component_config.json").read_text())[0])
        cfg.update(data="data.json", template="template.html", out="index.html")
        c.ROOT = temp
        for day, expected in cases.items():
            with contextlib.redirect_stdout(io.StringIO()):
                c.build(cfg, D.fromisoformat(day), "20261230T000000Z")
            page = (temp / "index.html").read_text()
            found = {}
            for month in re.finditer(r'<section class="ev-month" id="m-(\d{4}-\d{2})"(.*?)</section>', page, re.S):
                cards = re.findall(r'<li class="ev k.*?</li>', month.group(2), re.S)
                for card in cards:
                    title = re.search(r"<h4><a href=\"[^\"]*\">Test (.*?)</a></h4>", card).group(1)
                    badge = re.search(r'datetime="([\d-]+)', card).group(1)
                    found.setdefault(title, []).append((month.group(1), badge, "Running now" in card,
                                                        'class="ev-date ev-running"' in card))
                chip = re.search(r'<a class="ev-chip ev-mchip[^"]*" href="#m-%s"[^>]*>.*?<span class="ev-n">(\d+)</span>'
                                 % month.group(1), page, re.S)
                assert chip and int(chip.group(1)) == len(cards), (day, month.group(1))
            for name, want in zip(["first", "third", "last", "listed"], expected):
                assert found.get(name) == [(want[:7], want, False, False)], (day, name, found.get(name), want)
            weekly = expected[4]
            want_weekly = [(weekly[:7], weekly, True, False)] if weekly else None
            assert found.get("weekly") == want_weekly, (day, found.get("weekly"), want_weekly)
            for name in ["continuous", "unclear"]:
                assert found.get(name) == [(day[:7], "2027-03-31", True, True)], (day, name, found.get(name))
            structured = [d for d in ["2027-01-15", "2027-02-18"] if d >= day]
            assert [x[1] for x in found.get("structured", [])] == structured, (day, found.get("structured"))
finally:
    c.ROOT = saved

base = {"start": "2026-11-07", "end": "2027-03-31"}
today = D(2026, 12, 30)
for text, want in [
    ("First and third Saturdays", "2027-01-02"),
    ("Last Sundays, 2 p.m.", "2027-01-31"),
    ("2nd Tuesday of the month", "2027-01-12"),
    ("Monthly: Dec 3, Jan 7, 2027, Feb 4", "2027-01-07"),
    ("Monthly, see website", None),
    ("Third Tuesdays except January", None),
    ("Monthly: Dec 3 to Jan 7", None),
    ("Every other month on the first Saturday", None),
    ("Monthly: Dec 3, Jan 45", None),
    ("Weekly Tuesdays", "2027-01-05"),
]:
    got = c.next_recurring(dict(base, recurrence=text), today)
    assert (got.isoformat() if got else None) == want, (text, got, want)

excluded = dict(base, recurrence="First Saturday", exdates=["2027-01-02"])
assert c.next_recurring(excluded, today) == D(2027, 2, 6)
assert c.next_recurring({"start": "2027-03-05", "end": "2027-05-30", "recurrence": "Fifth Friday"},
                        D(2027, 4, 1)) == D(2027, 4, 30)
print("ok: monthly event dates, written date lists, fallbacks and year rollover")
