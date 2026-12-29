#!/usr/bin/env python3
"""Coming up search markup, public search fields and versioned assets."""
import hashlib
import re
from html.parser import HTMLParser
import testlib

ROOT = testlib.ROOT

class Parser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = {}
        self.labels = []
        self.cards = []
        self.still = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get("id"):
            self.ids[a["id"]] = a
        if tag == "label":
            self.labels.append(a.get("for"))
        classes = (a.get("class") or "").split()
        if tag == "li" and "ev" in classes:
            self.cards.append(a)
        if tag == "span" and "data-search" in a:
            self.still.append(a)


page = (ROOT / "index.html").read_text(encoding="utf-8")
p = Parser()
p.feed(page)
if "ev-filters" in page:
    assert "ev-search" in p.ids and "hidden" in p.ids["ev-search"], "search must be hidden without JavaScript"
    inp = p.ids["ev-search-input"]
    assert inp.get("type") == "search" and inp.get("enterkeyhint") == "search", "search input mobile attributes"
    assert "ev-search-input" in p.labels, "search input needs a label"
    assert p.ids["ev-search-x"].get("aria-label") == "Clear search", "clear control needs an accessible name"
    assert "hidden" in p.ids["ev-search-empty"], "empty search message starts hidden"
    assert "No events match your search." in page
    for c in p.cards:
        assert c.get("data-search"), "event card missing search text"
        assert not c.get("hidden"), "full list must remain visible without JavaScript"
    block = page.split('id="ev-search"', 1)[1].split('id="ev-search-empty"', 1)[0]
    empty = page.split('id="ev-search-empty"', 1)[1].split("</div>", 1)[0]
    copy = block + empty
    assert not re.search("[\u2013\u2014]", copy), "dash in search copy"

css = (ROOT / "assets/events/events-component.css").read_text(encoding="utf-8")
js = (ROOT / "assets/events/events-component.js").read_text(encoding="utf-8")
assert "font-size:16px" in css.split(".ev-search input{", 1)[1].split("}", 1)[0], "search font must not trigger iOS zoom"
assert "data-search" in js and 'get("q")' in js, "search behavior missing"
for ext in ("css", "js"):
    asset = ROOT / "assets/events" / ("events-component." + ext)
    version = hashlib.sha256(asset.read_bytes()).hexdigest()[:10]
    assert '/assets/events/events-component.%s?v=%s"' % (ext, version) in page, "asset URL must carry its content version"

sample = {"summary": 'A [public](https://example.com) "description"', "category": "music",
          "note": "private note", "source_url": "https://example.com/private-source"}
attr = testlib.ec.search_attr(sample, "Title", "arts", "Venue")
for word in ("Title", "public", "description", "Venue", "Music and arts", "music"):
    assert word in attr, word
assert "private" not in attr and "https://" not in attr, "search must only include public fields"
print("ok: event search markup, public search fields and versioned assets")
