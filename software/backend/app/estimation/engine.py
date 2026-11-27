"""Estimation engine — turns a session bundle (contract v1.0 / v1.1) into the content of a report.

Method (Phase 2.1, section II-E), validated on simulated orchards (see software/README.md):
  1. Walking count for every tree passed (misses hidden fruit).
  2. Close-sweep count on randomly drawn tree parts, each with a known probability pi = pi_tree * pi_part.
  3. Ratio close/walk on the drawn parts, separately for the alley face and the row face; each drawn part
     weighs (trees in its zone / trees walked in its zone) / pi, its inverse inclusion probability.
  4. Fruit on walked trees = ratio-corrected walk counts / close-sweep detection rate.
  5. Expanded to each zone by trees in zone / trees walked in zone.
  6. Kilograms from the close-range diameters and a per-variety size->weight model.
  7. 90 % range by bootstrap: resample walked sections within zones, the stops, and the detection rate.

Contract v1.1 (§10): a section is one row seen from one side (`side`), some sections are reserves walked only
when a `route_update` activates them. Only sections with at least one observed tree count as walked, so a
reserve that was never activated (or a section the operator could not walk) does not enter the bootstrap or
the convergence curve as an "empty" section. v1.0 bundles (two-sided sections) are handled the same way.
When `tree_observed` carries `tree_idx`, the tree map matches it exactly to the satellite tree (row, idx).
The `sha256-v1` stop draws are re-run and checked (estimation/draws.py, quality check `draws`).

This module is pure: no database, no signing. `build_report_content` returns the report body and the
bootstrap draws (kept apart, because they are not sealed).
"""
from __future__ import annotations

import math
import random
import statistics
from collections import defaultdict
from dataclasses import dataclass

from . import reference as ref
from .draws import verify_draws


class EstimationError(ValueError):
    """The bundle cannot produce a trustworthy estimate (missing data, unknown variety…)."""


@dataclass
class Estimate:
    body: dict
    boot_draws: list[float]


def weight_g(d_mm: float, v: dict) -> float:
    return v["weight_a"] * d_mm ** v["weight_b"]


def parse(bundle: dict):
    trees, stops, sweeps, statuses = {}, {}, {}, []
    for m in bundle["messages"]:
        t = m.get("type")
        if t == "tree_observed":
            trees[m["tree_id"]] = m
        elif t == "stop_request":
            stops[m["stop_id"]] = m
        elif t == "sweep_result":
            sweeps[m["stop_id"]] = m
        elif t == "status":
            statuses.append(m)
    drawn, user_chosen = [], []
    for sid, s in sorted(stops.items()):
        r = sweeps.get(sid)
        if r is None:
            continue
        if s["tree_id"] not in trees:
            raise EstimationError(f"stop {sid} refers to tree {s['tree_id']} that was never observed")
        item = {
            "stop_id": sid, "tree_id": s["tree_id"], "part": s["part"],
            "pi": s["pi_tree"] * s["pi_part"], "pi_tree": s["pi_tree"], "pi_part": s["pi_part"], "draw_u": s["draw_u"],
            "y": r["close_count"], "x": r["walk_count_part"], "diams": r.get("diameters_mm", []),
            "ripeness": r.get("ripeness", {}), "damage": r.get("damage", {}), "radar": r.get("radar", {}),
            "duration_s": r.get("duration_s"), "coverage_pct": r.get("coverage_pct", 0),
            "pointcloud": r.get("pointcloud"), "photo": r.get("photo"), "section_id": trees[s["tree_id"]]["section_id"], "t_ms": r["t_ms"],
        }
        (user_chosen if r.get("user_chosen") else drawn).append(item)
    return trees, drawn, user_chosen, statuses


def expansion(trees_by_zone, zones) -> dict:
    """Trees in the zone / trees walked in the zone: how many orchard trees one walked tree stands for."""
    return {z["id"]: z["trees"] / len(trees_by_zone[z["id"]]) for z in zones if trees_by_zone.get(z["id"])}


def stop_weight(d, exp) -> float:
    """Inverse inclusion probability of a drawn part in the whole orchard: zone expansion / pi.
    Without the zone factor, zones walked more densely (small zones) would weigh too much in the ratio and
    in the mean fruit weight (a -1 to -2 % bias on the simulator, since young-tree zones have smaller fruit)."""
    return exp.get(d.get("zone"), 1.0) / d["pi"]


def point_estimate(trees_by_zone, drawn, zones, close_detect, mean_w_kg):
    exp = expansion(trees_by_zone, zones)

    def ratio(ds):
        den = sum(d["x"] * stop_weight(d, exp) for d in ds)
        return sum(d["y"] * stop_weight(d, exp) for d in ds) / den if den else None

    pooled = ratio(drawn)
    if pooled is None:
        return None
    R = {}
    for face in ("alley", "row"):
        ds = [d for d in drawn if d["part"]["face"] == face]
        r = ratio(ds) if len(ds) >= 3 else None
        R[face] = r if r is not None else pooled
    fruit = close_walked = 0.0
    by_zone = {}
    for z in zones:
        walked = trees_by_zone.get(z["id"], [])
        if not walked:
            continue
        close = sum(R[f] * sum(c for k, c in t["parts"].items() if k.startswith(f)) for t in walked for f in R)
        close_walked += close
        fz = close / close_detect * z["trees"] / len(walked)
        by_zone[z["id"]] = fz
        fruit += fz
    X = sum(t["walk_count"] for ts in trees_by_zone.values() for t in ts)
    return {"R": close_walked / X if X else pooled, "R_face": R, "fruit": fruit,
            "kg": fruit * mean_w_kg, "by_zone_fruit": by_zone}


def mean_weight_kg(drawn, v, exp=None):
    num = den = 0.0
    for d in drawn:
        if not d["diams"]:
            continue
        w = stop_weight(d, exp or {})
        num += w * sum(weight_g(x, v) for x in d["diams"]) / 1000
        den += w * len(d["diams"])
    if den == 0:
        raise EstimationError("no fruit diameters measured at the stops")
    return num / den


def bootstrap(trees_by_section, section_zone, drawn, zones, v, rng, n):
    """`section_zone` must hold only walked sections (>= 1 observed tree): each zone resamples its own."""
    kgs = []
    secs_by_zone = defaultdict(list)
    for s, z in section_zone.items():
        secs_by_zone[z].append(s)
    for _ in range(n):
        tbz = {z: [t for s in (rng.choice(secs) for _ in secs) for t in trees_by_section[s]]
               for z, secs in secs_by_zone.items()}
        dd = [rng.choice(drawn) for _ in drawn]
        cd = rng.gauss(v["close_detect"], v["close_detect_sd"])
        try:
            mw = mean_weight_kg(dd, v, expansion(tbz, zones))
        except EstimationError:
            continue
        pe = point_estimate(tbz, dd, zones, cd, mw)
        if pe:
            kgs.append(pe["kg"])
    if not kgs:
        raise EstimationError("bootstrap failed: not enough data")
    s = sorted(kgs)
    return s[int(0.05 * len(s))], s[int(0.95 * len(s)) - 1], kgs


def grade_of(d):
    for g, lo, hi in ref.SIZE_GRADES:
        if lo <= d < hi:
            return g
    return "XS"


def build_report_content(bundle: dict, *, n_boot: int = 2000, convergence: bool = True, seed: int = 1) -> Estimate:
    orch = bundle["orchard"]
    variety = orch.get("variety")
    if variety not in ref.VARIETIES:
        raise EstimationError(f"no calibration for variety '{variety}'")
    v, mk = ref.VARIETIES[variety], ref.MARKET[variety]
    zones = orch["zones"]
    trees, drawn, user_chosen, statuses = parse(bundle)
    if not trees:
        raise EstimationError("no tree was counted during the walk")
    if len(drawn) < 3:
        raise EstimationError(f"only {len(drawn)} random stops measured; at least 3 are needed to estimate")
    section_zone = {r["section_id"]: r["zone_id"] for r in bundle["route"]}
    trees_by_section, trees_by_zone = defaultdict(list), defaultdict(list)
    for t in trees.values():
        if t["section_id"] not in section_zone:
            raise EstimationError(f"tree {t['tree_id']} is in section {t['section_id']} that is not in the route")
        trees_by_section[t["section_id"]].append(t)
        trees_by_zone[section_zone[t["section_id"]]].append(t)

    for d in drawn + user_chosen:
        d["zone"] = section_zone[d["section_id"]]
    exp = expansion(trees_by_zone, zones)
    mw = mean_weight_kg(drawn, v, exp)
    pe = point_estimate(trees_by_zone, drawn, zones, v["close_detect"], mw)
    if pe is None:
        raise EstimationError("walking counts at the stops are all zero")
    walked_zone = {s: section_zone[s] for s in trees_by_section}      # reserves never walked are left out
    lo, hi, boot = bootstrap(trees_by_section, walked_zone, drawn, zones, v, random.Random(seed), n_boot)

    conv = []
    if convergence:
        for k in range(4, len(drawn) + 1):
            sub = drawn[:k]
            tbs = defaultdict(list)
            for t in trees.values():
                if t["t_ms"] <= sub[-1]["t_ms"]:
                    tbs[t["section_id"]].append(t)
            szone = {s: section_zone[s] for s in tbs}
            tbz = defaultdict(list)
            for s, ts in tbs.items():
                tbz[szone[s]].extend(ts)
            zs = [z for z in zones if z["id"] in tbz]
            scale = sum(z["trees"] for z in zones) / sum(z["trees"] for z in zs)
            try:
                p = point_estimate(tbz, sub, zs, v["close_detect"], mean_weight_kg(sub, v, expansion(tbz, zs)))
                l2, h2, _ = bootstrap(tbs, szone, sub, zs, v, random.Random(k), 400)
            except EstimationError:
                continue
            if p:
                conv.append({"stops": k, "kg": round(p["kg"] * scale), "lo": round(l2 * scale),
                             "hi": round(h2 * scale), "t_min": round(sub[-1]["t_ms"] / 60000, 1)})

    # tree map: kg per walked tree, matched to satellite tree positions when the orchard has them
    per_tree_kg = {tid: t["walk_count"] * pe["R"] / v["close_detect"] * mw for tid, t in trees.items()}
    stop_by_tree = {d["tree_id"]: d["stop_id"] for d in drawn}
    origin = orch.get("origin") or {"lat": next(iter(trees.values()))["gps"]["lat"],
                                    "lon": next(iter(trees.values()))["gps"]["lon"]}
    coslat = math.cos(math.radians(origin["lat"]))

    def local(lat, lon):
        return (round((lon - origin["lon"]) * 111_320 * coslat, 2), round((lat - origin["lat"]) * 111_320, 2))

    tree_map = []
    sat = [(tp, *local(tp["lat"], tp["lon"])) for tp in (orch.get("tree_positions") or [])]
    if sat:
        taken: dict[int, int] = {}
        by_pos = {(tp["row"], tp["idx"]): i for i, (tp, _, _) in enumerate(sat)}
        rest = []
        for tid in sorted(trees):                       # v1.1: the wand knows the index of the tree in its row
            t = trees[tid]
            i = by_pos.get((t["row_id"], t.get("tree_idx")))
            if t.get("tree_idx") is not None and i is not None and i not in taken:
                taken[i] = tid
            else:
                rest.append(tid)
        for tid in rest:                                # otherwise: the nearest free satellite tree along the row
            t = trees[tid]
            tx, _ = local(t["gps"]["lat"], t["gps"]["lon"])
            cands = [(abs(x - tx), i) for i, (tp, x, _) in enumerate(sat) if tp["row"] == t["row_id"] and i not in taken]
            if cands:
                taken[min(cands)[1]] = tid
        for i, (tp, x, y) in enumerate(sat):
            tid = taken.get(i)
            tree_map.append({"row": tp["row"], "idx": tp["idx"], "zone": tp.get("zone"), "x": x, "y": y, "tree_id": tid,
                             "walked": tid is not None, "kg": round(per_tree_kg[tid], 1) if tid is not None else None,
                             "stop": stop_by_tree.get(tid) if tid is not None else None})
    else:
        for tid, t in sorted(trees.items()):
            x, y = local(t["gps"]["lat"], t["gps"]["lon"])
            tree_map.append({"row": t["row_id"], "idx": None, "zone": section_zone[t["section_id"]], "x": x, "y": y,
                             "tree_id": tid, "walked": True, "kg": round(per_tree_kg[tid], 1),
                             "stop": stop_by_tree.get(tid)})

    # fruit state, weighted by zone expansion / pi so every part of the orchard counts in proportion
    grades, hist = defaultdict(float), [0.0] * 14
    rip, dmg, found = defaultdict(float), defaultdict(float), 0.0
    for d in drawn:
        w = stop_weight(d, exp)
        for x in d["diams"]:
            grades[grade_of(x)] += w
            hist[min(13, max(0, int((x - 40) // 5)))] += w
        for k2, c in d["ripeness"].items():
            rip[k2] += w * c
        for k2, c in d["damage"].get("types", {}).items():
            dmg[k2] += w * c
        found += w * d["y"]
    gtot = sum(grades.values()) or 1
    found = found or 1

    # quality checks and grade
    blur = statistics.mean(t.get("quality", {}).get("blur_ratio", 0) for t in trees.values())
    rel_hw = (hi - lo) / 2 / pe["kg"]
    coverage = [d["coverage_pct"] for d in drawn]
    sides = {t.get("side") for t in trees.values()}
    activated = sorted({sid for m in bundle["messages"] if m.get("type") == "route_update"
                        for sid in m.get("activate", [])})
    checks = [
        {"id": "stops", "label": "Random stops measured", "value": len(drawn), "target": f">= {ref.MIN_STOPS}",
         "ok": len(drawn) >= ref.MIN_STOPS},
        {"id": "coverage", "label": "Average sweep coverage", "value": round(statistics.mean(coverage), 1), "unit": "%",
         "target": f">= {ref.MIN_COVERAGE_PCT} %", "ok": all(c >= ref.MIN_COVERAGE_PCT for c in coverage)},
        {"id": "blur", "label": "Blurred frames while walking", "value": round(100 * blur, 1), "unit": "%",
         "target": f"<= {round(100 * ref.MAX_BLUR)} %", "ok": blur <= ref.MAX_BLUR},
        {"id": "trees", "label": "Trees counted while walking", "value": len(trees),
         "target": f">= {round(100 * ref.MIN_TREE_SHARE)} % of orchard",
         "ok": len(trees) >= ref.MIN_TREE_SHARE * orch["trees_declared"]},
        {"id": "zones", "label": "Zones covered", "value": f"{len(trees_by_zone)}/{len(zones)}", "target": "all",
         "ok": len(trees_by_zone) == len(zones)},
        {"id": "range", "label": "Range half-width", "value": round(100 * rel_hw, 1), "unit": "%",
         "target": f"<= {round(100 * ref.MAX_REL_HALFWIDTH)} %", "ok": rel_hw <= ref.MAX_REL_HALFWIDTH},
        verify_draws(bundle),
    ]
    all_ok = all(c["ok"] for c in checks)
    grade = "A" if all_ok and rel_hw <= ref.GRADE_A_REL_HALFWIDTH else ("B" if all_ok else "C")

    kg = pe["kg"]
    gross = kg * mk["wholesale_dt_kg"]
    pick_cost, transport = kg * mk["picking_dt_kg"], kg * mk["transport_dt_kg"]
    fees = gross * mk["market_fee_pct"] / 100

    body = {
        "report_version": "1.0",
        "session_id": bundle["session_id"],
        "orchard": {k: orch.get(k) for k in ("id", "name", "species", "variety", "trees_declared", "area_ha", "zones")},
        "measured": {"started_at": bundle.get("started_at"), "ended_at": bundle.get("ended_at"),
                     "operator_id": bundle.get("operator_id"), "wand": bundle.get("wand"),
                     "duration_min": round(bundle["messages"][-1]["t_ms"] / 60000, 1)},
        "estimate": {
            "kg": round(kg), "kg_low": round(lo), "kg_high": round(hi), "confidence": 0.90,
            "fruit_count": round(pe["fruit"]), "mean_fruit_g": round(mw * 1000, 1),
            "kg_per_tree": round(kg / orch["trees_declared"], 1), "walk_ratio": round(pe["R"], 3),
            "by_zone_kg": {z: round(f * mw) for z, f in pe["by_zone_fruit"].items()},
            "method": "ratio estimator stratified by tree face, known draw probabilities; 90 % bootstrap range",
            "close_detect": v["close_detect"], "bootstrap_draws": len(boot),
        },
        "value": {
            "price_ref": {**mk, "source": ref.MARKET_SOURCE, "as_of": ref.MARKET_AS_OF},
            "on_tree_low_dt": round(kg * mk["on_tree_low"], -2), "on_tree_high_dt": round(kg * mk["on_tree_high"], -2),
            "pick_and_sell": {"gross_dt": round(gross), "picking_dt": round(pick_cost), "transport_dt": round(transport),
                              "fees_dt": round(fees), "net_dt": round(gross - pick_cost - transport - fees),
                              "workers_days": round(kg / ref.KG_PER_WORKER_DAY)},
        },
        "fruit_state": {
            "size_grades": [{"grade": g, "min_mm": a, "max_mm": b if b < 200 else None, "share": round(grades[g] / gtot, 3)}
                            for g, a, b in ref.SIZE_GRADES],
            "diam_hist": {"min_mm": 40, "bin_mm": 5, "share": [round(h / gtot, 4) for h in hist]},
            "ripeness": {k2: round(c / found, 3) for k2, c in rip.items()},
            "damage": {k2: round(c / found, 4) for k2, c in dmg.items()},
            "radar": {"flags": sum(d["radar"].get("flags", 0) for d in drawn),
                      "confirmed": sum(d["radar"].get("confirmed", 0) for d in drawn)},
        },
        "stops": [{"stop_id": d["stop_id"], "tree_id": d["tree_id"], "part": d["part"],
                   "pi_tree": d["pi_tree"], "pi_part": d["pi_part"], "draw_u": d["draw_u"],
                   "close_count": d["y"], "walk_count_part": d["x"], "duration_s": d["duration_s"],
                   "pointcloud_sha256": (d["pointcloud"] or {}).get("sha256")} for d in drawn],
        "photos": [
            *[{"kind": "tree", "photo_id": t["photo"]["id"], "sha256": t["photo"].get("sha256"), "tree_id": tid,
               "row": t.get("row_id"), "count": t["walk_count"]}
              for tid, t in sorted(trees.items()) if isinstance(t.get("photo"), dict)],
            *[{"kind": "sweep", "photo_id": d["photo"]["id"], "sha256": d["photo"].get("sha256"), "tree_id": d["tree_id"],
               "stop_id": d["stop_id"], "part": d["part"], "count": d["y"]}
              for d in drawn if isinstance(d.get("photo"), dict)],
        ],
        "user_chosen_sweeps": [{"tree_id": d["tree_id"], "part": d["part"], "close_count": d["y"]} for d in user_chosen],
        "convergence": conv,
        "sampling": {"sections_planned": len(bundle["route"]),
                     "reserves_planned": sum(1 for r in bundle["route"] if r.get("reserve")),
                     "reserves_activated": activated, "sections_walked": len(trees_by_section),
                     "one_sided": bool(sides) and None not in sides and all(r.get("side") for r in bundle["route"])},
        "tree_map": tree_map,
        "quality": {"grade": grade, "checks": checks,
                    "status_warnings": sum(len(s.get("warnings", [])) for s in statuses)},
    }
    return Estimate(body=body, boot_draws=boot)
