"""Crowns on the imagery: canopy around each grid point, crown size, suggested missing trees (improvement C),
and the per-tree vigour used for the vigour zones (zoning.py).

Image sources, in this order:
  1. an **orthophoto** uploaded for the orchard (drone image; `POST /operator/orchards/{code}/orthophoto` or
     `python -m app.cli orthophoto ...`), stored under MEDIA_DIR/orthophotos with its north/south/east/west
     bounds. This is the recommended source: recent, a few cm per pixel, taken with the owner's agreement and
     owned by whoever flew it, so it may be analysed and kept;
  2. the satellite tiles the server already reads for the row detection (rows.fetch_canopy_image, setting
     IMAGERY_TILE_URL, Esri World Imagery by default; ~0.24-0.5 m per pixel, date unknown, read and discarded);
  3. none (IMAGERY_TILE_URL empty, offline, any error): `crowns.source = "none"`, nothing is suggested.
Google Maps imagery must NOT be analysed automatically: its terms of use forbid extracting data from the
imagery or using it outside a Google map, which is what an analysis does. The apps may show it as a
background for the operator's eyes only.

Method (per grid point):
  * canopy index ExG = 2G - R - B; canopy pixels = ExG above the Otsu threshold computed inside the outline
    (the image is first averaged down by an integer factor so that a crown window is at most ~25 px wide);
  * window = disc of radius R = 0.45 x min(row spacing, tree spacing) around the point, i.e. inside the tree's
    own cell (neighbouring crowns are not counted);
  * cover c = share of canopy pixels in the disc (0-1) -> `vigour`; crown diameter = 2 R sqrt(c), the
    diameter of a disc with the same canopy area -> `crown_m`;
  * suggested missing tree: c < min(0.15, 0.35 x median cover of the orchard). The relative part keeps young
    orchards (small crowns everywhere) from being flagged entirely. If the median cover is below 0.05 the
    imagery shows no crowns where the grid is (wrong grid, bare land, clouds): nothing is suggested.
Suggestions are never applied by the server: the operator confirms them, they then go into `removed`.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Callable

from .plane import Outline

WINDOW_FACTOR = 0.45
MISSING_ABS, MISSING_REL, MIN_MEDIAN = 0.15, 0.35, 0.05
MAX_WINDOW_PX = 25
MAX_TILE_PX = 1536
ORTHO_MAX_PX = 4096


@dataclass
class CanopyRaster:
    exg: "object"                                       # 2-D numpy array, larger = more canopy; row 0 = north
    m_per_px: float
    to_px: Callable[[float, float], tuple[float, float]]   # (lat, lon) -> (column, row) in pixels
    source: str                                         # "imagery" | "orthophoto"
    mask: "object | None" = None                        # True inside the orchard (threshold computed there)


def exg_of(rgb) -> "object":
    """ExG = 2G - R - B on an RGB array in 0-255 or 0-1."""
    import numpy as np

    a = np.asarray(rgb, dtype=float)
    if a.max() > 1.5:
        a = a / 255
    return 2 * a[..., 1] - a[..., 0] - a[..., 2]


def otsu(values) -> float:
    import numpy as np

    v = np.asarray(values, dtype=float).ravel()
    lo, hi = float(v.min()), float(v.max())
    if hi - lo < 1e-9:
        return hi
    hist, edges = np.histogram(v, bins=256, range=(lo, hi))
    p = hist / hist.sum()
    centres = (edges[:-1] + edges[1:]) / 2
    w0 = np.cumsum(p)
    mu = np.cumsum(p * centres)
    mt = mu[-1]
    w1 = 1 - w0
    with np.errstate(divide="ignore", invalid="ignore"):
        between = (mt * w0 - mu) ** 2 / (w0 * w1)
    between[~np.isfinite(between)] = 0
    return float(centres[int(np.argmax(between))])


def _downsample(a, f: int):
    import numpy as np

    if f <= 1:
        return a
    h, w = (a.shape[0] // f) * f, (a.shape[1] // f) * f
    return a[:h, :w].reshape(h // f, f, w // f, f).mean(axis=(1, 3))


def analyse(raster: CanopyRaster, trees: list[dict], row_spacing_m: float, tree_spacing_m: float) -> dict:
    """Adds `vigour` (cover 0-1) and `crown_m` to each analysed tree (in place) and returns the `crowns`
    summary: {source, suggested_removed, mean_crown_m, analysed, median_cover}."""
    import numpy as np

    radius_m = WINDOW_FACTOR * min(row_spacing_m, tree_spacing_m)
    f = max(1, math.ceil(radius_m / raster.m_per_px / MAX_WINDOW_PX))
    exg = _downsample(np.asarray(raster.exg, dtype=float), f)
    mpp = raster.m_per_px * f
    mask = None
    if raster.mask is not None:
        mask = _downsample(np.asarray(raster.mask, dtype=float), f) > 0.5
    ref = exg[mask] if mask is not None and mask.sum() > 64 else exg
    canopy = exg > otsu(ref)
    r_px = radius_m / mpp
    rr = int(math.ceil(r_px))
    dy, dx = np.mgrid[-rr:rr + 1, -rr:rr + 1]
    keep = dx ** 2 + dy ** 2 <= r_px ** 2
    dy, dx = dy[keep], dx[keep]
    h, w = canopy.shape
    pts = [raster.to_px(t["lat"], t["lon"]) for t in trees]
    cols = np.array([int(round(p[0] / f)) for p in pts]) if pts else np.zeros(0, int)
    rows = np.array([int(round(p[1] / f)) for p in pts]) if pts else np.zeros(0, int)
    inside = (cols - rr >= 0) & (cols + rr < w) & (rows - rr >= 0) & (rows + rr < h)
    covers = np.full(len(trees), np.nan)
    if inside.any():
        idx = np.nonzero(inside)[0]
        covers[idx] = canopy[rows[idx, None] + dy[None, :], cols[idx, None] + dx[None, :]].mean(axis=1)
    analysed = [i for i in range(len(trees)) if not math.isnan(covers[i])]
    out = {"source": raster.source, "suggested_removed": [], "mean_crown_m": None, "analysed": len(analysed),
           "median_cover": None}
    if not analysed:
        return out
    med = float(np.median(covers[analysed]))
    out["median_cover"] = round(med, 3)
    thr = min(MISSING_ABS, MISSING_REL * med)
    crowns = []
    for i in analysed:
        c = float(covers[i])
        trees[i]["vigour"] = round(c, 3)
        trees[i]["crown_m"] = round(2 * radius_m * math.sqrt(c), 2)
        if med >= MIN_MEDIAN and c < thr:
            out["suggested_removed"].append(trees[i]["id"])
        else:
            crowns.append(trees[i]["crown_m"])
    if crowns:
        out["mean_crown_m"] = round(sum(crowns) / len(crowns), 2)
    return out


def row_vigour(trees: list[dict], exclude: set[str] = frozenset(), key: str = "vigour") -> dict[int, float]:
    """Mean `key` of each row's trees (suggested missing trees left out: they are not trees)."""
    acc: dict[int, list[float]] = {}
    for t in trees:
        if t.get(key) is not None and t.get("id") not in exclude:
            acc.setdefault(t["row"], []).append(t[key])
    return {r: sum(v) / len(v) for r, v in acc.items()}


# ---------------------------------------------------------------- sources
def _mask_for(outline: Outline, shape, to_px):
    import numpy as np
    from PIL import Image, ImageDraw

    ring = [to_px(*outline.plane.to_latlon(q)) for q in outline.outer]
    m = Image.new("1", (shape[1], shape[0]), 0)
    ImageDraw.Draw(m).polygon(ring, fill=1)
    return np.asarray(m, dtype=bool)


@lru_cache(maxsize=16)
def _tiles_cached(tile_url: str, lat0: float, lon0: float, ring: tuple, zoom: int, size_px: int):
    from .plane import LocalPlane, Outline as _O
    from .rows import fetch_canopy_image

    o = _O(LocalPlane(lat0, lon0), list(ring), [], 0.0)
    return fetch_canopy_image(o, tile_url, zoom=zoom, size_px=size_px)


def tiles_raster(outline: Outline, tile_url: str) -> CanopyRaster | None:
    """The satellite tiles around the whole outline, at the finest zoom (19, else 18, 17) that fits in
    MAX_TILE_PX pixels. None when the orchard is too large. Cached in memory (previews are redrawn often)."""
    extent = 2 * max(max(abs(x), abs(y)) for x, y in outline.outer) + 20
    lat = outline.plane.lat0
    for zoom in (19, 18, 17):
        mpp = 156_543.03392 * math.cos(math.radians(lat)) / 2 ** zoom
        size = int(math.ceil(extent / mpp))
        if size <= MAX_TILE_PX:
            break
    else:
        return None
    size += size % 2
    ring = tuple((round(x, 3), round(y, 3)) for x, y in outline.outer)
    exg, mpp, mask = _tiles_cached(tile_url, outline.plane.lat0, outline.plane.lon0, ring, zoom, size)
    n = exg.shape[0]
    plane = outline.plane

    def to_px(la, lo):
        x, y = plane.to_xy((la, lo))
        return n / 2 + x / mpp, n / 2 - y / mpp

    return CanopyRaster(exg, mpp, to_px, "imagery", mask)


# ---------------------------------------------------------------- orthophotos (drone images)
class OrthophotoError(ValueError):
    pass


def ortho_dir(media_dir: Path) -> Path:
    return Path(media_dir) / "orthophotos"


def _safe(code: str) -> str:
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in code)


def store_orthophoto(media_dir: Path, code: str, raw: bytes, north: float, south: float, east: float, west: float,
                     max_mb: float = 60, orchard_point: tuple[float, float] | None = None) -> dict:
    """Checks and stores an orthophoto (PNG/JPEG, north-up, bounds in degrees) for orchard `code`."""
    import io

    from PIL import Image

    if len(raw) > max_mb * 1024 * 1024:
        raise OrthophotoError(f"L'image dépasse {max_mb:g} Mo.")
    if not (-90 <= south < north <= 90 and -180 <= west < east <= 180):
        raise OrthophotoError("Limites invalides : il faut sud < nord et ouest < est (degrés).")
    if (north - south) * 111_320 > 5000 or (east - west) * 111_320 * math.cos(math.radians(north)) > 5000:
        raise OrthophotoError("L'image couvre plus de 5 km : envoyez une image du verger seul.")
    if orchard_point and not (south <= orchard_point[0] <= north and west <= orchard_point[1] <= east):
        raise OrthophotoError("L'image ne couvre pas le verger : vérifiez les limites nord/sud/est/ouest.")
    Image.MAX_IMAGE_PIXELS = 400_000_000
    try:
        img = Image.open(io.BytesIO(raw))
        fmt = img.format
        img.verify()
    except Exception:
        raise OrthophotoError("Fichier illisible : envoyez une image PNG ou JPEG.")
    if fmt not in ("PNG", "JPEG"):
        raise OrthophotoError("Format refusé : PNG ou JPEG seulement.")
    w, h = Image.open(io.BytesIO(raw)).size
    d = ortho_dir(media_dir)
    d.mkdir(parents=True, exist_ok=True)
    ext = ".png" if fmt == "PNG" else ".jpg"
    for old in d.glob(f"{_safe(code)}.*"):
        old.unlink()
    (d / f"{_safe(code)}{ext}").write_bytes(raw)
    meta = {"orchard": code, "file": f"{_safe(code)}{ext}", "width": w, "height": h,
            "bounds": {"north": north, "south": south, "east": east, "west": west},
            "m_per_px": round((north - south) * 111_320 / h, 4), "sha256": hashlib.sha256(raw).hexdigest()}
    (d / f"{_safe(code)}.json").write_text(json.dumps(meta), encoding="utf-8")
    _ortho_cached.cache_clear()
    return meta


def orthophoto_meta(media_dir: Path, code: str) -> dict | None:
    p = ortho_dir(media_dir) / f"{_safe(code)}.json"
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


@lru_cache(maxsize=4)
def _ortho_cached(path: str, sha: str):
    from PIL import Image

    Image.MAX_IMAGE_PIXELS = 400_000_000
    img = Image.open(path).convert("RGB")
    scale = min(1.0, ORTHO_MAX_PX / max(img.size))
    if scale < 1:
        img = img.resize((max(1, int(img.width * scale)), max(1, int(img.height * scale))), Image.BILINEAR)
    return exg_of(__import__("numpy").asarray(img)), scale


def orthophoto_raster(media_dir: Path, code: str, outline: Outline | None = None) -> CanopyRaster | None:
    meta = orthophoto_meta(media_dir, code)
    if meta is None:
        return None
    path = ortho_dir(media_dir) / meta["file"]
    if not path.exists():
        return None
    exg, _ = _ortho_cached(str(path), meta["sha256"])
    h, w = exg.shape
    b = meta["bounds"]

    def to_px(la, lo):
        return (lo - b["west"]) / (b["east"] - b["west"]) * w, (b["north"] - la) / (b["north"] - b["south"]) * h

    mpp = (b["north"] - b["south"]) * 111_320 / h
    mask = _mask_for(outline, exg.shape, to_px) if outline is not None else None
    return CanopyRaster(exg, mpp, to_px, "orthophoto", mask)
