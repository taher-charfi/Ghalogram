"""Orchard layout in the database: preview a grid, save it as a new revision, propose row parameters.

Saving writes the grid into the fields the field app already reads (`polygon`, `zones`,
`tree_positions`, `area_ha`, `trees_declared`), so the route planner and the orchard map need no change.

When an image of the orchard can be read (uploaded orthophoto, else the satellite tiles), the preview and
the saved layout also carry:
  * `crowns`: {source "orthophoto" | "imagery" | "none", suggested_removed ["R3-T7", ...], mean_crown_m,
    analysed}; each tree may gain `crown_m` and `vigour` (0-1). Suggestions are only shown: the operator
    adds them to `removed` himself (geo/canopy.py);
  * zones by vigour (geo/zoning.py), `zones_method: "vigour"`; otherwise the equal bands, `"rows"`.
"""
from __future__ import annotations

import logging
import time

from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import LayoutStatus, Orchard, OrchardLayout, User, now
from . import canopy, zoning
from .grid import Grid, LayoutError, RowParams, assign_zones, generate, layout_document
from .plane import Outline, OutlineError, check_outline, long_side_bearing

log = logging.getLogger(__name__)
_FAILED: dict = {}                     # imagery that could not be read, and when (previews are redrawn often)
RETRY_S = 600
NO_CROWNS = {"source": "none", "suggested_removed": [], "mean_crown_m": None, "analysed": 0}

__all__ = ["LayoutError", "OutlineError", "preview", "save", "row_hint"]


def _build(body, declared_trees: int | None) -> tuple[Outline, RowParams, Grid]:
    outline = check_outline([p.model_dump() for p in body.outline], [[p.model_dump() for p in h] for h in body.holes])
    params = RowParams(**body.rows.model_dump())
    return outline, params, generate(outline, params, body.removed, declared_trees)


def _raster(code: str, outline: Outline):
    """Orthophoto of the orchard if one was uploaded, else the satellite tiles, else None (never raises)."""
    s = get_settings()
    try:
        r = canopy.orthophoto_raster(s.media_dir, code, outline)
        if r is not None:
            return r
    except Exception:
        log.exception("orthophoto of %s unreadable", code)
    if not s.imagery_tile_url:                 # imagery switched off (tests, offline servers)
        return None
    key = (s.imagery_tile_url, tuple(outline.outer))
    if time.monotonic() - _FAILED.get(key, -1e9) < RETRY_S:    # failed a moment ago: do not wait again
        return None
    try:
        return canopy.tiles_raster(outline, s.imagery_tile_url)
    except Exception:                          # no network, no imagery
        _FAILED[key] = time.monotonic()
        return None


def enrich(code: str, outline: Outline, params: RowParams, g: Grid) -> dict:
    """Crowns and vigour zones on the grid `g` (in place). Returns {zones_method, vigour_source, crowns}."""
    s = get_settings()
    out = {"zones_method": "rows", "vigour_source": None, "crowns": dict(NO_CROWNS)}
    raster = _raster(code, outline) if g.trees else None
    if raster is not None:
        try:
            out["crowns"] = canopy.analyse(raster, g.trees, params.row_spacing_m, params.tree_spacing_m)
        except Exception:
            log.exception("crown analysis failed for %s", code)
            for t in g.trees:
                t.pop("vigour", None), t.pop("crown_m", None)
            out["crowns"] = {**NO_CROWNS, "source": raster.source}
    cr = out["crowns"]
    rows_v, source = None, None
    if s.sentinel_ndvi and g.trees:
        from .sentinel import ndvi_at
        vals = ndvi_at([(t["lat"], t["lon"]) for t in g.trees], s.sentinel_stac_url)
        if vals:
            tmp = [{"row": t["row"], "id": t["id"], "ndvi": v} for t, v in zip(g.trees, vals)]
            rows_v = canopy.row_vigour(tmp, set(cr["suggested_removed"]), key="ndvi") or None
            source = "sentinel2-ndvi" if rows_v else None
    if rows_v is None and cr["analysed"] and (cr.get("median_cover") or 0) >= canopy.MIN_MEDIAN:
        rows_v, source = canopy.row_vigour(g.trees, set(cr["suggested_removed"])), "crown-cover"
    values = zoning.fill_rows(rows_v, g.rows) if rows_v else None
    if values:
        assign_zones(g, zoning.vigour_zones(values, g.trees))
        out["zones_method"], out["vigour_source"] = "vigour", source
    return out


def _grid_out(outline: Outline, g: Grid, extra: dict) -> dict:
    return {"area_ha": g.area_ha, "rows": g.rows, "grid_count": g.grid_count, "formula_count": g.formula_count,
            "removed": g.removed, "warnings": g.warnings, "zones": g.zones, "tree_positions": g.trees, **extra}


def preview(o: Orchard, body) -> dict:
    outline, params, g = _build(body, o.trees_declared)
    return _grid_out(outline, g, enrich(o.code, outline, params, g))


def save(db: Session, o: Orchard, body, user: User) -> dict:
    outline, params, g = _build(body, o.trees_declared)
    if not g.trees:
        raise LayoutError("La grille est vide : impossible de l'enregistrer.")
    extra = enrich(o.code, outline, params, g)
    doc = layout_document(outline, params, g, method=body.method, confirmed_trees=body.confirmed_trees)
    doc.update(extra)
    doc["verified_at"] = now().isoformat()
    doc["verified_by"] = user.full_name
    o.layout_revision = (o.layout_revision or 0) + 1
    o.layout, o.layout_status = doc, LayoutStatus.verified
    o.polygon, o.zones, o.tree_positions = doc["outline"], g.zones, g.trees
    o.area_ha = g.area_ha
    o.trees_declared = body.confirmed_trees or g.grid_count     # what the estimate extrapolates to
    db.add(OrchardLayout(orchard_id=o.id, revision=o.layout_revision, status=LayoutStatus.verified, document=doc,
                         created_by_id=user.id))
    db.commit()
    return {"revision": o.layout_revision, **_grid_out(outline, g, extra)}


def row_hint(outline_points: list[dict], tile_url: str) -> dict:
    """Row direction and spacings proposed for an outline: from the imagery when it can be read,
    otherwise the long side of the outline with usual Cap Bon spacings (6 m x 4 m)."""
    outline = check_outline(outline_points)
    fallback = {"bearing_deg": long_side_bearing(outline.outer), "row_spacing_m": 6.0, "tree_spacing_m": 4.0,
                "offset_along_m": 0.0, "offset_across_m": 0.0, "confidence": 0.0, "usable": False, "source": "outline"}
    if not tile_url:                        # imagery switched off (tests, offline servers)
        return fallback
    try:
        from .rows import MIN_CONFIDENCE, best_offsets, detect_rows, fetch_canopy_image
        img, mpp, mask = fetch_canopy_image(outline, tile_url)
        hint = detect_rows(img, mpp, mask)
        if hint.confidence >= MIN_CONFIDENCE:
            hint.offset_along_m, hint.offset_across_m = best_offsets(img, mpp, hint, mask)
        h = hint.as_dict()
    except Exception:                       # no network, no imagery, numpy/Pillow missing: keep the fallback
        return fallback
    if not h["usable"]:
        return {**fallback, "confidence": h["confidence"]}
    return {**h, "source": "imagery"}
