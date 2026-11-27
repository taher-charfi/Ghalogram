"""Orchard geometry: area, outline checks, tree grid, row detection (app/geo)."""
import math

import numpy as np
import pytest

from app.geo.grid import LayoutError, RowParams, generate
from app.geo.plane import LocalPlane, OutlineError, check_outline, long_side_bearing
from app.geo.rows import best_offsets, detect_rows

LAT0, LON0 = 36.68, 10.58


def rect(width_m, height_m, angle_deg=0.0):
    """A rectangle of the given size, rotated (degrees, anticlockwise from east), as [{lat, lon}]."""
    plane = LocalPlane(LAT0, LON0)
    a = math.radians(angle_deg)
    pts = []
    for x, y in ((0, 0), (width_m, 0), (width_m, height_m), (0, height_m)):
        pts.append(plane.to_latlon((x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a))))
    return [{"lat": la, "lon": lo} for la, lo in pts]


def test_area_of_one_hectare_square():
    o = check_outline(rect(100, 100, angle_deg=23))
    assert o.area_ha == pytest.approx(1.0, rel=2e-3)


def test_holes_are_subtracted():
    plane = LocalPlane(LAT0, LON0)
    hole = [plane.to_latlon(p) for p in ((40, 40), (60, 40), (60, 60), (40, 60))]
    o = check_outline(rect(100, 100), [[{"lat": a, "lon": b} for a, b in hole]])
    assert o.area_m2 == pytest.approx(10_000 - 400, rel=3e-3)


def test_crossing_sides_are_refused():
    r = rect(100, 100)
    bow_tie = [r[0], r[2], r[1], r[3]]
    with pytest.raises(OutlineError, match="se croisent"):
        check_outline(bow_tie)


def test_too_small_and_too_few_corners():
    with pytest.raises(OutlineError, match="trop petit"):
        check_outline(rect(5, 5))
    with pytest.raises(OutlineError, match="3 coins"):
        check_outline(rect(100, 100)[:2])


def test_default_row_direction_follows_the_long_side():
    assert long_side_bearing(check_outline(rect(200, 60)).outer) == pytest.approx(90, abs=0.5)     # east-west
    assert long_side_bearing(check_outline(rect(60, 200)).outer) == pytest.approx(0, abs=0.5) or \
        long_side_bearing(check_outline(rect(60, 200)).outer) == pytest.approx(180, abs=0.5)


def test_grid_count_numbering_and_zones():
    # 120 m (east) x 60 m, rows east-west 6 m apart, trees every 4 m, margin 2 m
    o = check_outline(rect(120, 60))
    g = generate(o, RowParams(bearing_deg=90, row_spacing_m=6, tree_spacing_m=4, offset_across_m=3, offset_along_m=2))
    assert g.rows == 10
    assert g.grid_count == 10 * 30
    assert g.formula_count == 300
    ids = {t["id"] for t in g.trees}
    assert "R1-T1" in ids and "R10-T30" in ids
    assert all(t["zone"] in {z["id"] for z in g.zones} for t in g.trees)
    assert sum(z["trees"] for z in g.zones) == g.grid_count


def test_removed_points_and_declared_mismatch():
    o = check_outline(rect(120, 60))
    p = RowParams(bearing_deg=90, row_spacing_m=6, tree_spacing_m=4, offset_across_m=3, offset_along_m=2)
    g = generate(o, p, removed=["R1-T1", "R2-T5", "R99-T1"], declared_trees=150)
    assert g.grid_count == 298
    assert g.removed == ["R1-T1", "R2-T5"]                 # unknown ids are ignored
    assert any("déclaré 150" in w for w in g.warnings)


def test_spacing_limits():
    o = check_outline(rect(120, 60))
    with pytest.raises(LayoutError):
        generate(o, RowParams(bearing_deg=90, row_spacing_m=0.5, tree_spacing_m=4))


def test_rows_detected_on_a_synthetic_orchard():
    # canopy blobs every 6 m across, 4 m along, rows running at bearing 30 deg; 0.3 m per pixel
    n, mpp = 256, 0.3
    th = math.radians(30)
    u, v = (math.sin(th), math.cos(th)), (math.cos(th), -math.sin(th))
    ys, xs = np.mgrid[0:n, 0:n]
    X, Y = (xs - n / 2) * mpp, -(ys - n / 2) * mpp       # metres east / north
    a, b = X * u[0] + Y * u[1], X * v[0] + Y * v[1]
    img = np.cos(2 * np.pi * a / 4) + np.cos(2 * np.pi * b / 6)
    h = detect_rows(img, mpp)
    assert h.row_spacing_m == pytest.approx(6, rel=0.12)
    assert h.tree_spacing_m == pytest.approx(4, rel=0.12)
    assert min(abs(h.bearing_deg - 30), 180 - abs(h.bearing_deg - 30)) < 6
    assert h.confidence > 0.35


def test_offsets_put_the_grid_on_the_crowns():
    # crowns (Gaussian blobs) every 5 m along, 7 m across, rows east-west; the true grid is shifted (1.5 m, 2.0 m)
    n, mpp = 256, 0.4
    ys, xs = np.mgrid[0:n, 0:n]
    X, Y = (xs - n / 2) * mpp, -(ys - n / 2) * mpp
    a, b = X - 1.5, -Y - 2.0                       # bearing 90: u = east, v = south
    da = (a + 2.5) % 5 - 2.5
    db = (b + 3.5) % 7 - 3.5
    img = np.exp(-(da ** 2 + db ** 2) / 2)
    h = detect_rows(img, mpp)
    h.bearing_deg, h.tree_spacing_m, h.row_spacing_m = 90, 5, 7
    along, across = best_offsets(img, mpp, h)
    assert along == pytest.approx(1.5, abs=0.5) and across == pytest.approx(2.0, abs=0.7)
