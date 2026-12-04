"""Checks for the seasonal editions of /outdoors/ (scripts/build_outdoors.py and data/outdoors.json).
Run: python3 scripts/test_outdoors_seasons.py

1. The edition comes from data/outdoors.json, or from OUTDOORS_SEASON when that is set.
2. Each edition (winter, spring, summer, fall) places every card at most once, with the required highlights present.
3. A build of the real page for each edition (done in a temp copy, so the repo is not touched)."""
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import html as htmlmod

here = pathlib.Path(__file__).resolve().parent
root = here.parent

# The season code sits between two marker comments in build_outdoors.py (the Stays build fetches only that file). Load just
# that block; importing the whole script would rebuild the page.
src = (here / "build_outdoors.py").read_text(encoding="utf-8")
block = src.split("# --- seasons", 1)[1].split("# --- end seasons ---", 1)[0]
block = block.split("\n", 1)[1]
ns = {}
exec("import os\n" + block, ns)
edition_of, layout, later_groups = ns["edition_of"], ns["layout"], ns["later_groups"]
CYCLE = ns["CYCLE"]

d = json.loads((root / "data" / "outdoors.json").read_text(encoding="utf-8"))
fails = []


def check(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


# 1. Edition setting and override
os.environ.pop("OUTDOORS_SEASON", None)
check(d.get("season") == "winter", "data/outdoors.json season should be winter, got %r" % d.get("season"))

check(not any("Boat Museum" in i["name"] or "nhbm" in json.dumps(i).lower()
              for s in d["sections"] for i in s.get("items", [])),
      "outdoors.json should not include the NH Boat Museum")
check(any(i["name"]=="Clark Museum" for s in d["sections"] for i in s.get("items", [])), "Clark Museum card missing")
check(edition_of(d) == "winter", "edition_of without override should follow data['season']")
os.environ["OUTDOORS_SEASON"] = "fall"
check(edition_of(d) == "fall", "OUTDOORS_SEASON override not used")
os.environ["OUTDOORS_SEASON"] = "nope"
try:
    edition_of(d)
    check(False, "bad OUTDOORS_SEASON should raise SystemExit")
except SystemExit:
    pass
os.environ.pop("OUTDOORS_SEASON", None)

valid = {"winter", "spring", "summer", "fall", "year-round"}
cards = [i for s in d["sections"] for i in s.get("items", [])]
names = [i["name"] for i in cards]
check(len(names) == len(set(names)), "duplicate card names in outdoors.json")
for i in cards + [d["feature"]]:
    t = i.get("seasons")
    check(isinstance(t, list) and t and set(t) <= valid, "%s: bad seasons %r" % (i["name"], t))
    check(not (isinstance(t, list) and "year-round" in t and len(t) > 1), "%s: year-round must stand alone" % i["name"])
    hl = i.get("highlights") or []
    check(set(hl) <= {"winter", "spring", "summer", "fall"}, "%s: bad highlights %r" % (i["name"], hl))
check(d["feature"]["seasons"] == ["winter"], "feature must be winter only")
for k in CYCLE:
    check(k in d["editions"], "editions is missing %s" % k)
    ed = d["editions"][k]
    for field in ("intro", "highlights_title", "highlights_lede", "anytime_title", "anytime_lede", "later_title", "later_lede", "highlights"):
        check(field in ed, "editions.%s missing %s" % (k, field))
    for text in (ed["intro"], ed.get("description") or "", ed["highlights_title"], ed["highlights_lede"],
                 ed["anytime_title"], ed["anytime_lede"], ed["later_title"], ed["later_lede"]):
        check("\u2013" not in text and "\u2014" not in text, "em or en dash in editions.%s" % k)

# Beaches are summer only (Andrew, Dec 3)
for name in ("Brewster Beach", "Carry Beach", "Albee Beach"):
    item = next(i for i in cards if i["name"] == name)
    check(item["seasons"] == ["summer"], "%s should be summer only, got %s" % (name, item["seasons"]))

# 2. Each edition: required cards, each card at most once, and every card placed
required = {
    "winter": [
        "Alton Bay ice runway",
        "Abenaki Ski Area",
        "Cross country skiing at Sewall Woods",
        "Ice fishing and winter hikes",
        "Pop Whalen Ice & Arts Center",
        "Abenaki Tower",
        "Mount Major",
        "Mount Roberts at Castle in the Clouds",
    ],
    "spring": [
        "Copple Crown Mountain",
        "Red Hill Fire Tower",
        "Mount Chocorua by the Piper Trail",
        "Belknap Mountain Fire Tower",
        "West Rattlesnake",
        "Cotton Valley Rail Trail",
        "Mast Landing",
    ],
    "summer": ["Brewster Beach", "Carry Beach", "Albee Beach", "Wentworth State Park",
               "Kayaks and paddleboards", "A cruise on the Mount Washington"],
    "fall": ["Red Hill Fire Tower", "Belknap Mountain Fire Tower", "Cotton Valley Rail Trail",
             "Copple Crown Mountain", "Mount Chocorua by the Piper Trail", "West Rattlesnake",
             "Wright Museum of World War II"],
}
all_names = names + [d["feature"]["name"]]

for cur in CYCLE:
    band, highlights, anytime, rainy, later = layout(d, cur)
    hl_names = [i["name"] for i in highlights]
    any_names = [i["name"] for i in anytime]
    rain_names = [i["name"] for i in rainy]
    later_names = [i["name"] for _, its in later for i in its]
    shown = ([band["name"]] if band else []) + hl_names + any_names + rain_names + later_names
    check(sorted(shown) == sorted(all_names), "%s: placed %d cards, want %d, or a card is missing or extra" % (cur, len(shown), len(all_names)))
    check(len(shown) == len(set(shown)), "%s: a card appears twice" % cur)
    check((band is not None) == (cur == "winter"), "%s: Gunstock band should show only in winter" % cur)
    for name in required[cur]:
        check(name in hl_names, "%s: required highlight %s is missing" % (cur, name))
    check(hl_names == d["editions"][cur]["highlights"], "%s: highlight order %s" % (cur, hl_names))
    if cur == "winter":
        check(hl_names[0] == "Alton Bay ice runway", "winter highlights should start with the Alton Bay ice runway")
        for name in ("Brewster Beach", "Carry Beach", "Albee Beach"):
            check(name in later_names, "winter: %s should be in Later in the year" % name)
            check(name not in hl_names + any_names + rain_names, "winter: %s should not be a full card" % name)
        check("Bridge Falls Path" in any_names and "Sewall Woods" in any_names, "winter: year-round trails should be in Good any time")
        check("Wolfeboro Public Library" in rain_names, "winter: library should stay in rainy day")
        check("Wright Museum of World War II" in later_names, "winter: Wright Museum is closed, so it belongs in Later in the year")

# Museums: Wright and Clark only (no NH Boat Museum). No winter museum line.
for cur in CYCLE:
    band, highlights, anytime, rainy, later = layout(d, cur)
    rain_names = [i["name"] for i in rainy]
    later_names = [i["name"] for _, its in later for i in its]
    hl_names = [i["name"] for i in highlights]
    visible = ([band["name"]] if band else []) + hl_names + [i["name"] for i in anytime] + rain_names
    placed = visible + later_names
    check(all("Boat Museum" not in n and "nhbm" not in n.lower() for n in placed), "%s: Boat Museum should not appear" % cur)
    if cur == "winter":
        for name in ("Wright Museum of World War II", "Clark Museum"):
            check(name in later_names, "winter: %s should be in Later in the year" % name)
            check(name not in visible, "winter: %s should not be a full card" % name)
    if cur == "summer":
        for name in ("Wright Museum of World War II", "Clark Museum"):
            check(name in rain_names, "summer: %s should be in rainy day" % name)
    if cur == "spring":
        check("Wright Museum of World War II" in rain_names, "spring: Wright Museum should be in rainy day")
        check("Clark Museum" in later_names, "spring: Clark Museum opens in July, so it belongs in Later in the year")
    if cur == "fall":
        check("Wright Museum of World War II" in hl_names, "fall: Wright Museum stays a fall highlight")
        check("Clark Museum" in later_names, "fall: Clark Museum closes at Labor Day, so it belongs in Later in the year")

# 3. Real builds in a temp copy
tmp = pathlib.Path(tempfile.mkdtemp(prefix="outdoors-seasons-"))
try:
    (tmp / "scripts").mkdir()
    (tmp / "data").mkdir()
    shutil.copy(here / "build_outdoors.py", tmp / "scripts")
    shutil.copy(here / "outdoors_template.html", tmp / "scripts")
    shutil.copy(root / "data" / "outdoors.json", tmp / "data")
    if (root / "data" / "outdoors-photos").is_dir():
        shutil.copytree(root / "data" / "outdoors-photos", tmp / "data" / "outdoors-photos")
    titles = {
        "winter": ["Ski Gunstock", "Winter highlights", "Good any time", "Rainy day", "Getting around downtown", "A few tips before you head out", "Later in the year"],
        "spring": ["Spring highlights", "Good any time", "Rainy day", "Getting around downtown", "A few tips before you head out", "Later in the year"],
        "summer": ["Summer highlights", "Good any time", "Rainy day", "Getting around downtown", "A few tips before you head out", "Later in the year"],
        "fall": ["Fall highlights", "Good any time", "Rainy day", "Getting around downtown", "A few tips before you head out", "Later in the year"],
    }
    for cur in CYCLE:
        env = dict(os.environ, OUTDOORS_SEASON=cur)
        env.pop("OUTDOORS_TODAY", None)
        r = subprocess.run([sys.executable, str(tmp / "scripts" / "build_outdoors.py"), "--season"], env=env, capture_output=True, text=True)
        check(r.returncode == 0 and r.stdout.strip() == cur, "--season for %s printed %r (err %r)" % (cur, r.stdout.strip(), r.stderr[-200:]))
        r = subprocess.run([sys.executable, str(tmp / "scripts" / "build_outdoors.py")], env=env, capture_output=True, text=True)
        check(r.returncode == 0, "build failed for %s: %s" % (cur, (r.stderr or r.stdout)[-400:]))
        page = (tmp / "outdoors" / "index.html").read_text(encoding="utf-8")
        # headings: h2 plus the later <summary>
        h2 = re.findall(r'<h2 class="section-title"[^>]*>([^<]+)</h2>', page)
        summary = re.findall(r"<summary>([^<]+)</summary>", page)
        got_titles = h2 + summary
        check(got_titles == titles[cur], "%s: headings %r, want %r" % (cur, got_titles, titles[cur]))
        h3 = [htmlmod.unescape(n) for n in re.findall(r"<h3>([^<]+)</h3>", page)]
        check(len(h3) == len(set(h3)), "%s: a card heading appears twice" % cur)
        for name in required[cur]:
            check(name in h3, "%s: page is missing highlight %s" % (cur, name))
        if cur == "winter":
            check(h3[0] == "Gunstock Mountain Resort", "winter: Gunstock should be the first heading")
            check(h3[1] == "Alton Bay ice runway", "winter: Alton Bay should be the first Winter highlights card")
            check("od-feature" in page, "winter: Gunstock band missing")
            check("alton-bay-ice-runway-960.jpg" in page, "winter: Alton Bay photo missing")
            check("Doodybutch" in page and "CC BY-SA 4.0" in page, "winter: Alton Bay credit missing")
            for name in ("Brewster Beach", "Carry Beach"):
                check(name not in h3, "winter: %s should not be a full card" % name)
                check(name in page, "winter: %s should appear in Later in the year" % name)
        else:
            check("od-sec od-feature-sec" not in page, "%s: Gunstock band should be omitted" % cur)
            check("Gunstock Mountain Resort" not in h3, "%s: Gunstock should not be a full card" % cur)
            check("Gunstock Mountain Resort" in page, "%s: Gunstock should appear in Later in the year" % cur)
        check("\u2013" not in page and "\u2014" not in page, "%s: em or en dash in page" % cur)
        check("__TURNSTILE_SITE_KEY__" in page or "cf-turnstile" not in page, "%s: turnstile placeholder" % cur)
        # every card name appears (as a heading or in the later list), and only once as h3
        later_text = re.search(r'<details class="od-later">(.*?)</details>', page, re.S)
        later_html = later_text.group(1) if later_text else ""
        for name in all_names:
            check(name in page, "%s: %s never appears" % (cur, name))
finally:
    shutil.rmtree(tmp, ignore_errors=True)

if fails:
    print("\n%d check(s) failed" % len(fails))
    sys.exit(1)
print("outdoors seasons: all checks passed")
