"""Crowns, suggested missing trees, vigour zones and the optional Sentinel-2 helpers, on synthetic data only."""
import io
import math

import numpy as np
import pytest
from PIL import Image, ImageDraw

from app.geo import canopy, sentinel, zoning
from app.geo.grid import RowParams, generate
from app.geo.plane import LocalPlane, check_outline
from conftest import login

LAT0, LON0 = 36.6487, 10.5952          # Salah's demo orchard ORC-NBL-0412


def outline_rect(w, h, plane=LocalPlane(LAT0, LON0)):
    pts = [plane.to_latlon(q) for q in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2))]
    return [{"lat": a, "lon": b} for a, b in pts]


def ortho(trees, bounds, mpp=0.1, radius=lambda t: 1.5, holes=()):
    """Bare soil with a green disc for every tree except `holes`."""
    n, s, e, w = bounds
    H = int(round((n - s) * 111_320 / mpp))
    W = int(round((e - w) * 111_320 * math.cos(math.radians(n)) / mpp))
    img = Image.new("RGB", (W, H), (150, 120, 90))
    d = ImageDraw.Draw(img)
    for t in trees:
        if t["id"] in holes:
            continue
        x = (t["lon"] - w) / (e - w) * W
        y = (n - t["lat"]) / (n - s) * H
        r = radius(t) / mpp
        d.ellipse([x - r, y - r, x + r, y + r], fill=(40, 120, 35))
    return img


def raster_of(img, bounds):
    n, s, e, w = bounds
    exg = canopy.exg_of(np.asarray(img))
    H, W = exg.shape
    to_px = lambda la, lo: ((lo - w) / (e - w) * W, (n - la) / (n - s) * H)
    return canopy.CanopyRaster(exg, (n - s) * 111_320 / H, to_px, "orthophoto")


def grid(w=80, h=60):
    o = check_outline(outline_rect(w, h))
    g = generate(o, RowParams(bearing_deg=90, row_spacing_m=5, tree_spacing_m=4))
    lats = [p["lat"] for p in outline_rect(w + 10, h + 10)]
    lons = [p["lon"] for p in outline_rect(w + 10, h + 10)]
    return o, g, (max(lats), min(lats), max(lons), min(lons))


def test_holes_are_suggested_and_crowns_measured():
    _, g, bounds = grid()
    holes = {g.trees[5]["id"], g.trees[40]["id"], g.trees[77]["id"]}
    crowns = canopy.analyse(raster_of(ortho(g.trees, bounds, holes=holes), bounds), g.trees, 5, 4)
    assert set(crowns["suggested_removed"]) == holes
    assert crowns["analysed"] == len(g.trees) and crowns["source"] == "orthophoto"
    assert crowns["mean_crown_m"] == pytest.approx(3.0, abs=0.25)          # discs of 3 m
    t = next(t for t in g.trees if t["id"] not in holes)
    assert 0.5 < t["vigour"] <= 1 and t["crown_m"] == pytest.approx(3.0, abs=0.3)


def test_young_orchard_is_not_flagged_and_bare_land_gives_nothing():
    _, g, bounds = grid()
    small = canopy.analyse(raster_of(ortho(g.trees, bounds, radius=lambda t: 0.6), bounds), g.trees, 5, 4)
    assert small["suggested_removed"] == []                               # small crowns everywhere: not missing
    _, g2, _ = grid()
    bare = canopy.analyse(raster_of(ortho(g2.trees, bounds, holes={t["id"] for t in g2.trees}), bounds),
                          g2.trees, 5, 4)
    assert bare["suggested_removed"] == []


def test_segmentation_finds_the_bands():
    v = [0.8] * 6 + [0.5] * 5 + [0.2] * 7
    k, bands, sse = zoning.choose_k(v)
    assert k == 3 and bands == [(0, 5), (6, 10), (11, 17)]
    assert sse[0] > sse[1] > sse[2] >= 0
    assert zoning.choose_k([0.6] * 12)[0] == 1                             # uniform: one zone
    noisy = [0.6 + 0.01 * ((i * 7) % 3 - 1) for i in range(16)]
    assert zoning.choose_k(noisy)[0] == 1                                  # small noise: no extra zone
    assert zoning.segment([1, 2, 3], 1) is None                            # a band needs 4 rows
    assert zoning.fill_rows({0: 1.0, 3: 0.4}, 5) == [1.0, 0.7, 0.7, 0.4, 0.4]
    zones = zoning.vigour_zones(v, [{"row": r} for r in range(18) for _ in range(10)])
    assert [z["vigour_class"] for z in zones] == ["forte", "moyenne", "faible"]
    assert [z["rows"] for z in zones] == [[0, 5], [6, 10], [11, 17]] and zones[0]["trees"] == 60


def test_sentinel_helpers():
    nd = sentinel.ndvi([0.05, 0.1, 0.0], [0.45, 0.3, 0.0])
    assert nd[0] == pytest.approx(0.8) and nd[1] == pytest.approx(0.5) and math.isnan(nd[2])
    refl = sentinel.to_reflectance([0, 2000, 5000], 0.0001, -0.1)
    assert math.isnan(refl[0]) and refl[1] == pytest.approx(0.1) and refl[2] == pytest.approx(0.4)
    items = [{"id": "a", "properties": {"eo:cloud_cover": 30}}, {"id": "b", "properties": {"eo:cloud_cover": 4}},
             {"id": "c", "properties": {"eo:cloud_cover": 90}}]
    assert sentinel.least_cloudy(items)["id"] == "b"
    assert sentinel.least_cloudy([items[2]]) is None
    arr = np.arange(12).reshape(3, 4)                                      # 10 m pixels, top-left at (500000, 4000030)
    vals = sentinel.sample_grid(arr, (500_000, 10, 4_000_030, -10), [500_005, 500_035, 499_000], [4_000_025, 4_000_005, 0])
    assert vals[0] == 0 and vals[1] == 11 and math.isnan(vals[2])
    assert sentinel.ndvi_at([], "http://unused") is None


def test_orthophoto_upload_feeds_the_layout_preview(client, tmp_path):
    op = login(client, "amine@ghalogram.tn")
    layout = {"outline": outline_rect(80, 60), "rows": {"bearing_deg": 90, "row_spacing_m": 5, "tree_spacing_m": 4}}
    url = "/operator/orchards/ORC-NBL-0412"
    pv = client.post(f"{url}/layout/preview", headers=op, json=layout).json()
    assert pv["zones_method"] == "rows" and pv["crowns"]["source"] == "none"          # no imagery in tests
    trees = pv["tree_positions"]
    n_rows = pv["rows"]
    holes = {trees[3]["id"], trees[50]["id"]}
    _, _, bounds = grid()
    img = ortho(trees, bounds, radius=lambda t: 1.7 if t["row"] < n_rows // 2 else 0.9, holes=holes)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    n, s, e, w = bounds
    form = {"north": str(n), "south": str(s), "east": str(e), "west": str(w)}
    r = client.post(f"{url}/orthophoto", headers=op, data=form, files={"file": ("o.png", buf.getvalue(), "image/png")})
    assert r.status_code == 201, r.text
    assert r.json()["width"] == img.width
    bad = client.post(f"{url}/orthophoto", headers=op, data={**form, "north": str(s - 0.01)},
                      files={"file": ("o.png", buf.getvalue(), "image/png")})
    assert bad.status_code == 422
    assert client.post(f"{url}/orthophoto", data=form, files={"file": ("o.png", b"x", "image/png")}).status_code == 401

    pv = client.post(f"{url}/layout/preview", headers=op, json=layout).json()
    assert pv["crowns"]["source"] == "orthophoto"
    assert set(pv["crowns"]["suggested_removed"]) == holes
    assert pv["zones_method"] == "vigour" and len(pv["zones"]) == 2
    assert [z["vigour_class"] for z in pv["zones"]] == ["forte", "faible"]
    assert all("crown_m" in t and 0 <= t["vigour"] <= 1 for t in pv["tree_positions"])
    # the operator confirms the suggestions: they go into `removed`, the saved plan keeps the vigour zones
    layout["removed"] = pv["crowns"]["suggested_removed"]
    saved = client.put(f"{url}/layout", headers=op, json=layout).json()
    assert len(saved["tree_positions"]) == len(trees) - 2
    assert saved["layout"]["zones_method"] == "vigour" and saved["layout"]["crowns"]["suggested_removed"] == []
    assert {t["zone"] for t in saved["tree_positions"]} == {z["id"] for z in saved["zones"]}
