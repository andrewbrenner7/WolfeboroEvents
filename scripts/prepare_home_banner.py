#!/usr/bin/env python3
"""Make the sized home-banner images from a source photo.

Writes 800, 1600 and 2400-wide WebP and JPEG files into assets/home/
with no extra metadata. After running this, update data/home-banner.json
(stem, caption, alt, width, height) if the stem or caption changed, then
rebuild the site.

Default source is data/home-banner-source.b64 (a metadata-free JPEG,
base64-encoded so it can be kept in git as text). You can also pass a
photo path for a local swap:

  python3 scripts/prepare_home_banner.py /path/to/photo.jpg --stem a-place-and-date
"""
import argparse, base64, json, sys, tempfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
WIDTHS = (800, 1600, 2400)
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
                check = Image.open(f)
                if check.getexif() or check.info.get("exif") or check.info.get("comment") or check.info.get("xmp"):
                    sys.exit("metadata remained on %s: %s" % (f.name, list(check.info.keys())))
            print("  wrote %s and %s (%dx%d)" % (webp.name, jpg.name, w, h))
        print("Banner json width/height should be %d x %d (the 2400-wide size)." % (2400, max(1, round(oh * 2400 / ow))))
    finally:
        if cleanup:
            src.unlink(missing_ok=True)

if __name__ == "__main__":
    main()
