#!/usr/bin/env python3
"""Inject the shared top nav into built pages that contain <!-- site-nav -->.

Also adds Open Graph and Twitter share tags, including og:image, when
data/home-banner.json is present (Events builds only). Stays pulls the
page templates but not this script or the banner json, so its pages do
not inherit Events share URLs.

Edit scripts/site_nav.json to add houses or links. Runs after the other build steps.
"""
import html, json, pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
cfg = json.loads((ROOT / "scripts" / "site_nav.json").read_text(encoding="utf-8"))
# "houses" holds the first menu link (currently "This week", pointing to /#coming-up).
items = cfg["houses"] + cfg["links"]
SITE = "https://wolfeboroevents.com"
SITE_NAME = "Wolfeboro Events"


def share_tags():
    """Return the share-image meta block, or empty if this is not an Events build."""
    path = ROOT / "data" / "home-banner.json"
    if not path.is_file():
        return ""
    data = json.loads(path.read_text(encoding="utf-8"))
    stem = data["stem"]
    directory = data.get("dir", "assets/home").strip("/")
    og_name = "%s-og.jpg" % stem
    og_path = ROOT / directory / og_name
    if not og_path.is_file():
        sys.exit("missing share crop %s (run scripts/prepare_home_banner.py first)" % og_path.relative_to(ROOT))
    caption = data["caption"].strip()
    low = " ".join((caption, stem, directory, og_name)).lower()
    if "photo by" in low or "credit" in low:
        sys.exit("home banner caption and filenames should not include a photo credit")
    url = html.escape("%s/%s/%s" % (SITE, directory, og_name), quote=True)
    alt = html.escape(caption, quote=True)
    return (
        '  <meta property="og:image" content="%s" />\n'
        '  <meta property="og:image:width" content="1200" />\n'
        '  <meta property="og:image:height" content="630" />\n'
        '  <meta property="og:image:alt" content="%s" />\n'
        '  <meta property="og:site_name" content="%s" />\n'
        '  <meta name="twitter:card" content="summary_large_image" />\n'
        '  <meta name="twitter:image" content="%s" />\n'
    ) % (url, alt, html.escape(SITE_NAME, quote=True), url)


def inject_share(text, tags, here):
    if not tags:
        return text, False
    if 'property="og:image"' in text:
        return text, False
    if re.search(r'<meta property="og:url"', text):
        return re.sub(r'(<meta property="og:url"[^>]*/?>\n?)', r"\1" + tags, text, count=1), True
    title_m = re.search(r"<title>(.*?)</title>", text, re.S)
    desc_m = re.search(r'<meta name="description" content="([^"]*)"', text)
    title = title_m.group(1).strip() if title_m else SITE_NAME
    desc = desc_m.group(1) if desc_m else ""
    page_url = SITE + here
    basic = (
        '  <meta property="og:title" content="%s" />\n'
        '  <meta property="og:description" content="%s" />\n'
        '  <meta property="og:type" content="website" />\n'
        '  <meta property="og:url" content="%s" />\n'
    ) % (title, desc, html.escape(page_url, quote=True))
    block = basic + tags
    if re.search(r'<link rel="canonical"', text):
        return re.sub(r'(<link rel="canonical"[^>]*/?>\n?)', r"\1" + block, text, count=1), True
    if desc_m:
        return re.sub(r'(<meta name="description"[^>]*/?>\n?)', r"\1" + block, text, count=1), True
    if title_m:
        return re.sub(r"(</title>\n?)", r"\1" + block, text, count=1), True
    return text, False


tags = share_tags()

for rel, here in cfg["pages"].items():
    page = ROOT / rel
    if not page.exists():
        continue
    links = "".join(
        '<a href="%s"%s>%s</a>' % (html.escape(i["href"]), ' aria-current="page"' if i["href"] == here else "", html.escape(i["label"]))
        for i in items)
    nav_html = '<nav class="nav-links" aria-label="Site">%s</nav>' % links
    text = page.read_text(encoding="utf-8")
    notes = []
    if "<!-- site-nav -->" in text:
        text = text.replace("<!-- site-nav -->", nav_html)
        notes.append("nav")
    elif '<nav class="nav-links" aria-label="Site">' in text:
        text = re.sub(r'<nav class="nav-links" aria-label="Site">.*?</nav>', nav_html, text)
        notes.append("nav")
    text, added = inject_share(text, tags, here)
    if added:
        notes.append("og")
    if notes:
        page.write_text(text, encoding="utf-8")
        print("%s: %s" % (rel, ", ".join(notes)))
