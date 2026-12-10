"""Check: events in each month of index.html are sorted the way the page sorts them, on the real build
and on builds with faked build dates (Dec 1, Dec 31, Jan 1 and a mid-year date).

Sort rule (events_component.py sort_key): soonest first by the date on the badge. An event that is already
running shows an end date ("Thru") but sorts as today, after items dated today. Ongoing weekly events carry
their next meeting date. Plan ahead order is checked by test_plan_ahead_order.py.

Run after the build: python3 scripts/test_events_sort.py
(EVENTS_TODAY=YYYY-MM-DD python3 scripts/events_component.py first, if you want a different build date)."""
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

here = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(here))
import testlib  # noqa: E402

ROOT = testlib.ROOT
FAKE_DATES = ["2026-12-01", "2026-12-31", "2027-01-01", "2027-07-15"]


def check_sorted(html, on):
    """Return a list of problems in the page's Coming up months for build date `on`."""
    problems, cards = [], 0
    for m in re.finditer(r'<section class="ev-month" id="m-(\d{4})-(\d{2})"(.*?)</section>', html, re.S):
        year, month = int(m.group(1)), int(m.group(2))
        keys = []
        for li in re.findall(r'<li class="ev k.*?</li>', m.group(3), re.S):
            cards += 1
            running = 'class="ev-date ev-running"' in li
            badge = re.search(r'datetime="([\d-]+)', li).group(1)
            when = on.isoformat() if running else badge
            keys.append((when, 1 if running else 0, badge))
            if (int(when[:4]), int(when[5:7])) != (year, month):
                problems.append("card dated %s sits in month %04d-%02d" % (when, year, month))
        if [k[:2] for k in keys] != sorted(k[:2] for k in keys):
            problems.append("out of order in m-%04d-%02d: %s" % (year, month, [k[2] + ("*" if k[1] else "") for k in keys]))
    return problems, cards


def real_build():
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    on = testlib.today()
    problems, cards = check_sorted(html, on)
    # An empty page is only acceptable for a faked far-future build date (every dated event has passed).
    assert cards or os.environ.get("EVENTS_TODAY"), "no event cards found on the built page"
    assert not problems, "\n".join(problems)
    return cards


def faked_builds():
    """Build the page in a temp copy for each faked date, then check sort and Plan ahead order."""
    ignore = shutil.ignore_patterns(".git", "node_modules", ".netlify", "__pycache__")
    out = []
    with tempfile.TemporaryDirectory() as tmp:
        work = pathlib.Path(tmp) / "site"
        shutil.copytree(ROOT, work, ignore=ignore)
        for day in FAKE_DATES:
            env = dict(os.environ, EVENTS_TODAY=day)
            r = subprocess.run([sys.executable, str(work / "scripts" / "events_component.py")], cwd=work, env=env,
                               capture_output=True, text=True)
            assert r.returncode == 0, "build for %s failed: %s" % (day, (r.stdout + r.stderr)[-400:])
            html = (work / "index.html").read_text(encoding="utf-8")
            problems, cards = check_sorted(html, testlib.dt.date.fromisoformat(day))
            assert not problems, "build date %s: %s" % (day, "; ".join(problems))
            r = subprocess.run([sys.executable, str(work / "scripts" / "test_plan_ahead_order.py"), str(work / "index.html")],
                               cwd=work, env=env, capture_output=True, text=True)
            assert r.returncode == 0, "Plan ahead order for build date %s: %s" % (day, (r.stdout + r.stderr)[-400:])
            out.append("%s: %d cards" % (day, cards))
    return out


n = real_build()
done = faked_builds()
print("ok: %d cards sorted by badge date on the real build; faked build dates passed (%s)" % (n, "; ".join(done)))
