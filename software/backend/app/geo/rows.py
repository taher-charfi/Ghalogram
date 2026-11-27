"""Row direction and spacings read from satellite imagery with a 2-D Fourier transform.

Trees planted on a grid give sharp peaks in the image spectrum: the distance of a peak from the centre
is the spacing, its angle the direction. The largest period is the distance between rows; the row
direction is perpendicular to its frequency vector. Proposed to the operator, who can always adjust.

Imagery: tiles in Web-Mercator XYZ layout (Esri World Imagery by default, see IMAGERY_TILE_URL). The
image is only read to compute three numbers; nothing is stored.
"""
from __future__ import annotations

import io
import math
import urllib.request
from dataclasses import dataclass

from .plane import Outline

MIN_PERIOD_M, MAX_PERIOD_M = 3.0, 14.0     # tree crowns give texture below 3 m; orchards are planted 4-12 m apart
MIN_CONFIDENCE = 0.35


@dataclass
class RowHint:
    bearing_deg: float
    row_spacing_m: float
    tree_spacing_m: float
    confidence: float             # 0-1; below MIN_CONFIDENCE the app does not propose the values
    offset_along_m: float = 0.0   # grid shift that puts the points on the crowns (best_offsets)
    offset_across_m: float = 0.0

    def as_dict(self):
        return {"bearing_deg": round(self.bearing_deg, 1), "row_spacing_m": round(self.row_spacing_m, 2),
                "tree_spacing_m": round(self.tree_spacing_m, 2), "confidence": round(self.confidence, 2),
                "offset_along_m": round(self.offset_along_m, 2), "offset_across_m": round(self.offset_across_m, 2),
                "usable": self.confidence >= MIN_CONFIDENCE}


def detect_rows(img, m_per_px: float, mask=None) -> RowHint:
    """`img`: 2-D array, larger = more canopy, row 0 = north edge. Square, ideally 256 or 512 px.
    `mask`: same shape, True inside the orchard; the rest is ignored (neighbouring fields, roads)."""
    import numpy as np

    a = np.asarray(img, dtype=float)
    n = min(a.shape)
    a = a[:n, :n]
    if mask is not None:
        m = np.asarray(mask, dtype=bool)[:n, :n]
        if m.sum() > 64:
            a = np.where(m, a - a[m].mean(), 0.0)
    else:
        a = a - a.mean()
    w = np.outer(np.hanning(n), np.hanning(n))
    F = np.fft.fftshift(np.abs(np.fft.fft2(a * w)))
    f = np.fft.fftshift(np.fft.fftfreq(n, d=m_per_px))
    FX, FY = np.meshgrid(f, -f)                         # cycles per metre, east / north (image rows go south)
    R = np.hypot(FX, FY)
    band = (R > 1 / MAX_PERIOD_M) & (R < 1 / MIN_PERIOD_M)
    if not band.any():
        return RowHint(0, 0, 0, 0)
    M = np.where(band, F, 0)
    k1 = np.unravel_index(np.argmax(M), M.shape)
    ang = np.arctan2(FY, FX)
    a1 = math.atan2(FY[k1], FX[k1])
    d = np.abs(((ang - a1 + math.pi / 2) % math.pi) - math.pi / 2)
    M2 = np.where(d > math.radians(30), M, 0)
    k2 = np.unravel_index(np.argmax(M2), M2.shape)
    peaks = sorted([(1 / R[k1], k1), (1 / R[k2], k2)], key=lambda p: -p[0])
    (p_row, kr), (p_tree, _) = peaks
    across = math.degrees(math.atan2(FX[kr], FY[kr])) % 180    # bearing of the across-row direction
    noise = float(np.median(M[band])) or 1e-9
    conf = float(min(1.0, F[kr] / (noise * 40)))
    return RowHint((across + 90) % 180, float(p_row), float(p_tree), conf)


def best_offsets(img, m_per_px: float, h: RowHint, mask=None, steps: int = 12) -> tuple[float, float]:
    """Shifts the grid (along, across) so its points fall on the crowns: tries steps x steps shifts within one
    spacing and keeps the one with the most canopy under the points. The image is centred on the plane origin."""
    import numpy as np

    a = np.asarray(img, dtype=float)
    n = a.shape[0]
    th = math.radians(h.bearing_deg % 180)
    u, v = (math.sin(th), math.cos(th)), (math.cos(th), -math.sin(th))
    half = n * m_per_px / 2
    ii = np.arange(-math.ceil(half / h.tree_spacing_m) - 1, math.ceil(half / h.tree_spacing_m) + 2)
    jj = np.arange(-math.ceil(half / h.row_spacing_m) - 1, math.ceil(half / h.row_spacing_m) + 2)
    I, J = np.meshgrid(ii, jj)
    best = (-math.inf, 0.0, 0.0)
    for sa in np.linspace(0, h.tree_spacing_m, steps, endpoint=False):
        for sb in np.linspace(0, h.row_spacing_m, steps, endpoint=False):
            A, B = sa + I * h.tree_spacing_m, sb + J * h.row_spacing_m
            x, y = A * u[0] + B * v[0], A * u[1] + B * v[1]
            px, py = np.round(n / 2 + x / m_per_px).astype(int), np.round(n / 2 - y / m_per_px).astype(int)
            ok = (px >= 0) & (px < n) & (py >= 0) & (py < n)
            if mask is not None:
                ok[ok] &= np.asarray(mask)[py[ok], px[ok]]
            if ok.sum() < 8:
                continue
            score = a[py[ok], px[ok]].mean()
            if score > best[0]:
                best = (score, float(sa), float(sb))
    wrap = lambda s, p: s - p if s > p / 2 else s                    # within half a spacing of the origin
    return wrap(best[1], h.tree_spacing_m), wrap(best[2], h.row_spacing_m)


# ---------------------------------------------------------------- imagery
def _tile_xy(lat: float, lon: float, z: int) -> tuple[float, float]:
    n = 2 ** z
    x = (lon + 180) / 360 * n
    y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
    return x, y


def fetch_canopy_image(outline: Outline, tile_url: str, zoom: int = 18, size_px: int = 512, timeout: float = 8.0):
    """Square image (canopy index ExG = 2G - R - B) centred on the outline, its metres per pixel, and the
    mask of the pixels inside the outline. Zoom 18 (~0.48 m/px) shows several tree periods in the window;
    at zoom 19 the crowns' own texture dominates the spectrum."""
    import numpy as np
    from PIL import Image, ImageDraw

    lat, lon = outline.plane.lat0, outline.plane.lon0
    fx, fy = _tile_xy(lat, lon, zoom)
    half = size_px / 2 / 256                            # in tiles
    tx0, tx1 = int(math.floor(fx - half)), int(math.floor(fx + half))
    ty0, ty1 = int(math.floor(fy - half)), int(math.floor(fy + half))
    mosaic = Image.new("RGB", ((tx1 - tx0 + 1) * 256, (ty1 - ty0 + 1) * 256))
    for tx in range(tx0, tx1 + 1):
        for ty in range(ty0, ty1 + 1):
            url = tile_url.format(z=zoom, x=tx, y=ty)
            req = urllib.request.Request(url, headers={"User-Agent": "ghalogram-server/0.1"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                mosaic.paste(Image.open(io.BytesIO(r.read())).convert("RGB"), ((tx - tx0) * 256, (ty - ty0) * 256))
    cx, cy = (fx - tx0) * 256, (fy - ty0) * 256
    crop = mosaic.crop((int(cx - size_px / 2), int(cy - size_px / 2), int(cx + size_px / 2), int(cy + size_px / 2)))
    rgb = np.asarray(crop, dtype=float) / 255
    exg = 2 * rgb[..., 1] - rgb[..., 0] - rgb[..., 2]
    m_per_px = 156_543.03392 * math.cos(math.radians(lat)) / 2 ** zoom
    ox, oy = cx - size_px / 2, cy - size_px / 2
    ring = []
    for q in outline.outer:
        la, lo = outline.plane.to_latlon(q)
        px, py = _tile_xy(la, lo, zoom)
        ring.append(((px - tx0) * 256 - ox, (py - ty0) * 256 - oy))
    mask_img = Image.new("1", (size_px, size_px), 0)
    ImageDraw.Draw(mask_img).polygon(ring, fill=1)
    return exg, m_per_px, np.asarray(mask_img, dtype=bool)
