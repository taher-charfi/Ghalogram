"""Stop draw `sha256-v1` (data contract §10.5) and its verification on an uploaded bundle.

    h       = SHA-256( UTF-8 "ghalogram-draw-v1:<seed>:<tree_id>" )
    u       = (first 8 bytes of h, big-endian, unsigned >> 11) / 2^53        exact double in [0, 1)
    k       = (bytes 8..11 of h, big-endian, unsigned) mod 6
    part    = faces[k // 3] + levels[k % 3]      faces = alley, row ; levels = low, mid, high
    pi_tree = clamp(base_rate * walk_count / mean_walk_so_far, pi_min, pi_max)   (this tree included in the mean)
    stop if u < pi_tree and fewer than max_stops stops were drawn;  pi_part = 1/6

The same function runs on the wand (software/wand_pi), in the app (photo mode) and in the simulator
(software/mock); the backend re-runs it on every `tree_observed` of a bundle (`verify_draws`), so anyone can
check that the stops were not chosen by hand.
"""
from __future__ import annotations

import hashlib

METHOD = "sha256-v1"
FACES = ("alley", "row")
LEVELS = ("low", "mid", "high")
PI_TOL = 1e-9


def draw(seed: int, tree_id: int) -> tuple[float, dict]:
    """(u, part) for one tree. `part` is {"face", "level"} as in `stop_request`."""
    h = hashlib.sha256(f"ghalogram-draw-v1:{int(seed)}:{int(tree_id)}".encode("utf-8")).digest()
    u = (int.from_bytes(h[:8], "big") >> 11) / 2 ** 53
    k = int.from_bytes(h[8:12], "big") % 6
    return u, {"face": FACES[k // 3], "level": LEVELS[k % 3]}


def part_key(part: dict) -> str:
    return f"{part['face']}_{part['level']}"


DEFAULT_MAX_STOPS = 30


def pi_tree(walk_count: float, mean_so_far: float, policy: dict) -> float:
    """clamp(base_rate * walk / mean, pi_min, pi_max); mean 0 (no fruit seen yet): the ratio is taken as 1,
    like the wand (software/wand_pi/ghalo_wand/draw.py)."""
    ratio = walk_count / mean_so_far if mean_so_far > 0 else 1.0
    return min(max(policy["base_rate"] * ratio, policy["pi_min"]), policy["pi_max"])


def expected_stops(trees: list[dict], seed: int, policy: dict) -> list[dict]:
    """Re-runs the draw on `tree_observed` messages in message order; returns the stops it must produce."""
    out, total = [], 0
    max_stops = int(policy.get("max_stops") or DEFAULT_MAX_STOPS)
    for n, t in enumerate(trees, 1):
        total += t["walk_count"]
        p = pi_tree(t["walk_count"], total / n, policy)
        u, part = draw(seed, t["tree_id"])
        if u < p and len(out) < max_stops:
            out.append({"tree_id": t["tree_id"], "draw_u": u, "pi_tree": p, "part": part})
    return out


def verify_draws(bundle: dict) -> dict:
    """Quality check `draws`. Only bundles whose stops say `draw_method: sha256-v1` can be re-run; older
    bundles (v1.0, seeded Python PRNG) are reported as not verifiable and do not lower the grade."""
    msgs = bundle.get("messages", [])
    user = {m.get("stop_id") for m in msgs if m.get("type") == "sweep_result" and m.get("user_chosen")}
    stops = [m for m in msgs if m.get("type") == "stop_request" and m.get("stop_id") not in user]
    trees = [m for m in msgs if m.get("type") == "tree_observed"]
    base = {"id": "draws", "label": "Random draws re-run", "target": "all"}
    if not stops or not all(s.get("draw_method") == METHOD for s in stops):
        if any(s.get("draw_method") == METHOD for s in stops):      # mixed methods: something is wrong
            return {**base, "value": "méthodes de tirage mélangées", "ok": False}
        return {**base, "value": "non vérifiable (méthode v1.0)", "ok": True, "verifiable": False}
    start = next((m for m in msgs if m.get("type") == "session_start"), {})
    seed = bundle.get("seed", start.get("seed"))
    policy = bundle.get("stop_policy") or start.get("stop_policy")
    if seed is None or not policy:
        return {**base, "value": "graine ou règle de tirage absente", "ok": False}
    expected = {e["tree_id"]: e for e in expected_stops(trees, seed, policy)}
    problems, matched = [], 0
    seen = set()
    for s in stops:
        e = expected.get(s["tree_id"])
        seen.add(s["tree_id"])
        if e is None:
            problems.append(f"stop {s['stop_id']}: tree {s['tree_id']} was not drawn")
        elif s.get("draw_u") != e["draw_u"]:
            problems.append(f"stop {s['stop_id']}: draw_u differs")
        elif abs(s.get("pi_tree", -1) - e["pi_tree"]) > PI_TOL:
            problems.append(f"stop {s['stop_id']}: pi_tree differs")
        elif part_key(s["part"]) != part_key(e["part"]):
            problems.append(f"stop {s['stop_id']}: part differs")
        else:
            matched += 1
    missing = [tid for tid in expected if tid not in seen]
    problems += [f"tree {tid}: drawn but no stop_request" for tid in missing]
    total = len(stops) + len(missing)
    return {**base, "value": f"{matched}/{total} tirages vérifiés", "ok": not problems, "verifiable": True,
            "problems": problems[:10]}
