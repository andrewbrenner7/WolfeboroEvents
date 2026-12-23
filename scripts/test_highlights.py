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
assert "planning-board-2026-12-15/</loc>" not in (ROOT / "sitemap.xml").read_text(), "unlisted: not in sitemap"
assert "noindex, nofollow, noarchive" in page, "unlisted page is noindex"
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

# Unlisted: no Highlights link on the Past Meetings card, and no page links to the highlights page
assert ">Highlights<" not in past, "Highlights link removed from Past Meetings"
assert 'name="robots" content="noindex, nofollow, noarchive"' in page, "noindex meta"
hdr = (ROOT / "_headers").read_text(encoding="utf-8")
assert "/around-town/past-meetings/planning-board-2026-12-15/\n  X-Robots-Tag: noindex, nofollow, noarchive" in hdr, "X-Robots-Tag header"
assert "planning-board-2026-12-15" not in (ROOT / "robots.txt").read_text(), "no robots.txt Disallow"
linking = []
for f in ROOT.rglob("*"):
    if f.suffix not in (".html", ".xml", ".json", ".txt", ".ics", ".js", ".webmanifest") or "node_modules" in f.parts:
        continue
    rel = f.relative_to(ROOT).as_posix()
    if rel.startswith(("around-town/past-meetings/planning-board-2026-12-15/", "data/highlights-", "scripts/")) or rel == "_headers":
        continue
    if "past-meetings/planning-board-2026-12-15" in f.read_text(encoding="utf-8", errors="ignore"):
        linking.append(rel)
assert not linking, "pages linking to the unlisted highlights page: %s" % linking

for bad in ("\u2014", "\u2013"):
    assert bad not in page, "em or en dash"
text = html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<script.*?<\/script>", " ", page, flags=re.S)))
assert not re.search(r"what.s on|\bbest\b|favou?rite", text, re.I), "banned wording"
assert "Andrew and Julie" not in page
assert "<title>Wolfeboro Planning Board Highlights, Dec 15, 2026</title>" in page, "page title"
assert "Witten" not in page and "41 Pleasant" not in page, "agenda spelling and no street address"
assert "108 Whitten Neck Rd" in page, "application address from the agenda"
print("ok: highlights page (10 clips, 3 topics, no iframes on load, unlisted, noindex, no links, not in sitemap)")

# Every other highlights page, data/highlights-<slug>.json: same pattern, unlisted, its own clip wording.
import glob
others = sorted(p for p in glob.glob(str(ROOT / "data" / "highlights-*.json")) if not p.endswith("planning-board-2026-12-15.json"))
checked = 0
for src_path in others:
    src = json.loads(pathlib.Path(src_path).read_text(encoding="utf-8"))
    slug = pathlib.Path(src_path).stem[len("highlights-"):]
    pg = src["page"]
    assert pg["slug"] == slug, "page.slug matches file name: %s" % slug
    url = "/around-town/past-meetings/%s/" % slug
    pghtml = (ROOT / "around-town" / "past-meetings" / slug / "index.html").read_text(encoding="utf-8")
    assert '<link rel="canonical" href="https://wolfeboroevents.com%s" />' % url in pghtml, "canonical %s" % slug
    assert "%s</loc>" % slug not in (ROOT / "sitemap.xml").read_text(), "unlisted: not in sitemap: %s" % slug
    assert 'name="robots" content="noindex, nofollow, noarchive"' in pghtml, "noindex meta: %s" % slug
    explicit = "/around-town/past-meetings/%s/\n  X-Robots-Tag: noindex, nofollow, noarchive" % slug in hdr
    assert explicit, "X-Robots-Tag header: %s" % slug
    assert slug not in (ROOT / "robots.txt").read_text(), "no robots.txt Disallow: %s" % slug
    assert '<a href="/around-town/">Around Town</a>' in pghtml and '<a href="/around-town/past-meetings/">Past Meetings</a>' in pghtml, "breadcrumb %s" % slug
    assert 'class="nav-links"' in pghtml, "shared nav %s" % slug
    assert "<title>%s</title>" % html.escape(pg["title"]) in pghtml, "page title %s" % slug
    nums = re.findall(r'<li class="hl-card" data-clip="(\d+)".*?</li>', pghtml, re.S)
    assert sorted(map(int, nums)) == sorted(c["number"] for c in src["clips"]), "all clips: %s" % slug
    assert "<iframe" not in pghtml and ".mp4" not in pghtml, "no iframes or MP4s on load: %s" % slug
    vid = src["video_id"]
    by_num = {c["number"]: c for c in src["clips"]}
    for c in re.findall(r'<li class="hl-card".*?</li>', pghtml, re.S):
        n = int(re.search(r'data-clip="(\d+)"', c).group(1))
        clip = by_num[n]
        assert 'data-embed="https://www.youtube-nocookie.com/embed/%s?start=%d&amp;end=%d&amp;autoplay=1"' % (vid, clip["start_seconds"], clip["end_seconds"]) in c, "embed %s %d" % (slug, n)
        assert 'href="https://www.youtube.com/watch?v=%s&amp;t=%d"' % (vid, clip["start_seconds"]) in c, "timestamp link %s %d" % (slug, n)
        assert "<h4>%s</h4>" % html.escape(clip["title"]) in c, "own clip title %s %d" % (slug, n)
        assert html.escape(clip["summary"]) in c, "own clip summary %s %d" % (slug, n)
    assert 'src="/assets/events/highlights.js"' in pghtml, "player script %s" % slug
    for t in pg["topics"]:
        if any(any(c["topic"].startswith(p) for p in t["prefixes"]) for c in src["clips"]):
            assert 'href="#%s"' % t["key"] in pghtml and 'id="%s"' % t["key"] in pghtml, "topic %s %s" % (slug, t["key"])
    if pg.get("agenda_url"):
        assert 'href="%s">Agenda<' % pg["agenda_url"] in pghtml, "agenda link %s" % slug
    assert 'href="https://www.youtube.com/watch?v=%s"' % vid in pghtml, "full recording link %s" % slug
    links = []
    for f in ROOT.rglob("*"):
        if f.suffix not in (".html", ".xml", ".json", ".txt", ".ics", ".js", ".webmanifest") or "node_modules" in f.parts:
            continue
        rel = f.relative_to(ROOT).as_posix()
        if rel.startswith(("around-town/past-meetings/%s/" % slug, "data/highlights-", "scripts/")) or rel == "_headers":
            continue
        if "past-meetings/%s" % slug in f.read_text(encoding="utf-8", errors="ignore"):
            links.append(rel)
    assert not links, "pages linking to the unlisted highlights page %s: %s" % (slug, links)
    for bad in ("\u2014", "\u2013"):
        assert bad not in pghtml, "em or en dash: %s" % slug
    t = html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<script.*?<\/script>", " ", pghtml, flags=re.S)))
    assert not re.search(r"what.s on|\bbest\b|favou?rite", t, re.I), "banned wording: %s" % slug
    assert "Andrew and Julie" not in pghtml
    checked += 1
print("ok: %d other highlights page(s) checked (clips, embeds, topics, unlisted, noindex, no links, not in sitemap)" % checked)


# The Past Meetings index must stay indexable: no splat rule may put noindex on it.
assert not re.search(r"^/around-town/past-meetings/\*\s*$", hdr, re.M), "splat header rule would noindex the Past Meetings index"
assert not re.search(r"^/\*\s*$", hdr, re.M), "sitewide header rule"
