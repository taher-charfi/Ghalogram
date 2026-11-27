"""Photo analysis: one photo per tree (walking count) or per drawn part (close sweep).

REAL DETECTOR (detector.py, the team's YOLO11n) when the model file is present:
  - walking photo: every detected orange is counted; its place on the photo gives the part of the tree
    (centre of the canopy = alley face, both sides = the faces turned to the neighbours in the row;
    top / middle / bottom thirds = high / mid / low);
  - close photo of a drawn part: the oranges found, their colour (green / turning / ripe) and their
    relative size;
  - blur: variance of the Laplacian, a sharp photo has strong edges.
  What one photo cannot give without a depth camera is kept from the variety's reference values, and said
  here: diameters in mm (sizes on the photo are relative, scaled to the variety's mean diameter), the
  canopy's size in metres and the occlusion estimate. Damage and radar are not detected (zero).

DEMO ANALYSER (no model file, or the tests): random but plausible figures derived from the photo's SHA-256
(the same photo always gives the same result), marked "analyse démo" on the photo.
Both keep the same output shape (the data contract's `tree_observed` / `sweep_result` fields).
"""
from __future__ import annotations

import io
import math
import random
from dataclasses import dataclass

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps, UnidentifiedImageError

from .detector import Box, get_detector

FONT = Path(__file__).resolve().parent.parent / "pdf_assets" / "Poppins-SemiBold.ttf"

MODEL_ID = "demo-random-v0"
MAX_SIDE = 1600          # stored photos are downscaled to this
ANNOTATED_SIDE = 1100

PARTS = [(f, l) for f in ("alley", "row") for l in ("low", "mid", "high")]
PART_SHARE = {"alley": 0.55, "row": 0.45}
LEVEL_SHARE = {"low": 0.30, "mid": 0.45, "high": 0.25}
WALK_DETECT = {  # share of the fruit a walking photo sees, per part (same model as software/mock)
    ("alley", "low"): 0.62, ("alley", "mid"): 0.57, ("alley", "high"): 0.44,
    ("row", "low"): 0.36, ("row", "mid"): 0.31, ("row", "high"): 0.24,
}
CLOSE_DETECT = 0.95
VARIETY = {   # mean fruit per tree, mean diameter (mm)
    "Maltaise demi-sanguine": (540, 70.5), "Thomson navel": (430, 76.0), "Clementine": (900, 56.5),
}


class PhotoError(ValueError):
    """The upload is not a usable photo."""


@dataclass
class Analysis:
    kind: str                # "tree" or "sweep"
    data: dict               # contract fields for tree_observed / sweep_result
    original_jpeg: bytes
    annotated_jpeg: bytes
    width: int
    height: int


def load_photo(raw: bytes) -> Image.Image:
    try:
        im = Image.open(io.BytesIO(raw))
        im = ImageOps.exif_transpose(im).convert("RGB")
    except (UnidentifiedImageError, OSError) as e:
        raise PhotoError("the file is not a photo (JPEG, PNG or WebP expected)") from e
    if min(im.size) < 160:
        raise PhotoError("the photo is too small")
    im.thumbnail((MAX_SIDE, MAX_SIDE))
    return im


def _jpeg(im: Image.Image, q: int = 86) -> bytes:
    b = io.BytesIO()
    im.save(b, "JPEG", quality=q, optimize=True)
    return b.getvalue()


def _hist(diams: list[float]) -> dict:
    h = [0] * 14
    for d in diams:
        h[min(13, max(0, int((d - 40) // 5)))] += 1
    return {"min_mm": 40, "bin_mm": 5, "counts": h}


def _detect_tree(rng: random.Random, variety: str) -> dict:
    mean_fruit, mean_d = VARIETY.get(variety, VARIETY["Maltaise demi-sanguine"])
    fruit = max(40, rng.gauss(mean_fruit, mean_fruit * 0.28))
    parts = {}
    for f, l in PARTS:
        true_part = fruit * PART_SHARE[f] * LEVEL_SHARE[l]
        parts[f"{f}_{l}"] = max(0, round(true_part * WALK_DETECT[(f, l)] * rng.gauss(1, 0.12)))
    walk = sum(parts.values())
    seen_diams = [rng.gauss(mean_d, 6.0) for _ in range(min(walk, 300))]
    return {
        "walk_count": walk,
        "parts": parts,
        "diam_hist": _hist(seen_diams),
        "canopy": {"height_m": round(rng.uniform(2.8, 4.3), 2), "width_m": round(rng.uniform(2.6, 4.0), 2),
                   "volume_m3": round(rng.uniform(14, 36), 1)},
        "quality": {"blur_ratio": round(rng.uniform(0.01, 0.07), 3), "speed_mps": 0.0, "frames": 1,
                    "occlusion_est": round(rng.uniform(0.35, 0.6), 2)},
    }


def _detect_sweep(rng: random.Random, variety: str, face: str, level: str, walk_count_part: int) -> dict:
    _, mean_d = VARIETY.get(variety, VARIETY["Maltaise demi-sanguine"])
    detect = WALK_DETECT.get((face, level), 0.45)
    close = max(walk_count_part, round(walk_count_part / detect * CLOSE_DETECT * rng.gauss(1, 0.08)))
    diams = [round(rng.gauss(mean_d, 6.0), 1) for _ in range(close)]
    ripe = rng.uniform(0.3, 0.55)
    turning = rng.uniform(0.2, 0.35)
    n_ripe, n_turn = round(close * ripe), round(close * turning)
    dmg = {k: rng.randint(0, max(1, close // 40)) for k in ("scar", "rot", "pest", "sunburn")}
    flags = rng.randint(0, 5)
    confirmed = rng.randint(0, flags)
    return {
        "part": {"face": face, "level": level},
        "close_count": close,
        "walk_count_part": walk_count_part,
        "diameters_mm": diams,
        "ripeness": {"green": close - n_ripe - n_turn, "turning": n_turn, "ripe": n_ripe},
        "damage": {"count": sum(dmg.values()), "types": dmg},
        "radar": {"flags": flags, "confirmed": confirmed, "radar_only": flags - confirmed},
        "coverage_pct": 100.0,
        "duration_s": round(rng.uniform(25, 60), 1),
        "fan_used": True,
    }


def _orange_blobs(im: Image.Image) -> list[tuple[float, float, float]]:
    """Orange-coloured blobs (centre x, y and radius, as fractions of the image): a colour stand-in for the
    detector, so the demo circles land on visible fruit when there is some."""
    small = im.copy()
    small.thumbnail((200, 200))
    sw, sh = small.size
    px = small.load()
    mask = [[False] * sw for _ in range(sh)]
    for y in range(sh):
        for x in range(sw):
            r, g, b = px[x, y]
            mask[y][x] = r > 170 and 70 < g < 200 and b < 110 and r - g > 35 and r - b > 110
    seen, blobs = set(), []
    for y in range(sh):
        for x in range(sw):
            if not mask[y][x] or (x, y) in seen:
                continue
            stack, pts = [(x, y)], []
            seen.add((x, y))
            while stack:
                cx, cy = stack.pop()
                pts.append((cx, cy))
                for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                    if 0 <= nx < sw and 0 <= ny < sh and mask[ny][nx] and (nx, ny) not in seen:
                        seen.add((nx, ny))
                        stack.append((nx, ny))
            if len(pts) >= 3:
                mx = sum(p[0] for p in pts) / len(pts)
                my = sum(p[1] for p in pts) / len(pts)
                blobs.append(((mx + .5) / sw, (my + .5) / sh, math.sqrt(len(pts) / math.pi) / sw))
    return blobs


def _annotate(im: Image.Image, rng: random.Random, n: int, title: str) -> bytes:
    a = im.copy()
    a.thumbnail((ANNOTATED_SIDE, ANNOTATED_SIDE))
    w, h = a.size
    d = ImageDraw.Draw(a, "RGBA")
    ring = (255, 255, 255, 235)
    blobs = _orange_blobs(im)
    if len(blobs) >= 5:            # circle the fruit visible on the photo
        for fx, fy, fr in blobs[:150]:
            x, y, r = fx * w, fy * h, max(8, fr * w * 1.35)
            d.ellipse((x - r, y - r, x + r, y + r), outline=ring, width=max(2, round(r / 5)))
    else:                          # nothing fruit-coloured: spread the demo detections over the canopy
        r = max(7, round(min(w, h) * 0.022))
        cx, cy = w / 2, h * 0.47
        for _ in range(min(n, 90)):
            ang, rad = rng.uniform(0, 2 * math.pi), math.sqrt(rng.random())
            x = cx + math.cos(ang) * rad * w * 0.38
            y = cy + math.sin(ang) * rad * h * 0.36
            d.ellipse((x - r, y - r, x + r, y + r), outline=(242, 140, 40, 255), width=max(2, r // 4))
    _banner(d, w, h, title)
    return _jpeg(a, 82)


def _banner(d: ImageDraw.ImageDraw, w: int, h: int, title: str) -> None:
    bar = max(34, round(h * 0.075))
    d.rectangle((0, 0, w, bar), fill=(11, 69, 39, 215))
    size = round(bar * 0.46)
    try:
        font = ImageFont.truetype(str(FONT), size)
        while size > 10 and d.textlength(title, font=font) > w - bar:     # fit the banner
            size -= 1
            font = ImageFont.truetype(str(FONT), size)
    except OSError:
        font = ImageFont.load_default()
    d.text((round(bar * 0.4), round(bar * 0.24)), title, fill=(255, 255, 255, 255), font=font)


# ---------------------------------------------------------------- real detector
BLUR_LAPLACIAN_VAR = 30.0      # below this, the photo is counted as blurred (on a 800 px grey copy)


def blur_ratio(im: Image.Image) -> float:
    g = im.convert("L")
    g.thumbnail((800, 800))
    a = np.asarray(g, dtype=np.float32)
    lap = a[1:-1, :-2] + a[1:-1, 2:] + a[:-2, 1:-1] + a[2:, 1:-1] - 4 * a[1:-1, 1:-1]
    return 1.0 if float(lap.var()) < BLUR_LAPLACIAN_VAR else 0.0


def _frame(boxes: list[Box]) -> tuple[float, float, float, float]:
    """Canopy frame on the photo: the spread of the fruit when there is enough, else the whole photo."""
    if len(boxes) < 8:
        return 0.0, 0.0, 1.0, 1.0
    xs = sorted(b.cx for b in boxes)
    ys = sorted(b.cy for b in boxes)

    def q(v, f):
        return v[min(len(v) - 1, int(f * len(v)))]

    x0, x1, y0, y1 = q(xs, .03), q(xs, .97), q(ys, .03), q(ys, .97)
    return x0, y0, max(x1, x0 + 1e-3), max(y1, y0 + 1e-3)


def part_of(b: Box, frame) -> str:
    x0, y0, x1, y1 = frame
    u = min(1, max(0, (b.cx - x0) / (x1 - x0)))
    v = min(1, max(0, (b.cy - y0) / (y1 - y0)))
    face = "alley" if .2 <= u <= .8 else "row"
    level = "high" if v < 1 / 3 else "mid" if v < 2 / 3 else "low"
    return f"{face}_{level}"


def _diameters(boxes: list[Box], w: int, h: int, mean_d: float) -> list[float]:
    """Relative sizes on the photo, scaled to the variety's mean diameter (no depth: no absolute size)."""
    px = [((b.x1 - b.x0) * w + (b.y1 - b.y0) * h) / 2 for b in boxes]
    if not px:
        return []
    med = sorted(px)[len(px) // 2] or 1
    return [round(min(110, max(40, mean_d * p / med)), 1) for p in px]


def _ripeness(im: Image.Image, boxes: list[Box]) -> dict:
    """Colour of the centre of each fruit: hue under 48 deg ripe (red to orange-yellow), under 62 deg turning
    (yellow-green), else green. A rough cue: the light of the hour shifts the hue (measured on the team's
    "Oranges in the field" photos: ripe fruit sits around 35-45 deg in cloudy light)."""
    hsv = np.asarray(im.convert("HSV"), dtype=np.float32)
    h, w = hsv.shape[:2]
    out = {"green": 0, "turning": 0, "ripe": 0}
    for b in boxes:
        cx, cy = b.cx * w, b.cy * h
        r = max(1, (b.x1 - b.x0) * w / 4)
        patch = hsv[int(max(0, cy - r)):int(cy + r) + 1, int(max(0, cx - r)):int(cx + r) + 1, 0]
        hue = float(np.median(patch)) * 360 / 255 if patch.size else 30
        if hue > 300:                      # reds wrap around 0 deg
            hue -= 360
        out["ripe" if hue < 48 else "turning" if hue < 62 else "green"] += 1
    return out


def _model_tree(im: Image.Image, boxes: list[Box], rng: random.Random, variety: str) -> dict:
    _, mean_d = VARIETY.get(variety, VARIETY["Maltaise demi-sanguine"])
    frame = _frame(boxes)
    parts = {f"{f}_{l}": 0 for f, l in PARTS}
    for b in boxes:
        parts[part_of(b, frame)] += 1
    return {
        "walk_count": len(boxes),
        "parts": parts,
        "diam_hist": _hist(_diameters(boxes, im.width, im.height, mean_d)),
        "canopy": {"height_m": round(rng.uniform(2.8, 4.3), 2), "width_m": round(rng.uniform(2.6, 4.0), 2),
                   "volume_m3": round(rng.uniform(14, 36), 1)},
        "quality": {"blur_ratio": blur_ratio(im), "speed_mps": 0.0, "frames": 1,
                    "occlusion_est": round(rng.uniform(0.35, 0.6), 2)},
    }


def _model_sweep(im: Image.Image, boxes: list[Box], variety: str, face: str, level: str,
                 walk_count_part: int) -> dict:
    _, mean_d = VARIETY.get(variety, VARIETY["Maltaise demi-sanguine"])
    return {
        "part": {"face": face, "level": level},
        "close_count": len(boxes),
        "walk_count_part": walk_count_part,
        "diameters_mm": _diameters(boxes, im.width, im.height, mean_d),
        "ripeness": _ripeness(im, boxes),
        "damage": {"count": 0, "types": {"scar": 0, "rot": 0, "pest": 0, "sunburn": 0}},
        "radar": {"flags": 0, "confirmed": 0, "radar_only": 0},
        "coverage_pct": 100.0,
        "duration_s": 0.0,
        "fan_used": False,
    }


def _annotate_boxes(im: Image.Image, boxes: list[Box], title: str) -> bytes:
    a = im.copy()
    a.thumbnail((ANNOTATED_SIDE, ANNOTATED_SIDE))
    w, h = a.size
    d = ImageDraw.Draw(a, "RGBA")
    for b in boxes:
        x, y = b.cx * w, b.cy * h
        r = max(6, ((b.x1 - b.x0) * w + (b.y1 - b.y0) * h) / 4 * 1.15)
        d.ellipse((x - r, y - r, x + r, y + r), outline=(255, 255, 255, 235), width=max(2, round(r / 5)))
    _banner(d, w, h, title)
    return _jpeg(a, 82)


def analyze(raw: bytes, sha256: str, kind: str, variety: str, face: str = "", level: str = "",
            walk_count_part: int = 0) -> Analysis:
    im = load_photo(raw)
    rng = random.Random(int(sha256[:16], 16))
    if kind not in ("tree", "sweep"):
        raise PhotoError("kind must be 'tree' or 'sweep'")
    if kind == "sweep" and (face not in ("alley", "row") or level not in ("low", "mid", "high")):
        raise PhotoError("a sweep photo needs the drawn part (face and level)")
    det = get_detector()
    if det is not None:
        boxes = det.detect(im, tiles=kind == "tree")
        if kind == "tree":
            data = _model_tree(im, boxes, rng, variety)
            title = f"Ghalogram · {len(boxes)} fruits vus"
        else:
            data = _model_sweep(im, boxes, variety, face, level, max(0, walk_count_part))
            title = f"Ghalogram · {len(boxes)} fruits de près"
        data["model"] = det.model_id
        return Analysis(kind=kind, data=data, original_jpeg=_jpeg(im),
                        annotated_jpeg=_annotate_boxes(im, boxes, title), width=im.width, height=im.height)
    # demo analyser
    if kind == "tree":
        data = _detect_tree(rng, variety)
        n, title = data["walk_count"], f"Ghalogram · {data['walk_count']} fruits vus · analyse démo"
    else:
        data = _detect_sweep(rng, variety, face, level, max(0, walk_count_part))
        n, title = data["close_count"], f"Ghalogram · {data['close_count']} fruits de près · analyse démo"
    data["model"] = MODEL_ID
    return Analysis(kind=kind, data=data, original_jpeg=_jpeg(im), annotated_jpeg=_annotate(im, rng, n, title),
                    width=im.width, height=im.height)
