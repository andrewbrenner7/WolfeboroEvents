"""Small helpers shared by the build-time tests (stdlib only).

The tests run right after the build, so they must use the same "today" the builder used and must only
expect events that the builder still shows. Past events drop off the page on their own."""
import datetime as dt
import importlib.util
import json
import os
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("events_component", ROOT / "scripts" / "events_component.py")
ec = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ec)


def today():
    """Build date: EVENTS_TODAY when set, else today in New York (what the builder uses)."""
    if os.environ.get("EVENTS_TODAY"):
        return dt.date.fromisoformat(os.environ["EVENTS_TODAY"])
    return dt.datetime.now(dt.timezone.utc).astimezone(ec.tzinfo("America/New_York")).date()


def load_events(root=ROOT):
    return json.loads((pathlib.Path(root) / "data" / "events.json").read_text(encoding="utf-8"))["events"]


def is_live(ev, on=None):
    """True when the builder still shows this event on `on` (default: build date)."""
    on = (on or today()).isoformat()
    occ = ev.get("occurrences") or []
    if occ:
        return any(str(o["date"] if isinstance(o, dict) else o) >= on for o in occ)
    return str(ev.get("end") or ev.get("start") or "") >= on
