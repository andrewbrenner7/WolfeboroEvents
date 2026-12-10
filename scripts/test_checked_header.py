"""Home header last-checked date is the newest checked date in events.json.

Run after the events build:
  EVENTS_TODAY=2026-12-08 python3 scripts/events_component.py
  python3 scripts/test_checked_header.py
"""
import importlib.util
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("ec", ROOT / "scripts" / "events_component.py")
ec = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ec)

data = json.loads((ROOT / "data" / "events.json").read_text(encoding="utf-8"))
newest = ec.latest_checked_date(data)
top = data.get("last_checked")
per = [e.get("verified_on") for e in data.get("events") or [] if e.get("verified_on")]
assert per, "events need verified_on"
assert str(newest) == max([top] + per if top else per), "latest_checked_date must be the max of last_checked and verified_on"

import html as html_lib
page = html_lib.unescape((ROOT / "index.html").read_text(encoding="utf-8"))
m = re.search(r'<p class="sub">(Updated [^<]+)</p>', page)
assert m, "home header sub line missing"
header = m.group(1)
expect_day = ec.mon_d(newest)
assert "Dates checked against the organizer's page on %s." % expect_day in header, header
assert "checked with organizers" not in page
assert "with the organizer." not in page
assert "from the organizers" not in page
assert "We check the dates against the organizer's page." in page
assert "We check these dates against the organizer's page, but plans change, so check their link before you go." in page

# card fine print uses the same phrase
# (cards only exist while some event is still upcoming)
assert 'class="ev k-' not in page or "against the organizer's page. Plans change, so check their page before you go." in page

print("ok: header checked date %s (last_checked %s, newest verified_on %s)" % (newest.isoformat(), top, max(per)))

assert False, "DELIBERATE GATE PROOF: this commit must never reach main"
