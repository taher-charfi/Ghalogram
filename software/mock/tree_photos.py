"""Synthetic orchard photos for demos, tests and documentation screenshots (no real camera needed).

    python tree_photos.py OUT_DIR [count]

Writes tree_00.jpg … (a whole citrus tree in its row) and close_00.jpg … (a close view of part of a
canopy). They go through the real upload and analysis path like photos taken in the field.
"""
from __future__ import annotations

import math
import random
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

W, H = 1200, 1600


def _sky_ground(d: ImageDraw.ImageDraw, rng: random.Random, horizon: int):
    for y in range(horizon):                                     # morning sky
        t = y / horizon
        d.line([(0, y), (W, y)], fill=(int(150 + 70 * t), int(195 + 40 * t), int(235 - 10 * t)))
    for y in range(horizon, H):                                  # soil and grass between rows
        t = (y - horizon) / (H - horizon)
        d.line([(0, y), (W, y)], fill=(int(120 - 40 * t), int(110 - 30 * t), int(70 - 25 * t)))
    for _ in range(900):
        x, y = rng.randrange(W), rng.randrange(horizon + 20, H)
        g = rng.randint(70, 130)
        d.line([(x, y), (x + rng.randint(-6, 6), y - rng.randint(6, 18))], fill=(40, g, 35), width=2)


def _leaves(d, rng, cx, cy, rx, ry, n, size):
    for _ in range(n):
        a, r = rng.uniform(0, 2 * math.pi), math.sqrt(rng.random())
        x, y = cx + math.cos(a) * r * rx, cy + math.sin(a) * r * ry
        s = rng.uniform(size * .6, size * 1.3)
        g = rng.randint(70, 150)
        d.ellipse((x - s, y - s * .6, x + s, y + s * .6), fill=(int(g * .35), g, int(g * .3)))


def _fruit(d, rng, cx, cy, rx, ry, n, size):
    for _ in range(n):
        a, r = rng.uniform(0, 2 * math.pi), math.sqrt(rng.random()) * .92
        x, y = cx + math.cos(a) * r * rx, cy + math.sin(a) * r * ry
        s = rng.uniform(size * .8, size * 1.15)
        base = (rng.randint(225, 250), rng.randint(110, 160), rng.randint(10, 40))
        d.ellipse((x - s, y - s, x + s, y + s), fill=base)
        d.ellipse((x - s * .45, y - s * .55, x - s * .05, y - s * .15), fill=(255, 205, 120))   # highlight


def tree_photo(seed: int) -> Image.Image:
    rng = random.Random(seed)
    im = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(im)
    horizon = int(H * 0.42)
    _sky_ground(d, rng, horizon)
    for k, (bx, sc) in enumerate([(-150, .55), (W + 150, .55)]):   # neighbour trees in the row
        _leaves(d, rng, bx, horizon - 10, 330 * sc * 2, 260 * sc * 2, 900, 26 * sc)
    d.rectangle((W // 2 - 38, int(H * .62), W // 2 + 38, int(H * .86)), fill=(96, 70, 45))
    cx, cy, rx, ry = W // 2, int(H * .45), rng.randint(450, 520), rng.randint(390, 450)
    _leaves(d, rng, cx, cy, rx, ry, 4200, 26)
    _fruit(d, rng, cx, cy, rx, ry, rng.randint(140, 260), 21)
    _leaves(d, rng, cx, cy, rx * .95, ry * .95, 700, 22)            # some fruit hidden behind leaves
    return im.filter(ImageFilter.GaussianBlur(0.6))


def close_photo(seed: int) -> Image.Image:
    rng = random.Random(seed + 1000)
    im = Image.new("RGB", (W, H), (40, 90, 40))
    d = ImageDraw.Draw(im)
    _leaves(d, rng, W / 2, H / 2, W * .75, H * .75, 2600, 60)
    _fruit(d, rng, W / 2, H / 2, W * .6, H * .6, rng.randint(25, 45), 70)
    _leaves(d, rng, W / 2, H / 2, W * .7, H * .7, 260, 55)
    return im.filter(ImageFilter.GaussianBlur(0.8))


if __name__ == "__main__":
    out = Path(sys.argv[1])
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 8
    out.mkdir(parents=True, exist_ok=True)
    for i in range(n):
        for name, im in ((f"tree_{i:02d}.jpg", tree_photo(i)), (f"close_{i:02d}.jpg", close_photo(i))):
            im.thumbnail((720, 960))
            im.save(out / name, quality=80)
    print(f"{2 * n} photos in {out}")
