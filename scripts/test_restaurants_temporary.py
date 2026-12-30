#!/usr/bin/env python3
"""Temporary restaurant closures: date-based and text or empty reopening values."""
import hashlib
import html
import json
import pathlib
import re
import shutil
import subprocess
from html.parser import HTMLParser

ROOT = pathlib.Path(__file__).resolve().parent.parent
data = json.loads((ROOT / "data/restaurants.json").read_text(encoding="utf-8"))
page = (ROOT / "restaurants/index.html").read_text(encoding="utf-8")


class Cards(HTMLParser):
    def __init__(self):
        super().__init__()
        self.card = None
        self.depth = 0
        self.notes = {}

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "li" and "rs" in (a.get("class") or "").split():
            self.card = a.get("id")
            self.depth = 0
        elif self.card and tag == "details":
            self.depth += 1

    def handle_endtag(self, tag):
        if self.card and tag == "details":
            self.depth -= 1
        elif self.card and tag == "li":
            self.card = None

    def handle_data(self, text):
        if self.card and not self.depth:
            self.notes[self.card] = self.notes.get(self.card, "") + " " + text


cards = Cards()
cards.feed(page)
for r in data["restaurants"]:
    if r["status"] == "temporarily_closed" and r.get("hours_note") and not r.get("no_hours"):
        assert r["hours_note"] in cards.notes.get(r["id"], ""), "temporary closure note must be visible: " + r["id"]

js_path = ROOT / "assets/restaurants/restaurants.js"
js = js_path.read_text(encoding="utf-8")
version = hashlib.sha256(js_path.read_bytes()).hexdigest()[:10]
assert '/assets/restaurants/restaurants.js?v=%s"' % version in page

source = js[js.index("function mins("):js.index("function today(")]
node = shutil.which("node")
if node:
    runner = """
var DAYS=['mon','tue','wed','thu','fri','sat','sun'];
""" + source + """
var assert=require('assert');
var hours={mon:[['08:00','13:00']],tue:[['08:00','13:00']],wed:[['08:00','13:00']],thu:[['08:00','13:00']],fri:[['08:00','13:00']],sat:[['08:00','13:00']],sun:[['08:00','13:00']]};
function get(status,reopens,date){
 return state({dataset:{status:status,reopens:reopens,reopensText:'Jan 6',hours:JSON.stringify(hours)}},{day:3,min:600,date:date||'2026-12-30'});
}
var text=get('temporarily_closed','Late January 2027');
assert.equal(text.k,'closed');assert.ok(!text.open);
assert.equal(text.t,'Temporarily closed (back late January 2027)');
assert.equal(get('temporarily_closed','').t,'Temporarily closed');
assert.ok(!get('temporarily_closed','').open);
assert.equal(get('temporarily_closed','2027-unknown').k,'closed');
assert.equal(get('temporarily_closed','2027-02-30').k,'closed');
assert.equal(get('temporarily_closed','2027-01-06','2027-01-05').t,'Closed for a break until Jan 6');
assert.ok(get('temporarily_closed','2027-01-06','2027-01-06').open);
assert.equal(get('closed_for_season','Spring 2027').t,'Closed for the season (back Spring 2027)');
assert.equal(get('preorder_only','').t,'Pre-order only right now');
assert.ok(get('open','').open);
"""
    subprocess.run([node, "-e", runner], check=True)
else:
    assert "Temporarily closed" in source, "text reopening behavior missing"
print("ok: temporary closures and visible closure notes")
