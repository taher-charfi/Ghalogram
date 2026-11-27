"""Tree grid of an orchard: where the trees stand, numbered row by row.

The operator (or the grower) gives the outline, the row direction and the two spacings; the grid is
laid inside the outline, kept at least half a spacing away from the edges and out of the holes, and
numbered R{row}-T{tree}. Its output is exactly the `tree_positions` / `zones` format the field app's
route planner and orchard map already read.

Grid origin: the centre of the outline's bounding box (LocalPlane); the offsets shift the grid from there.

Numbering (written on the orchard plan and used to guide the operator):
  * u = along the rows, pointing to the bearing (0-180 deg from north, so always eastward or north);
  * rows R1, R2 ... from left to right when walking along u;
  * trees T1, T2 ... from the start of the row (the western end; the southern end for north-south rows).
The id "R3-T7" is for people; `row` and `idx` stay 0-based (row 2, idx 6) like the rest of the contract
(route planner alleys, demo orchards). A removed point keeps its number: the next tree is still T8.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from .plane import Outline, distance_to_ring, point_in_ring, ring_to_json

MIN_SPACING, MAX_SPACING = 1.5, 15.0
ROWS_PER_ZONE = 12          # rows are split into contiguous zones of about this size (route planner: 2 sections / zone)
MAX_ZONES = 4


class LayoutError(ValueError):
    pass


@dataclass
class RowParams:
    bearing_deg: float                   # row direction, degrees from north, clockwise
    row_spacing_m: float                 # between rows
    tree_spacing_m: float                # between trees on a row
    offset_along_m: float = 0.0          # shifts the grid along the rows (aligns it on the trunks)
    offset_across_m: float = 0.0         # shifts the grid across the rows
    margin_factor: float = 0.5           # minimum distance to an edge, in units of min(spacing)

    def check(self):
        for name, v in (("entre les rangs", self.row_spacing_m), ("entre les arbres", self.tree_spacing_m)):
            if not MIN_SPACING <= v <= MAX_SPACING:
                raise LayoutError(f"L'écart {name} doit être entre {MIN_SPACING:g} et {MAX_SPACING:g} m.")
        if not 0 <= self.margin_factor <= 1.5:
            raise LayoutError("La marge au bord doit être entre 0 et 1,5 écart.")


@dataclass
class Grid:
    trees: list[dict]                    # tree_positions, removed points left out
    zones: list[dict]
    rows: int
    grid_count: int                      # points of the grid that hold a tree
    removed: list[str]                   # ids marked "no tree" that exist in the grid
    formula_count: int                   # area / (row spacing x tree spacing)
    area_ha: float
    warnings: list[str] = field(default_factory=list)


def _axes(bearing_deg: float):
    th = math.radians(bearing_deg % 180)
    u = (math.sin(th), math.cos(th))      # along the rows
    v = (math.cos(th), -math.sin(th))     # across, to the right of u
    return u, v


def generate(outline: Outline, p: RowParams, removed: list[str] | None = None,
             declared_trees: int | None = None) -> Grid:
    p.check()
    u, v = _axes(p.bearing_deg)
    margin = p.margin_factor * min(p.row_spacing_m, p.tree_spacing_m) - 0.01   # 1 cm: a tree exactly on the margin stays
    a_vals = [x * u[0] + y * u[1] for x, y in outline.outer]
    b_vals = [x * v[0] + y * v[1] for x, y in outline.outer]
    i0 = math.floor((min(a_vals) - p.offset_along_m) / p.tree_spacing_m)
    i1 = math.ceil((max(a_vals) - p.offset_along_m) / p.tree_spacing_m)
    j0 = math.floor((min(b_vals) - p.offset_across_m) / p.row_spacing_m)
    j1 = math.ceil((max(b_vals) - p.offset_across_m) / p.row_spacing_m)

    rows: list[list[tuple[float, float]]] = []
    for j in range(j0, j1 + 1):
        b = p.offset_across_m + j * p.row_spacing_m
        row = []
        for i in range(i0, i1 + 1):
            a = p.offset_along_m + i * p.tree_spacing_m
            q = (a * u[0] + b * v[0], a * u[1] + b * v[1])
            if not point_in_ring(q, outline.outer) or distance_to_ring(q, outline.outer) < margin:
                continue
            if any(point_in_ring(q, h) or distance_to_ring(q, h) < margin for h in outline.holes):
                continue
            row.append(q)
        if row:
            rows.append(row)

    removed_set = set(removed or [])
    trees, existing = [], set()
    for r, row in enumerate(rows, 1):
        for t, q in enumerate(row, 1):
            tid = f"R{r}-T{t}"
            existing.add(tid)
            if tid in removed_set:
                continue
            lat, lon = outline.plane.to_latlon(q)
            trees.append({"id": tid, "row": r - 1, "idx": t - 1, "lat": round(lat, 7), "lon": round(lon, 7)})

    zones = _zones(len(rows), trees)
    zone_of = {r: z["id"] for z in zones for r in range(z["rows"][0], z["rows"][1] + 1)}
    for tr in trees:
        tr["zone"] = zone_of[tr["row"]]

    formula = round(outline.area_m2 / (p.row_spacing_m * p.tree_spacing_m))
    g = Grid(trees=trees, zones=zones, rows=len(rows), grid_count=len(trees), removed=sorted(removed_set & existing),
             formula_count=formula, area_ha=round(outline.area_ha, 3))
    if not trees:
        g.warnings.append("Aucun arbre sur la grille : vérifiez les écarts et le sens des rangs.")
    elif len(rows) < 2:
        g.warnings.append("Un seul rang sur la grille : vérifiez le sens des rangs.")
    if declared_trees and trees and abs(len(trees) - declared_trees) > 0.15 * declared_trees:
        g.warnings.append(f"La grille compte {len(trees)} arbres, l'agriculteur en a déclaré {declared_trees} : "
                          "vérifiez les écarts, les trous et le contour.")
    return g


def _zones(n_rows: int, trees: list[dict]) -> list[dict]:
    """Contiguous bands of about ROWS_PER_ZONE rows (zones_method "rows"). When the imagery can be read,
    geo/layout.py replaces them with vigour bands (geo/zoning.py, zones_method "vigour"), same format."""
    if n_rows == 0:
        return []
    k = max(1, min(MAX_ZONES, round(n_rows / ROWS_PER_ZONE)))
    while k > 1 and n_rows // k < 4:                   # a zone needs a few rows for two sections
        k -= 1
    bounds, start = [], 1
    for z in range(k):
        size = n_rows // k + (1 if z < n_rows % k else 0)
        bounds.append((start, start + size - 1))
        start += size
    out = []
    for z, (a, b) in enumerate(bounds):
        zid = "ABCD"[z]
        out.append({"id": zid, "label": f"Rangs {a} à {b}" if a != b else f"Rang {a}", "rows": [a - 1, b - 1],  # 0-based
                    "trees": sum(1 for t in trees if a - 1 <= t["row"] <= b - 1)})
    return out


def assign_zones(g: Grid, zones: list[dict]) -> None:
    """Replaces the zones of a grid (same format) and the `zone` of each tree."""
    zone_of = {r: z["id"] for z in zones for r in range(z["rows"][0], z["rows"][1] + 1)}
    g.zones = zones
    for tr in g.trees:
        tr["zone"] = zone_of[tr["row"]]


def layout_document(outline: Outline, p: RowParams, g: Grid, *, method: str, confirmed_trees: int | None) -> dict:
    """What is kept in `orchards.layout` and in each `orchard_layouts` revision."""
    return {
        "outline": ring_to_json(outline.outer, outline.plane),
        "holes": [ring_to_json(h, outline.plane) for h in outline.holes],
        "rows": {"bearing_deg": round(p.bearing_deg % 180, 1), "row_spacing_m": p.row_spacing_m,
                 "tree_spacing_m": p.tree_spacing_m, "offset_along_m": round(p.offset_along_m, 2),
                 "offset_across_m": round(p.offset_across_m, 2), "margin_factor": p.margin_factor},
        "removed": g.removed,
        "counts": {"grid": g.grid_count, "formula": g.formula_count, "confirmed": confirmed_trees},
        "area_ha": g.area_ha,
        "method": method,
    }
