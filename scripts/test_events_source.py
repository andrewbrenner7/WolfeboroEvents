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
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import testlib  # noqa: E402
spec = importlib.util.spec_from_file_location("ec", ROOT / "scripts" / "events_component.py")
ec = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ec)

data_path = ROOT / "data" / "events.json"
legacy_path = ROOT / "events" / "events-wolfeboro-v2.json"
assert data_path.read_bytes() == legacy_path.read_bytes(), (
    "events/events-wolfeboro-v2.json must match data/events.json"
)

data = json.loads(data_path.read_text(encoding="utf-8"))
by_id = {e["id"]: e for e in data["events"]}
# Guards for civic content that was once dropped by a bad sync. Each is checked only while the event is still
# on the page (past events drop off on their own).
GUARDS = {
    "select-board-special-wolfeboro-2026-12-08": None,
    "planning-board-hearing-wolfeboro-2026-12-15": "https://www.youtube.com/watch?v=sT1fOscJ8ew",
    "select-board-wolfeboro-2026-12-16": "https://www.youtube.com/watch?v=7Gh2YhXS5Zo",
    "select-board-work-session-wolfeboro-2026-12-09": "https://www.youtube.com/watch?v=prYklgEVQfQ",
}
for gid, yt in GUARDS.items():
    if gid in by_id and yt:
        assert by_id[gid].get("youtube_live_url") == yt, "youtube link changed in data for %s" % gid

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

page = (ROOT / "index.html").read_text(encoding="utf-8")
today = testlib.today().isoformat()
missing = []
for ev in data["events"]:
    if not testlib.is_live(ev):
        continue
    title = ev["title"]
    shown = title
    if shown.lower().endswith("(tentative)"):
        shown = shown[: shown.lower().rfind("(tentative)")].rstrip()
    if title not in page and shown not in page and title.replace("&", "&amp;") not in page and shown.replace("&", "&amp;") not in page:
        missing.append(ev["id"])
assert not missing, "built page missing events from data/events.json: %s" % ", ".join(missing)

for gid, yt in GUARDS.items():
    if gid in by_id and testlib.is_live(by_id[gid]):
        assert by_id[gid]["title"] in page, "guarded event missing from the page: %s" % gid
        if yt:
            assert yt in page, "YouTube live link missing from the page for %s" % gid
live_yt = [e for e in data["events"] if e.get("youtube_live_url") and testlib.is_live(e)]
for e in live_yt:
    assert e["youtube_live_url"] in page, "YouTube live link missing from the page for %s" % e["id"]
if live_yt:
    assert "Watch live on WACM" in page
assert "Watch live on YouTube" not in page

print("ok: data/events.json is the source of truth; built page keeps current events")
