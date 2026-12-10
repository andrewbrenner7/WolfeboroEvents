#!/usr/bin/env python3
"""Run every build-time test, in order, after the site build. Exits 1 if any test fails, so the Netlify build
(and the nightly rebuild) fails instead of publishing a broken page.

  python3 scripts/run_tests.py                 run all tests against the built files
  python3 scripts/run_tests.py --fake-dates    also rebuild in a temp copy for several faked build dates
                                               (EVENTS_TODAY) and run the whole suite on each one

Every test reads the build date from EVENTS_TODAY (else today in New York), never a hard-coded date, and only
expects events the builder still shows, so tests do not expire as events pass."""
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
TESTS = [
    "test_calendar_feed.py",
    "test_checked_header.py",
    "test_civic_events.py",
    "test_classes.py",
    "test_events_sort.py",
    "test_events_source.py",
    "test_outdoors_seasons.py",
    "test_plan_ahead_order.py",
    "test_restaurants_map.py",
    "test_review_links.py",
]
FAKE_DATES = ["2026-12-01", "2026-12-09", "2026-12-31", "2027-01-01", "2027-03-15", "2027-07-15"]
BUILD = [
    ["events_component.py"], ["build_calendar_feed.py"], ["build_outdoors.py"], ["build_restaurants.py"],
]


def run_all(root, env, label):
    failed = []
    for name in TESTS:
        t0 = time.time()
        r = subprocess.run([sys.executable, str(root / "scripts" / name)], cwd=root, env=env, capture_output=True, text=True)
        out = (r.stdout + r.stderr).strip().splitlines()
        last = out[-1] if out else ""
        status = "PASS" if r.returncode == 0 else "FAIL"
        print("%s %-4s %-28s %5.1fs  %s" % (label, status, name, time.time() - t0, last[:150]))
        if r.returncode != 0:
            failed.append(name)
            print("\n".join("    " + l for l in out[-12:]))
    return failed


def main():
    fake = "--fake-dates" in sys.argv
    failed = run_all(ROOT, dict(os.environ), "[build]")
    if fake:
        ignore = shutil.ignore_patterns(".git", "node_modules", ".netlify", "__pycache__")
        for day in FAKE_DATES:
            with tempfile.TemporaryDirectory() as tmp:
                work = pathlib.Path(tmp) / "site"
                shutil.copytree(ROOT, work, ignore=ignore)
                env = dict(os.environ, EVENTS_TODAY=day)
                for step in BUILD:
                    r = subprocess.run([sys.executable, str(work / "scripts" / step[0])], cwd=work, env=env, capture_output=True, text=True)
                    if r.returncode != 0:
                        print("[%s] FAIL build step %s: %s" % (day, step[0], (r.stdout + r.stderr)[-300:]))
                        failed.append("%s:%s" % (day, step[0]))
                failed += ["%s:%s" % (day, f) for f in run_all(work, env, "[%s]" % day)]
    if failed:
        print("\nTESTS FAILED: %s" % ", ".join(failed))
        sys.exit(1)
    print("\nall %d tests passed%s" % (len(TESTS), " on the build and %d faked build dates" % len(FAKE_DATES) if fake else ""))


if __name__ == "__main__":
    main()
