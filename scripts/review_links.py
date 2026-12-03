"""Review links shown under the phone number on each Places to Eat card (scripts/build_restaurants.py).

Data: data/restaurants.json, per place, "reviews": {"google": url, "yelp": url, "tripadvisor": url}.
A platform is listed only when the place has a URL for it, and a URL is only added to the data after the
listing was confirmed to be the right Wolfeboro NH place with at least one review. Nothing is greyed out:
a missing platform is simply absent, and a card with no platform shows no Reviews line at all.
No star ratings, counts, embeds or API calls.

To switch Tripadvisor off everywhere, set SHOW_TRIPADVISOR = False below (one line, then rebuild)."""
import html
from urllib.parse import urlparse

SHOW_TRIPADVISOR = True

PLATFORMS = (("google", "Google"), ("yelp", "Yelp"), ("tripadvisor", "Tripadvisor"))

def _ok(key, url):
    u = urlparse(url)
    if u.scheme != "https" or not u.netloc: return False
    h = u.netloc.lower(); p = u.path
    if key == "google":
        return ((h in ("www.google.com", "google.com") and p.startswith("/maps"))
                or (h == "maps.google.com") or (h == "goo.gl" and p.startswith("/maps")))
    if key == "yelp":
        return h in ("www.yelp.com", "yelp.com") and p.startswith("/biz/")
    if key == "tripadvisor":
        return h in ("www.tripadvisor.com", "tripadvisor.com") and "/Restaurant_Review-" in p
    return False

def validate(places):
    """Fail the build on an unknown platform key, a non-https URL, or a URL off the expected domain."""
    known = {k for k, _ in PLATFORMS}
    for r in places:
        for k, url in (r.get("reviews") or {}).items():
            assert k in known, "unknown review platform %r for %s" % (k, r["id"])
            assert isinstance(url, str) and url.startswith("https://"), "review URL for %s/%s must be https" % (r["id"], k)
            assert _ok(k, url), "review URL for %s/%s is not on the expected domain: %s" % (r["id"], k, url)

def line_html(r):
    """The <p class="rs-reviews"> line for one place, or "" when no platform qualifies."""
    rv = r.get("reviews") or {}
    links = []
    for k, label in PLATFORMS:
        if k == "tripadvisor" and not SHOW_TRIPADVISOR: continue
        if rv.get(k): links.append('<a href="%s" target="_blank" rel="noopener">%s</a>' % (html.escape(rv[k]), label))
    if not links: return ""
    return '<p class="rs-reviews">Reviews: %s</p>' % " &middot; ".join(links)
