"""Optional Sentinel-2 NDVI at the tree positions, for the vigour zones (improvement B).

Off by default (setting SENTINEL_NDVI=false). When on, needs the optional extra `[satellite]`
(pystac-client + rasterio) and network access to the Element84 Earth Search STAC API
(SENTINEL_STAC_URL, collection `sentinel-2-l2a`, Cloud-Optimized GeoTIFFs read in place, nothing stored).

    scene  = the least cloudy L2A scene covering the orchard in the last 90 days (eo:cloud_cover)
    NDVI   = (B08 - B04) / (B08 + B04)    on surface reflectance (raster:bands scale/offset applied)

Pixels are 10 m, larger than a tree cell, so NDVI only separates parts of the orchard (zones), never single
trees: it replaces the crown cover as the per-row signal of zoning.py, the crowns (canopy.py) still come from
the fine imagery. Any problem (libraries missing, no scene, network) -> None, and the caller silently keeps
the crown cover.
"""
from __future__ import annotations

from datetime import date, timedelta

COLLECTION = "sentinel-2-l2a"
DAYS = 90
MAX_CLOUD = 60


def ndvi(b04, b08):
    """NDVI of reflectance arrays; NaN where both bands are 0 or a value is missing."""
    import numpy as np

    r, n = np.asarray(b04, dtype=float), np.asarray(b08, dtype=float)
    s = n + r
    with np.errstate(divide="ignore", invalid="ignore"):
        out = np.where(np.abs(s) > 1e-9, (n - r) / s, np.nan)
    return out


def to_reflectance(dn, scale: float | None = 0.0001, offset: float | None = 0.0, nodata=0):
    """Digital numbers -> reflectance (L2A from processing baseline 04.00 has offset -0.1); nodata -> NaN."""
    import numpy as np

    a = np.asarray(dn, dtype=float)
    out = a * (scale if scale is not None else 0.0001) + (offset or 0.0)
    if nodata is not None:
        out = np.where(a == nodata, np.nan, out)
    return out


def least_cloudy(items: list, max_cloud: float = MAX_CLOUD):
    """The item with the lowest `eo:cloud_cover` (dicts or pystac items), ignoring those above max_cloud."""
    def cc(it):
        props = it.get("properties", {}) if isinstance(it, dict) else it.properties
        v = props.get("eo:cloud_cover")
        return 101.0 if v is None else float(v)

    ok = [it for it in items if cc(it) <= max_cloud]
    return min(ok, key=cc) if ok else None


def sample_grid(arr, transform: tuple, xs, ys):
    """Values of a north-up raster at map coordinates. `transform` = (x0, dx, y0, dy) of the top-left
    corner (dy < 0). Points outside -> NaN."""
    import numpy as np

    a = np.asarray(arr, dtype=float)
    x0, dx, y0, dy = transform
    c = np.floor((np.asarray(xs, dtype=float) - x0) / dx).astype(int)
    r = np.floor((np.asarray(ys, dtype=float) - y0) / dy).astype(int)
    ok = (c >= 0) & (c < a.shape[1]) & (r >= 0) & (r < a.shape[0])
    out = np.full(c.shape, np.nan)
    out[ok] = a[r[ok], c[ok]]
    return out


def _band_scale(asset) -> tuple[float, float]:
    rb = (asset.extra_fields or {}).get("raster:bands") or [{}]
    return rb[0].get("scale", 0.0001), rb[0].get("offset", 0.0)


def ndvi_at(points: list[tuple[float, float]], stac_url: str, today: date | None = None) -> list[float] | None:
    """NDVI at each (lat, lon), or None if anything is missing or fails."""
    try:
        import numpy as np
        import rasterio
        from pystac_client import Client
        from rasterio.warp import transform as warp
    except Exception:
        return None
    if not points:
        return None
    try:
        lats, lons = [p[0] for p in points], [p[1] for p in points]
        bbox = [min(lons), min(lats), max(lons), max(lats)]
        end = today or date.today()
        search = Client.open(stac_url).search(collections=[COLLECTION], bbox=bbox,
                                              datetime=f"{end - timedelta(days=DAYS)}/{end}", max_items=200)
        item = least_cloudy(list(search.items()))
        if item is None:
            return None
        bands = {}
        for key in ("red", "nir"):
            asset = item.assets[key]
            scale, offset = _band_scale(asset)
            with rasterio.open(asset.href) as src:
                xs, ys = warp("EPSG:4326", src.crs, lons, lats)
                dn = np.array([v[0] for v in src.sample(zip(xs, ys))], dtype=float)
            bands[key] = to_reflectance(dn, scale, offset)
        vals = ndvi(bands["red"], bands["nir"])
        if np.all(np.isnan(vals)):
            return None
        return [None if np.isnan(v) else float(v) for v in vals]
    except Exception:
        return None
