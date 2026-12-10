"""data/events.json is the source of truth for the events build.

A checkout can give events/events-wolfeboro-v2.json a newer mtime even when
that legacy copy is older content. The builder must not replace data/events.json
with it. Run: python3 scripts/test_events_source.py
"""
import importlib.util
import json
import os
import pathlib
import tempfile
import time
import sys as _s, pathlib as _p
_s.path.insert(0, str(_p.Path(__file__).resolve().parent))
import testlib  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("ec", ROOT / "scripts" / "events_component.py")
ec = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ec)

data_path = ROOT / "data" / "events.json"
legacy_path = ROOT / "events" / "events-wolfeboro-v2.json"
assert data_path.read_bytes() == legacy_path.read_bytes(), (
    "events/events-wolfeboro-v2.json must match data/events.json"
)

data = json.loads(data_path.read_text(encoding="utf-8"))
ids = {e["id"] for e in data["events"]}
assert "select-board-special-wolfeboro-2026-12-08" in ids
by_id = {e["id"]: e for e in data["events"]}
assert by_id["planning-board-hearing-wolfeboro-2026-12-15"].get("youtube_live_url") == "https://www.youtube.com/watch?v=sT1fOscJ8ew"
assert by_id["select-board-wolfeboro-2026-12-16"].get("youtube_live_url") == "https://www.youtube.com/watch?v=7Gh2YhXS5Zo"
assert by_id["select-board-work-session-wolfeboro-2026-12-09"].get("youtube_live_url") == "https://www.youtube.com/watch?v=prYklgEVQfQ"

# Simulate a checkout where the stale legacy file is newer on disk.
with tempfile.TemporaryDirectory() as tmp:
    tmp = pathlib.Path(tmp)
    d = tmp / "data"
    e = tmp / "events"
    d.mkdir()
    e.mkdir()
    current = d / "events.json"
    legacy = e / "events-wolfeboro-v2.json"
    current.write_text('{"events":[{"id":"select-board-special-wolfeboro-2026-12-08"}]}\n', encoding="utf-8")
    legacy.write_text('{"events":[]}\n', encoding="utf-8")
    now = time.time()
    os.utime(current, (now, now))
    os.utime(legacy, (now + 5, now + 5))
    ec.sync_events_sources(current, legacy)
    assert "select-board-special-wolfeboro-2026-12-08" in current.read_text(encoding="utf-8"), (
        "legacy copy overwrote data/events.json"
    )
    assert current.read_bytes() == legacy.read_bytes()

# Events page plus Around Town (meetings, classes, library, rec live there).
page = (ROOT / "index.html").read_text(encoding="utf-8") + (ROOT / "around-town" / "index.html").read_text(encoding="utf-8")
today = testlib.today().isoformat()
at_cats = {"civic", "classes", "library", "rec"}
missing = []
for ev in data["events"]:
    if ev["category"] in at_cats and ev.get("status", "confirmed") != "confirmed":
        continue   # Around Town lists confirmed dates only
    if testlib.has_started(ev):
        continue
    occ = ev.get("occurrences") or []
    if occ:
        upcoming = [o for o in occ if str((o.get("date") if isinstance(o, dict) else o) or "") >= today]
        if not upcoming:
            continue
    else:
        end = str(ev.get("end") or ev.get("start") or "")
        if end and end < today:
            continue
    title = ev["title"]
    shown = title
    if shown.lower().endswith("(tentative)"):
        shown = shown[: shown.lower().rfind("(tentative)")].rstrip()
    if title not in page and shown not in page and title.replace("&", "&amp;") not in page and shown.replace("&", "&amp;") not in page:
        missing.append(ev["id"])
assert not missing, "built page missing events from data/events.json: %s" % ", ".join(missing)

for e in data["events"]:
    if e.get("youtube_live_url") and e["end"] >= today:
        assert e["youtube_live_url"] in page, "live link missing: %s" % e["id"]
if any(e.get("youtube_live_url") and e["end"] >= today for e in data["events"]):
    assert "Watch live on WACM" in page
assert "Watch live on YouTube" not in page

print("ok: data/events.json is the source of truth; built page keeps current events")
