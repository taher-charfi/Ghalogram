"""Contract v1.1: draw sha256-v1 and its verification, one-sided route rule of the simulator, reserves,
route_update, tree_idx matching, real-wand output without point clouds, v1.0 bundles still accepted."""
import copy

import pytest

from conftest import salah_bundle
import generate_session as mock_wand
from app.contract import validate_bundle
from app.estimation.draws import draw, verify_draws
from app.estimation.engine import build_report_content

REFERENCE = [  # (seed, tree_id) -> (u, part): shared with software/wand_pi and the field app
    (966183841, 0, 0.024301917959219765, "alley_high"),
    (966183841, 1, 0.5900842593132332, "row_high"),
    (966183841, 17, 0.539725729640513, "row_high"),
    (7, 0, 0.18382614969654887, "alley_mid"),
    (7, 42, 0.6468395886097913, "alley_low"),
    (0, 0, 0.6811973287628694, "alley_mid"),
]


@pytest.mark.parametrize("seed,tree_id,u,part", REFERENCE)
def test_draw_reference_vectors(seed, tree_id, u, part):
    got_u, got_part = draw(seed, tree_id)
    assert got_u == u
    assert f"{got_part['face']}_{got_part['level']}" == part
    assert mock_wand.draw_u_part(seed, tree_id) == (u, tuple(part.split("_")))


def check(body, cid):
    return next(c for c in body["quality"]["checks"] if c["id"] == cid)


def estimate(bundle):
    return build_report_content(bundle, n_boot=200, convergence=False).body


def test_draws_are_verified_on_a_v11_bundle():
    bundle, _ = salah_bundle()
    assert validate_bundle(bundle) == []
    n = sum(1 for m in bundle["messages"] if m["type"] == "stop_request")
    c = check(estimate(bundle), "draws")
    assert c["ok"] and c["value"] == f"{n}/{n} tirages vérifiés"


def test_tampered_draws_are_detected():
    bundle, _ = salah_bundle()
    b1 = copy.deepcopy(bundle)
    stop = next(m for m in b1["messages"] if m["type"] == "stop_request")
    stop["draw_u"] = stop["draw_u"] / 2                    # a hand-picked stop disguised as drawn
    assert not verify_draws(b1)["ok"]
    b2 = copy.deepcopy(bundle)                             # a drawn stop that was dropped (and its sweep)
    sid = next(m["stop_id"] for m in b2["messages"] if m["type"] == "stop_request")
    b2["messages"] = [m for m in b2["messages"] if m.get("stop_id") != sid or m["type"] == "sweep_progress"]
    r = verify_draws(b2)
    assert not r["ok"] and any("no stop_request" in p for p in r["problems"])
    b3 = copy.deepcopy(bundle)                             # pi_tree changed
    stop = next(m for m in b3["messages"] if m["type"] == "stop_request")
    stop["pi_tree"] += 1e-6
    assert not verify_draws(b3)["ok"]
    assert estimate(b3)["quality"]["grade"] == "C"


def legacy(bundle):
    """The same bundle as a v1.0 wand would send it: two-sided route fields and v1.1 fields left out."""
    b = copy.deepcopy(bundle)
    for r in b["route"]:
        for k in ("alley_id", "side", "direction", "reserve"):
            r.pop(k, None)
    b["messages"] = [m for m in b["messages"] if m["type"] != "route_update"]
    for m in b["messages"]:
        for k in ("draw_method", "tree_idx", "click_t_ms", "methods", "step", "section_id", "trees_in_section"):
            if k != "section_id" or m["type"] == "status":
                m.pop(k, None)
        if m["type"] == "session_start":
            m["route"] = b["route"]
    return b


def test_legacy_bundle_is_not_verifiable_but_keeps_its_grade():
    bundle, _ = salah_bundle()
    old = legacy(bundle)
    assert validate_bundle(old) == []
    body = estimate(old)
    c = check(body, "draws")
    assert c["ok"] and c["value"] == "non vérifiable (méthode v1.0)"
    assert body["estimate"]["kg"] == estimate(bundle)["estimate"]["kg"]


def test_route_follows_the_planning_rule():
    _, bundle, _, _ = mock_wand.simulate(5, rows=15)
    route = bundle["route"]
    last = 14
    for z in bundle["orchard"]["zones"]:
        secs = [r for r in route if r["zone_id"] == z["id"]]
        assert len(secs) <= 6 and sum(r["reserve"] for r in secs) == 2
        assert [r["row_id"] for r in secs] == sorted(r["row_id"] for r in secs)
        for r in secs:
            assert z["rows"][0] <= r["row_id"] <= z["rows"][1]
            assert r["alley_id"] == (r["row_id"] if r["side"] == "left" else r["row_id"] - 1)
            assert r["direction"] == 1 and 1 <= r["trees_expected"] <= 10
            assert 0 <= r["first_tree_idx"] <= 20 - r["trees_expected"]
            if r["row_id"] == 0:
                assert r["side"] == "left"
            if r["row_id"] == last:
                assert r["side"] == "right"
        by_row = {}
        for r in secs:                                       # a row drawn twice: no tree walked twice
            span = set(range(r["first_tree_idx"], r["first_tree_idx"] + r["trees_expected"]))
            assert not span & by_row.get(r["row_id"], set())
            by_row.setdefault(r["row_id"], set()).update(span)
    assert [r["section_id"] for r in route] == list(range(len(route)))


def test_reserves_walked_only_after_route_update():
    seen_update = seen_quiet = False
    for seed in range(1, 15):
        _, b, _, _ = mock_wand.simulate(seed, rows=15)
        walked = {m["section_id"] for m in b["messages"] if m["type"] == "tree_observed"}
        updates = [m for m in b["messages"] if m["type"] == "route_update"]
        activated = {s for u in updates for s in u["activate"]}
        for r in b["route"]:
            assert (r["section_id"] in walked) == (not r["reserve"] or r["section_id"] in activated)
        for u in updates:
            assert u["from"] == "phone" and u["reason"] == "heterogeneity" and u["cv"] > u["threshold"] == 0.35
        seen_update |= bool(updates)
        seen_quiet |= any(r["reserve"] and r["section_id"] not in activated for r in b["route"])
        assert validate_bundle(b) == []
    assert seen_update and seen_quiet


def test_unwalked_reserves_do_not_change_the_range():
    bundle, _ = salah_bundle()
    walked = {m["section_id"] for m in bundle["messages"] if m["type"] == "tree_observed"}
    trimmed = copy.deepcopy(bundle)
    trimmed["route"] = [r for r in bundle["route"] if r["section_id"] in walked]
    assert len(trimmed["route"]) < len(bundle["route"])          # this bundle has unwalked reserves
    a, b = estimate(bundle)["estimate"], estimate(trimmed)["estimate"]
    assert (a["kg"], a["kg_low"], a["kg_high"]) == (b["kg"], b["kg_low"], b["kg_high"])


def test_tree_map_uses_tree_idx():
    bundle, _ = salah_bundle()
    body = estimate(bundle)
    trees = {m["tree_id"]: m for m in bundle["messages"] if m["type"] == "tree_observed"}
    for cell in body["tree_map"]:
        if cell["walked"]:
            t = trees[cell["tree_id"]]
            assert (cell["row"], cell["idx"]) == (t["row_id"], t["tree_idx"])
    assert sum(c["walked"] for c in body["tree_map"]) == len(trees)
    assert body["sampling"]["one_sided"] and body["sampling"]["sections_walked"] == len(
        {t["section_id"] for t in trees.values()})


def test_real_wand_output_without_point_clouds():
    bundle, _ = salah_bundle()
    for m in bundle["messages"]:
        if m["type"] == "sweep_result":
            m.pop("pointcloud", None)
            m["damage"] = {"count": 0, "types": {}}
            m["radar"] = {"flags": 0, "confirmed": 0, "radar_only": 0}
            m.pop("fan_used", None)
        if m["type"] == "session_summary":
            m["files"] = []
    bundle["files"] = []
    assert validate_bundle(bundle) == []
    body = estimate(bundle)
    assert body["estimate"]["kg"] > 0 and all(s["pointcloud_sha256"] is None for s in body["stops"])
    assert body["fruit_state"]["damage"] == {} and body["fruit_state"]["radar"] == {"flags": 0, "confirmed": 0}
