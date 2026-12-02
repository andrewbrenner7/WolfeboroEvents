#!/usr/bin/env python3
"""Turn a downloaded photo into the small base64 source the Outdoors page builds from.

  python3 scripts/prepare_outdoor_photo.py /path/photo.jpg --id abenaki-tower [--fx 0.5 --fy 0.5]

Crops to 3:2 around the focal point (fx, fy are 0 to 1 from the left and top), scales to
1200x800 at most, and writes data/outdoors-photos/<id>.b64 (a JPEG, base64). The binary
images themselves are made at build time by scripts/build_outdoors.py, the same way the
home banner is, so no image files go into git. Then add a "photo" entry to the item in
data/outdoors.json (alt text and the license and attribution details).
"""
import argparse
import base64
import io
import pathlib
import sys

from PIL import Image, ImageOps

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "outdoors-photos"

ap = argparse.ArgumentParser()
ap.add_argument("src")
ap.add_argument("--id", required=True)
ap.add_argument("--fx", type=float, default=0.5)
ap.add_argument("--fy", type=float, default=0.5)
ap.add_argument("--quality", type=int, default=70)
a = ap.parse_args()

im = ImageOps.exif_transpose(Image.open(a.src)).convert("RGB")
w, h = im.size
target = 3 / 2
if w / h > target:
    cw, ch = int(round(h * target)), h
else:
    cw, ch = w, int(round(w / target))
x = int(round(min(max(a.fx * w - cw / 2, 0), w - cw)))
y = int(round(min(max(a.fy * h - ch / 2, 0), h - ch)))
im = im.crop((x, y, x + cw, y + ch))
if cw > 1200:
    im = im.resize((1200, 800), Image.LANCZOS)
buf = io.BytesIO()
im.save(buf, "JPEG", quality=a.quality, optimize=True, progressive=True)
OUT.mkdir(parents=True, exist_ok=True)
(OUT / (a.id + ".b64")).write_text(base64.b64encode(buf.getvalue()).decode("ascii") + "\n")
print("%s: %dx%d, %d KB jpeg, %d KB base64" % (a.id, im.size[0], im.size[1], len(buf.getvalue()) // 1024, len(buf.getvalue()) * 4 // 3 // 1024))
