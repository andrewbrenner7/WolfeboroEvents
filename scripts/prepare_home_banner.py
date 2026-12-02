#!/usr/bin/env python3
"""Make the sized home-banner images from a source photo.

Writes 800, 1600 and 2400-wide WebP and JPEG files into assets/home/
with no extra metadata, plus a 1200x630 JPEG share crop named
{stem}-og.jpg (used for Open Graph and Twitter link previews). After
running this, update data/home-banner.json (stem, caption, alt, width,
height) if the stem or caption changed, then rebuild the site. The
share crop filename follows the stem, so a seasonal swap updates the
preview image automatically.

Default source is data/home-banner-source.b64 (a metadata-free JPEG,
base64-encoded so it can be kept in git as text). You can also pass a
photo path for a local swap:

  python3 scripts/prepare_home_banner.py /path/to/photo.jpg --stem a-place-and-date
"""
import argparse, base64, io, json, sys, tempfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
WIDTHS = (800, 1600, 2400)
OG_SIZE = (1200, 630)
OG_MAX_BYTES = 300 * 1024
DEFAULT_B64 = ROOT / "data" / "home-banner-source.b64"
DEFAULT_JSON = ROOT / "data" / "home-banner.json"


def load_stem(explicit):
    if explicit:
        return explicit
    data = json.loads(DEFAULT_JSON.read_text(encoding="utf-8"))
    return data["stem"]


def open_source(source):
    if source is None:
        if not DEFAULT_B64.is_file():
            sys.exit("missing %s (or pass a photo path)" % DEFAULT_B64)
        raw = base64.b64decode(DEFAULT_B64.read_text())
        tmp = Path(tempfile.mkstemp(suffix=".jpg")[1])
        tmp.write_bytes(raw)
        return tmp, True
    path = Path(source)
    if not path.is_file():
        sys.exit("source photo not found: %s" % path)
    return path, False


def assert_clean(path):
    check = Image.open(path)
    if check.getexif() or check.info.get("exif") or check.info.get("comment") or check.info.get("xmp"):
        sys.exit("metadata remained on %s: %s" % (path.name, list(check.info.keys())))


def cover_crop(im, tw, th):
    """Center-crop to the target aspect, then resize."""
    ow, oh = im.size
    target = tw / th
    if ow / oh > target:
        nw = max(1, round(oh * target))
        left = (ow - nw) // 2
        box = (left, 0, left + nw, oh)
    else:
        nh = max(1, round(ow / target))
        top = (oh - nh) // 2
        box = (0, top, ow, top + nh)
    return im.crop(box).resize((tw, th), Image.Resampling.LANCZOS)


def write_og(im, outdir, stem):
    tw, th = OG_SIZE
    cropped = cover_crop(im, tw, th)
    path = outdir / ("%s-og.jpg" % stem)
    payload = None
    used_q = None
    for q in (85, 82, 80, 78, 75, 72, 70):
        buf = io.BytesIO()
        cropped.save(buf, format="JPEG", quality=q, optimize=True, progressive=True)
        data = buf.getvalue()
        if len(data) <= OG_MAX_BYTES or q == 70:
            payload = data
            used_q = q
            if len(data) <= OG_MAX_BYTES:
                break
    if len(payload) > OG_MAX_BYTES:
        sys.exit("share crop %s is %d bytes (over about 300KB even at quality 70)" % (path.name, len(payload)))
    path.write_bytes(payload)
    assert_clean(path)
    check = Image.open(path)
    if check.size != OG_SIZE:
        sys.exit("share crop %s is %sx%s, expected %sx%s" % (path.name, check.size[0], check.size[1], tw, th))
    print("  wrote %s (%dx%d, %d bytes, quality %d)" % (path.name, tw, th, path.stat().st_size, used_q))
    return path


def main():
    p = argparse.ArgumentParser()
    p.add_argument("source", nargs="?", help="Optional photo path. Default: data/home-banner-source.b64")
    p.add_argument("--stem", help="Filename stem, for example main-street-tree-2026-12")
    p.add_argument("--outdir", default=str(ROOT / "assets" / "home"))
    args = p.parse_args()
    stem = load_stem(args.stem)
    if any(s in stem.lower() for s in ("andrew", "brenner", "photo-by", "photoby")):
        sys.exit("stem should be a place and date, with no personal name")
    src, cleanup = open_source(args.source)
    try:
        im = Image.open(src)
        im = im.convert("RGB")
        ow, oh = im.size
        outdir = Path(args.outdir)
        outdir.mkdir(parents=True, exist_ok=True)
        print("source %dx%d -> %s" % (ow, oh, outdir))
        for w in WIDTHS:
            h = max(1, round(oh * w / ow))
            resized = im.resize((w, h), Image.Resampling.LANCZOS)
            webp = outdir / ("%s-%d.webp" % (stem, w))
            jpg = outdir / ("%s-%d.jpg" % (stem, w))
            resized.save(webp, format="WEBP", quality=82, method=6)
            resized.save(jpg, format="JPEG", quality=85, optimize=True, progressive=True)
            for f in (webp, jpg):
                assert_clean(f)
            print("  wrote %s and %s (%dx%d)" % (webp.name, jpg.name, w, h))
        write_og(im, outdir, stem)
        print("Banner json width/height should be %d x %d (the 2400-wide size)." % (2400, max(1, round(oh * 2400 / ow))))
    finally:
        if cleanup:
            src.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
