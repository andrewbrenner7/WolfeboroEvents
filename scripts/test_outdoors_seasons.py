"""Checks for the seasonal ordering of /outdoors/ (scripts/build_outdoors.py and data/outdoors.json).
Run: python3 scripts/test_outdoors_seasons.py

1. Season selection at the boundary dates (Feb 28 and 29, Mar 1, May 31, Jun 1, Aug 31, Sep 1, Nov 30, Dec 1).
2. Every card in data/outdoors.json appears exactly once on the page for each season, in the right section order.
3. A build of the real page for a date in each season (done in a temp copy, so the repo is not touched)."""
import datetime
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

here = pathlib.Path(__file__).resolve().parent
root = here.parent

# The season code sits between two marker comments in build_outdoors.py (the Stays build fetches only that file). Load just
# that block; importing the whole script would rebuild the page.
src = (here / "build_outdoors.py").read_text(encoding="utf-8")
block = src.split("# --- seasons", 1)[1].split("# --- end seasons ---", 1)[0]
block = block.split("\n", 1)[1]
ns = {"datetime": datetime, "os": os}
exec("import datetime, os\n" + block, ns)
season_for, season_order, place_items, today_et = ns["season_for"], ns["season_order"], ns["place_items"], ns["today_et"]

d = json.loads((root / "data" / "outdoors.json").read_text(encoding="utf-8"))
fails = []


def check(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


# 1. Boundary dates
D = datetime.date
boundaries = [
    (D(2027, 2, 28), "winter"), (D(2028, 2, 29), "winter"), (D(2027, 3, 1), "spring"), (D(2028, 3, 1), "spring"),
    (D(2027, 5, 31), "spring"), (D(2027, 6, 1), "summer"), (D(2027, 8, 31), "summer"), (D(2027, 9, 1), "fall"),
    (D(2027, 11, 30), "fall"), (D(2027, 12, 1), "winter"), (D(2026, 12, 1), "winter"), (D(2027, 1, 1), "winter"),
]
for day, want in boundaries:
    got = season_for(day)
    check(got == want, "season_for(%s) = %s, want %s" % (day, got, want))

# The day before and after each boundary must differ across a season change and match inside one
check(season_for(D(2027, 2, 28)) != season_for(D(2027, 3, 1)), "Feb 28 and Mar 1 should be different seasons")
check(season_for(D(2027, 5, 31)) != season_for(D(2027, 6, 1)), "May 31 and Jun 1 should be different seasons")
check(season_for(D(2027, 8, 31)) != season_for(D(2027, 9, 1)), "Aug 31 and Sep 1 should be different seasons")
check(season_for(D(2027, 11, 30)) != season_for(D(2027, 12, 1)), "Nov 30 and Dec 1 should be different seasons")

# The build date override, and a real date without it
os.environ["OUTDOORS_TODAY"] = "2027-03-01"
check(today_et() == D(2027, 3, 1), "OUTDOORS_TODAY override not used")
del os.environ["OUTDOORS_TODAY"]
check(isinstance(today_et(), datetime.date), "today_et() without override should return a date")

# Section order: current season, year-round, then the other seasons in calendar order starting with the next
want_order = {
    "winter": ["winter", "year-round", "spring", "summer", "fall"],
    "spring": ["spring", "year-round", "summer", "fall", "winter"],
    "summer": ["summer", "year-round", "fall", "winter", "spring"],
    "fall": ["fall", "year-round", "winter", "spring", "summer"],
}
for cur, want in want_order.items():
    check(season_order(cur) == want, "season_order(%s) = %s, want %s" % (cur, season_order(cur), want))

# 2. Every card exactly once, for each boundary date
rotating = [i for s in d["sections"] if s.get("rotate") is not False for i in s["items"]]
pinned = [i for s in d["sections"] if s.get("rotate") is False for i in s.get("items", [])]
all_names = [i["name"] for i in rotating]
check(len(all_names) == len(set(all_names)), "duplicate card names in outdoors.json")
valid = {"winter", "spring", "summer", "fall", "year-round"}
for i in rotating + pinned + [d["feature"]]:
    t = i.get("seasons")
    check(isinstance(t, list) and t and set(t) <= valid, "%s: bad seasons %r" % (i["name"], t))
    check(not (isinstance(t, list) and "year-round" in t and len(t) > 1), "%s: year-round must stand alone" % i["name"])
check(d["feature"]["seasons"] == ["winter"], "feature must be winter only")
for k in valid:
    check(k in d["season_sections"], "season_sections is missing %s" % k)

for day, _ in boundaries:
    cur = season_for(day)
    band, groups = place_items(d["sections"], d["feature"], cur)
    shown = [i["name"] for _, its in groups for i in its] + ([band["name"]] if band else [])
    want = all_names + [d["feature"]["name"]]
    check(sorted(shown) == sorted(want), "%s: cards shown %d, want %d, or a card is duplicated or missing" % (day, len(shown), len(want)))
    check(len(shown) == len(set(shown)), "%s: a card appears twice" % day)
    check(groups[0][0] == cur, "%s: first section is %s, want %s" % (day, groups[0][0], cur))
    keys = [k for k, _ in groups]
    check(keys == [k for k in want_order[cur] if k in keys], "%s: sections %s are out of order" % (day, keys))
    check((band is not None) == (cur == "winter"), "%s: Gunstock band should show only in winter" % day)
    if cur != "winter":
        wi = dict(groups).get("winter", [])
        check(any(i["name"] == d["feature"]["name"] for i in wi), "%s: Gunstock should be a card in the winter section" % day)
    # each card sits in the earliest section that fits it
    order = season_order(cur)
    for k, its in groups:
        for i in its:
            first = next(x for x in order if x in i["seasons"])
            check(first == k, "%s: %s is in %s but fits %s first" % (day, i["name"], k, first))

# 3. Real builds in a temp copy: the page order, each card once, no dashes, --season flag
tmp = pathlib.Path(tempfile.mkdtemp(prefix="outdoors-seasons-"))
try:
    (tmp / "scripts").mkdir()
    (tmp / "data").mkdir()
    shutil.copy(here / "build_outdoors.py", tmp / "scripts")
    shutil.copy(here / "outdoors_template.html", tmp / "scripts")
    shutil.copy(root / "data" / "outdoors.json", tmp / "data")
    if (root / "data" / "outdoors-photos").is_dir():
        shutil.copytree(root / "data" / "outdoors-photos", tmp / "data" / "outdoors-photos")
    titles = {"winter": "This winter", "spring": "This spring", "summer": "This summer", "fall": "This fall"}
    for day in ("2027-03-01", "2027-06-01", "2027-09-01", "2027-12-01"):
        cur = season_for(D.fromisoformat(day))
        env = dict(os.environ, OUTDOORS_TODAY=day)
        r = subprocess.run([sys.executable, str(tmp / "scripts" / "build_outdoors.py"), "--season"], env=env, capture_output=True, text=True)
        check(r.stdout.strip() == cur, "--season on %s printed %r, want %s" % (day, r.stdout.strip(), cur))
        r = subprocess.run([sys.executable, str(tmp / "scripts" / "build_outdoors.py")], env=env, capture_output=True, text=True)
        check(r.returncode == 0, "build failed for %s: %s" % (day, r.stderr[-300:]))
        page = (tmp / "outdoors" / "index.html").read_text(encoding="utf-8")
        h2 = re.findall(r'<h2 class="section-title">([^<]+)</h2>', page)
        check(h2[0] == titles[cur], "%s: first heading %r, want %r" % (day, h2[0], titles[cur]))
        check(h2[1] == "Any time of year", "%s: second heading %r" % (day, h2[1]))
        check(h2[-3:] == ["Rainy day", "Getting around downtown", "A few tips before you head out"], "%s: pinned sections %r" % (day, h2[-3:]))
        names = re.findall(r"<h3>([^<]+)</h3>", page)
        import html as _h
        names = [_h.unescape(n) for n in names]
        want = all_names + [i["name"] for i in pinned] + [d["feature"]["name"]]
        check(sorted(names) == sorted(want), "%s: h3 cards on page differ from data (%d vs %d)" % (day, len(names), len(want)))
        check(len(names) == len(set(names)), "%s: a card appears twice on the page" % day)
        check(("od-feature has-photo" in page or 'class="od-feature"' in page) == (cur == "winter"), "%s: feature band visibility" % day)
        check("\u2013" not in page and "\u2014" not in page, "%s: em or en dash in page" % day)
        check("__TURNSTILE_SITE_KEY__" in page or "cf-turnstile" not in page, "%s: turnstile placeholder" % day)
finally:
    shutil.rmtree(tmp, ignore_errors=True)

if fails:
    print("\n%d check(s) failed" % len(fails))
    sys.exit(1)
print("outdoors seasons: all checks passed")
