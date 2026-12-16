"""Small helpers shared by the build-time tests (stdlib only).

The tests run right after the build, so they must use the same "today" the builder used and must only
expect events that the builder still shows. Past events drop off the page on their own."""
import datetime as dt
import importlib.util
import json
import os
import pathlib
import re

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


def built_now(root=ROOT):
    """Build time the Around Town builder used (data-built-at on the page), else start of the build date."""
    f = pathlib.Path(root) / "around-town" / "index.html"
    m = re.search(r'data-built-at="([^"]+)"', f.read_text(encoding="utf-8")) if f.exists() else None
    return dt.datetime.fromisoformat(m.group(1)) if m else dt.datetime.combine(today(), dt.time(0, 0))


def has_started(ev, now=None):
    """Same rule as build_around_town.started(): a one-day civic meeting dated today is past once its
    start time (ET) has passed at build time."""
    now = now or built_now()
    if ev.get("category") != "civic" or ev.get("occurrences") or str(ev.get("start")) != now.date().isoformat():
        return False
    if str(ev.get("end") or ev.get("start")) != str(ev.get("start")):
        return False
    st = ev.get("start_time")
    return bool(st) and st <= now.strftime("%H:%M")


def around_town_pages(root=ROOT):
    """Around Town was split (Dec 16, 2026) into a hub plus 5 subpages. Returns {path: html}."""
    base = pathlib.Path(root) / "around-town"
    out = {"/around-town/": (base / "index.html").read_text(encoding="utf-8")}
    for slug in ("meetings", "past-meetings", "classes", "library", "rec"):
        out["/around-town/%s/" % slug] = (base / slug / "index.html").read_text(encoding="utf-8")
    return out


def around_town_all(root=ROOT):
    """All Around Town pages joined, for checks that used to read the single page."""
    return "\n".join(around_town_pages(root).values())
