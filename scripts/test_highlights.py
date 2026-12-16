"""Checks for the Planning Board Dec 15, 2026 highlights page.

Run after the build: python3 scripts/test_highlights.py
"""
import html
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
DISPLAY_TITLES = {6: "Question about the immediate neighborhood impact criterion", 10: "Board discusses AI-transcribed November 10 minutes"}
URL = "/around-town/past-meetings/planning-board-2026-12-15/"
page = (ROOT / "around-town" / "past-meetings" / "planning-board-2026-12-15" / "index.html").read_text(encoding="utf-8")
hl = json.loads((ROOT / "data" / "highlights-planning-board-2026-12-15.json").read_text(encoding="utf-8"))
data = json.loads((ROOT / "data" / "events.json").read_text(encoding="utf-8"))
past = (ROOT / "around-town" / "past-meetings" / "index.html").read_text(encoding="utf-8")

assert '<link rel="canonical" href="https://wolfeboroevents.com%s" />' % URL in page, "canonical"
assert "<title>" in page and '<meta name="description" content="' in page, "title and description"
assert "https://wolfeboroevents.com%s</loc>" % URL in (ROOT / "sitemap.xml").read_text(), "sitemap"
assert "noindex" not in page
assert '<a href="/around-town/">Around Town</a>' in page and '<a href="/around-town/past-meetings/">Past Meetings</a>' in page, "breadcrumb"
assert 'class="nav-links"' in page, "shared nav"

cards = re.findall(r'<li class="hl-card" data-clip="(\d+)".*?</li>', page, re.S)
assert len(cards) == 10 == len(hl["clips"]), "10 clips, got %d" % len(cards)
assert sorted(map(int, cards)) == list(range(1, 11))
assert "<iframe" not in page, "no iframes on page load"
full = [m.group(0) for m in re.finditer(r'<li class="hl-card".*?</li>', page, re.S)]
for c, src in zip(full, sorted(hl["clips"], key=lambda x: x["number"])):
    n = src["number"]
    assert 'data-clip="%d"' % n in c
    assert "https://i.ytimg.com/vi/sT1fOscJ8ew/hqdefault.jpg" in c, "thumbnail"
    assert 'data-embed="https://www.youtube-nocookie.com/embed/sT1fOscJ8ew?start=%d&amp;end=%d&amp;autoplay=1"' % (src["start_seconds"], src["end_seconds"]) in c, "embed %d" % n
    assert 'href="https://www.youtube.com/watch?v=sT1fOscJ8ew&amp;t=%d"' % src["start_seconds"] in c, "timestamp link %d" % n
    assert 'aria-label="Play clip %d: %s, from' % (n, html.escape(re.search(r"<h4>(.*?)</h4>", c).group(1))) in c, "play label %d" % n
    assert html.escape(DISPLAY_TITLES.get(n, src["title"])) in c, "title %d" % n
assert 'src="/assets/events/highlights.js"' in page and (ROOT / "assets" / "events" / "highlights.js").is_file()
for topic in ("demolition-review", "short-term-rentals", "minutes"):
    assert 'href="#%s"' % topic in page and 'id="%s"' % topic in page, "topic %s" % topic

pb = next(e for e in data["events"] if e["id"] == "planning-board-hearing-wolfeboro-2026-12-15")
assert pb["url"] == "https://www.wolfeboronh.us/AgendaCenter/ViewFile/Agenda/_12152026-469"
assert 'href="%s">Agenda<' % pb["url"] in page, "agenda link"
assert 'href="https://www.youtube.com/watch?v=sT1fOscJ8ew"' in page, "full recording link"
assert "Clip times can be off by a few seconds." in page

c9 = next(c for c in full if 'data-clip="9"' in c)
assert "the minutes will confirm the result once they're posted" in html.unescape(c9)
assert not re.search(r"\b(approved|denied|passed|failed|rejected)\b", re.sub(r"<[^>]+>", " ", c9).replace("motion to approve", ""), re.I), "clip 9 states no outcome"

# Past Meetings card links to the page, after its other links
# The Dec 15 card is on Past Meetings once the meeting is over; on earlier faked build dates it is still upcoming.
found = [c for c in re.findall(r'<li class="ev k-civic ev-past".*?</li>', past, re.S) if 'data-key="planning-board|2026-12-15|' in c]
if found:
    links = re.findall(r'<a href="([^"]+)"[^>]*>([A-Za-z ]+)<', found[0])
    assert links[-1] == (URL, "Highlights"), "Highlights link on the Dec 15 Planning Board card: %s" % links
assert sum(1 for c in re.findall(r'<li class="ev k-civic ev-past".*?</li>', past, re.S) if ">Highlights<" in c) == len(found)

for bad in ("\u2014", "\u2013"):
    assert bad not in page, "em or en dash"
text = html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<script.*?<\/script>", " ", page, flags=re.S)))
assert not re.search(r"what.s on|\bbest\b|favou?rite", text, re.I), "banned wording"
assert "Andrew and Julie" not in page
assert "<title>Wolfeboro Planning Board Highlights, Dec 15, 2026</title>" in page, "page title"
assert "Witten" not in page and "41 Pleasant" not in page, "agenda spelling and no street address"
assert "108 Whitten Neck Rd" in page, "application address from the agenda"
print("ok: highlights page (10 clips, 3 topics, no iframes on load, card link, sitemap)")
