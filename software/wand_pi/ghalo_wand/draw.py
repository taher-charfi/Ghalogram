"""Stop draw, method `sha256-v1` (data contract §5 and §10.5).

The draw runs on the wand, right after each tree_observed, so the operator cannot choose the stops.
It is a pure function of (seed, tree_id): anyone holding the bundle can re-run it in any language and
check that every stop was drawn, not picked by hand. The backend does exactly that in its quality checks.
Nothing here is rounded: pi_tree, pi_part and draw_u are sent as computed (contract §4).
"""
import hashlib

METHOD = "sha256-v1"
FACES = ("alley", "row")
LEVELS = ("low", "mid", "high")
PART_KEYS = tuple(f"{f}_{lv}" for f in FACES for lv in LEVELS)     # alley_low ... row_high
PI_PART = 1 / 6
DEFAULT_POLICY = {"base_rate": 0.18, "pi_min": 0.03, "pi_max": 0.6, "max_stops": 30}


def draw_u_part(seed: int, tree_id: int) -> tuple[float, dict]:
    """(u, part) for one tree: u exact double in [0, 1), part uniform among the 6 parts."""
    h = hashlib.sha256(f"ghalogram-draw-v1:{seed}:{tree_id}".encode("utf-8")).digest()
    u = (int.from_bytes(h[0:8], "big") >> 11) / 2 ** 53
    k = int.from_bytes(h[8:12], "big") % 6
    return u, {"face": FACES[k // 3], "level": LEVELS[k % 3]}


def pi_tree(policy: dict, walk_count: int, mean_walk_so_far: float) -> float:
    """clamp(base_rate * walk / mean, pi_min, pi_max). Mean 0 (no fruit seen yet): ratio taken as 1."""
    p = {**DEFAULT_POLICY, **(policy or {})}
    ratio = walk_count / mean_walk_so_far if mean_walk_so_far > 0 else 1.0
    return min(max(p["base_rate"] * ratio, p["pi_min"]), p["pi_max"])


def decide(policy: dict, seed: int, tree_id: int, walk_count: int, walks_so_far: list[int],
           stops_drawn: int) -> dict | None:
    """The stop_request body if this tree is drawn, else None.

    `walks_so_far` are the walk counts of every tree observed in the session, this one included.
    """
    p = {**DEFAULT_POLICY, **(policy or {})}
    if stops_drawn >= int(p["max_stops"]):
        return None
    mean = sum(walks_so_far) / len(walks_so_far) if walks_so_far else 0.0
    pt = pi_tree(p, walk_count, mean)
    u, part = draw_u_part(seed, tree_id)
    if u >= pt:
        return None
    return {"tree_id": tree_id, "part": part, "pi_tree": pt, "pi_part": PI_PART, "draw_u": u,
            "draw_method": METHOD}
