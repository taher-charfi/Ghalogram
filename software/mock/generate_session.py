"""
Ghalogram mock wand — simulates a full orchard walk and emits messages that follow
contract/data-contract.md v1.1 (wire version "1.0").

It builds a virtual orchard with a known true crop, then simulates what the wand would
report: walking counts (which miss part of the fruit), random stops drawn with known
probabilities, and close sweeps (which find nearly all fruit). The true crop is written to a
separate truth file so the estimator can be checked against it (validate_estimator.py).

v1.1 (contract §10), same planning rule as the field app (field_app/lib/session/route_planner.dart):
  * one-sided sections: one tree row, walked once, seen from one side (`side`, `alley_id`); the walk sees
    the alley face of the row's trees well and the row face less (WALK_DETECT);
  * 6 sections per zone on rows drawn by systematic sampling; sections 1 and 4 are reserves;
  * adaptive sampling: after the 4 core sections of a zone, if the coefficient of variation of the zone's
    walk counts is above 0.35 the phone activates the 2 reserves (`route_update`, logged) and they are walked next;
  * stop draws `sha256-v1` (§10.5) with `draw_method`; `tree_idx`, `click_t_ms`, `methods`; status `step`.

Geometry: rows run west -> east, tree index grows eastward (walking direction +1). Rows are numbered from
left to right when walking east (backend/app/geo/grid.py), so row r lies r x ROW_SPACING_M south of row 0
and alley a (between rows a and a + 1) has row a on the walker's left.

Usage:
    python generate_session.py --seed 7                 # one session, files in ./out
    python generate_session.py --seed 7 --no-stream     # skip the NDJSON stream file

Outputs (in ./out):
    session_<seed>.ndjson   message stream, one message per line, as seen on BLE
    bundle_<seed>.json      session bundle uploaded to the backend
    truth_<seed>.json       true crop of the virtual orchard (never uploaded)
    clouds_<seed>.json      light 3D views of each swept spot (stands in for the point-cloud files)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import statistics
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

OUT = Path(__file__).parent / "out"

# ---------------------------------------------------------------- orchard model
LAT0, LON0 = 36.6487, 10.5952          # near Beni Khalled, Cap Bon
ROWS, TREES_PER_ROW = 15, 20
ROW_SPACING_M, TREE_SPACING_M = 5.0, 4.0
ZONES = [  # rows, mean true fruit per tree, mean diameter (mm)
    {"id": "A", "label": "Vigorous block", "rows": range(0, 6), "mean_fruit": 610, "diam": 71.5},
    {"id": "B", "label": "Standard block", "rows": range(6, 12), "mean_fruit": 520, "diam": 70.0},
    {"id": "C", "label": "Young trees (2019)", "rows": range(12, 15), "mean_fruit": 300, "diam": 66.5},
]

# per-variety simulation parameters: diameter offset (mm), fruit-load factor, size->weight coefficient
VARIETY_SIM = {
    # ripe: share of ripe fruit seen in mid-December (Maltaise is harvested Feb-Apr, so still largely green)
    "Maltaise demi-sanguine": {"dd": 0.0, "fm": 1.0, "a": 5.25e-4, "ripe": (0.30, 0.50)},
    "Thomson navel": {"dd": 6.0, "fm": 0.8, "a": 5.0e-4, "ripe": (0.65, 0.85)},
    "Clementine": {"dd": -14.0, "fm": 1.7, "a": 5.6e-4, "ripe": (0.82, 0.96)},
}
RIPE, RIPE_SHIFT = (0.30, 0.50), 0.0
VARIETY = "Maltaise demi-sanguine"


def configure(rows=15, vigour=1.0, variety="Maltaise demi-sanguine", origin=(36.6487, 10.5952), maturity=0.0):
    """Set the virtual orchard: number of rows (20 trees each), fruit load, variety, location.
    Zones: A = first 40 % of rows (vigorous), B = next 40 % (standard), C = the rest (young trees)."""
    global ROWS, ZONES, WEIGHT_A, LAT0, LON0, VARIETY, RIPE, RIPE_SHIFT
    v = VARIETY_SIM[variety]
    RIPE, RIPE_SHIFT = v["ripe"], maturity
    ROWS, VARIETY, WEIGHT_A = rows, variety, v["a"]
    LAT0, LON0 = origin
    na = round(0.4 * rows); nb = round(0.4 * rows)
    spans = {"A": (0, na), "B": (na, na + nb), "C": (na + nb, rows)}
    base = {"A": (610, 71.5, "Vigorous block"), "B": (520, 70.0, "Standard block"), "C": (300, 66.5, "Young trees (2019)")}
    ZONES = []
    for zid, (r0, r1) in spans.items():
        mf, dm, label = base[zid]
        ZONES.append({"id": zid, "label": label, "rows": range(r0, r1),
                      "mean_fruit": mf * vigour * v["fm"], "diam": dm + v["dd"]})


# ---------------------------------------------------------------- route planning rule v1.1 (shared with the app)
SECTION_LEN = 10              # trees of one row in a section (fewer when the row is shorter)
SECTIONS_PER_ZONE = 6
RESERVE_SLOTS = (1, 4)        # of the 6 systematic picks, these two are reserves
MIN_REUSE_TREES = 5           # a row drawn twice gets a second, non-overlapping range only if it has this much room
CV_THRESHOLD = 0.35           # adaptive sampling: activate the zone's reserves above this spread of walk counts

PARTS = [(f, l) for f in ("alley", "row") for l in ("low", "mid", "high")]
PART_SHARE = {"alley": 0.55, "row": 0.45}
LEVEL_SHARE = {"low": 0.30, "mid": 0.45, "high": 0.25}
WALK_DETECT = {  # share of fruit the walking count sees, per part (alley face = the face the camera looks at)
    ("alley", "low"): 0.62, ("alley", "mid"): 0.57, ("alley", "high"): 0.44,
    ("row", "low"): 0.36, ("row", "mid"): 0.31, ("row", "high"): 0.24,
}
CLOSE_DETECT = 0.95      # share found by a close sweep with fan + light (per species, calibrated)
WEIGHT_A, WEIGHT_B = 5.25e-4, 3.0   # Maltaise: weight_g = a * d_mm^b

STOP_POLICY = {"base_rate": 0.18, "pi_min": 0.03, "pi_max": 0.6,
               "target_rel_halfwidth": 0.08, "max_stops": 30}
DRAW_METHOD = "sha256-v1"
TREE_METHODS = {"diameter": "bbox-fixed-distance", "face": "time-from-trunk"}
SWEEP_METHODS = {"diameter": "bbox-fixed-distance", "coverage": "time", "ripeness": "hue"}


def to_gps(x: float, y: float, rng: random.Random | None = None, acc: float = 0.0) -> dict:
    jx = rng.gauss(0, acc / 2) if rng and acc else 0.0
    jy = rng.gauss(0, acc / 2) if rng and acc else 0.0
    lat = LAT0 + (y + jy) / 111_320
    lon = LON0 + (x + jx) / (111_320 * math.cos(math.radians(LAT0)))
    return {"lat": round(lat, 7), "lon": round(lon, 7), "acc_m": round(acc, 1)}


def zone_of_row(r: int) -> dict:
    return next(z for z in ZONES if r in z["rows"])


def build_orchard(rng: random.Random) -> list[dict]:
    trees = []
    for r in range(ROWS):
        z = zone_of_row(r)
        for i in range(TREES_PER_ROW):
            # gamma noise: trees differ a lot from one another (CV ~ 30 %)
            n = max(20, int(rng.gammavariate(11, z["mean_fruit"] / 11)))
            occl = rng.uniform(0.82, 1.08)          # dense trees hide more fruit
            fruits = {}
            for f, l in PARTS:
                share = PART_SHARE[f] * LEVEL_SHARE[l] * rng.uniform(0.8, 1.2)
                fruits[(f, l)] = share
            s = sum(fruits.values())
            fruits = {p: int(round(n * v / s)) for p, v in fruits.items()}
            diam_mean = z["diam"] + rng.gauss(0, 2.0)
            trees.append({
                "row": r, "idx": i, "zone": z["id"],
                "x": i * TREE_SPACING_M + rng.gauss(0, 0.15),
                "y": -r * ROW_SPACING_M + rng.gauss(0, 0.15),      # row r south of row 0 (rows numbered left to right)
                "fruits": fruits, "total": sum(fruits.values()),
                "occl": occl, "diam_mean": diam_mean,
                "height": round(rng.uniform(2.6, 3.4) * (0.75 if z["id"] == "C" else 1), 2),
            })
    return trees


def plan_route(rng: random.Random, zones: list[dict], row_len: dict[int, int], n_rows: int, walker_at) -> list[dict]:
    """Planning rule v1.1 (data contract §10.1), the same rule as the field app.

    `zones`: [{id, rows: [r0, r1]}] (inclusive, 0-based); `row_len[r]`: trees in row r; `walker_at(row, idx, side)`:
    {lat, lon, acc_m} of the walker in the alley beside that tree. Returns the route, zone by zone, rows in order.
      * candidate rows = the zone's rows, without the orchard's first and last row if >= 6 rows remain;
      * 6 rows by systematic sampling: step = len(cands) / 6, offset ~ U[0, step), row i = cands[floor(offset + i*step)];
        picks 1 and 4 are reserves. With fewer than 6 candidates a row comes back: its second section takes the
        largest free stretch of the row (>= MIN_REUSE_TREES trees, else that section is dropped);
      * L = min(10, trees in the row), first tree s0 ~ U{0 .. n_row - L}, direction +1;
      * side left or right at random; row 0 only from alley 0 (left), the last row only from the last alley (right);
        left => alley_id = row_id, right => alley_id = row_id - 1.
    """
    route, sid = [], 0
    for z in zones:
        r0, r1 = z["rows"]
        rows = list(range(r0, r1 + 1))
        trimmed = [r for r in rows if r not in (0, n_rows - 1)]
        cands = trimmed if len(trimmed) >= 6 else rows
        step = len(cands) / SECTIONS_PER_ZONE
        offset = rng.uniform(0, step)
        used: dict[int, list[tuple[int, int]]] = {}
        secs = []
        for i in range(SECTIONS_PER_ZONE):
            row = cands[min(len(cands) - 1, math.floor(offset + i * step))]
            n_row = row_len.get(row, 0)
            if n_row == 0:
                continue
            if row not in used:
                L = min(SECTION_LEN, n_row)
                s0 = rng.randint(0, n_row - L)
            else:                                        # second visit of a row: a stretch that does not overlap
                gaps, cur = [], 0
                for a, b in sorted(used[row]):
                    gaps.append((cur, a))
                    cur = max(cur, b)
                gaps.append((cur, n_row))
                ga, gb = max(gaps, key=lambda g: g[1] - g[0])
                if gb - ga < MIN_REUSE_TREES:
                    continue
                L = min(SECTION_LEN, gb - ga)
                s0 = rng.randint(ga, gb - L)
            used.setdefault(row, []).append((s0, s0 + L))
            if n_rows == 1 or row == 0:
                side = "left"
            elif row == n_rows - 1:
                side = "right"
            else:
                side = rng.choice(("left", "right"))
            secs.append({"row": row, "s0": s0, "L": L, "side": side, "reserve": i in RESERVE_SLOTS})
        for sc in sorted(secs, key=lambda q: (q["row"], q["s0"])):
            row, s0, L, side = sc["row"], sc["s0"], sc["L"], sc["side"]
            route.append({"section_id": sid, "row_id": row, "zone_id": z["id"], "trees_expected": L,
                          "alley_id": row if side == "left" else row - 1, "side": side,
                          "first_tree_idx": s0, "direction": 1, "reserve": sc["reserve"],
                          "start": walker_at(row, s0, side), "end": walker_at(row, s0 + L - 1, side)})
            sid += 1
    return route


def zone_cv(counts: list[int]) -> float:
    """Coefficient of variation (sample standard deviation / mean) of walk counts."""
    if len(counts) < 2:
        return 0.0
    m = statistics.mean(counts)
    return statistics.stdev(counts) / m if m > 0 else 0.0


# ---------------------------------------------------------------- stop draw sha256-v1 (contract §10.5)
def draw_u_part(seed: int, tree_id: int) -> tuple[float, tuple[str, str]]:
    h = hashlib.sha256(f"ghalogram-draw-v1:{seed}:{tree_id}".encode("utf-8")).digest()
    u = (int.from_bytes(h[:8], "big") >> 11) / 2 ** 53
    k = int.from_bytes(h[8:12], "big") % 6
    return u, (("alley", "row")[k // 3], ("low", "mid", "high")[k % 3])


def fruit_diams(rng, tree, n):
    return [round(max(45.0, min(105.0, rng.gauss(tree["diam_mean"], 6.0))), 1) for _ in range(n)]


def diam_hist(diams):
    counts = [0] * 14
    for d in diams:
        counts[min(13, max(0, int((d - 40) // 5)))] += 1
    return {"min_mm": 40, "bin_mm": 5, "counts": counts}


def make_cloud(rng, tree, part, close_diams):
    """Light 3D view of one swept part: leaves + found fruit, in cm, local to the spot."""
    lvl = {"low": 40, "mid": 120, "high": 200}[part[1]]
    leaves = []
    for _ in range(1400):
        a = rng.uniform(-1.2, 1.2)
        r = rng.uniform(60, 95)
        leaves.append([round(r * math.sin(a)), round(rng.uniform(-35, 45) + 0.2 * r * math.cos(a)),
                       round(lvl + rng.uniform(-45, 45))])
    fruits = []
    for d in close_diams:
        a = rng.uniform(-1.0, 1.0)
        r = rng.uniform(25, 80)
        fruits.append([round(r * math.sin(a)), round(rng.uniform(-25, 30)),
                       round(lvl + rng.uniform(-40, 40)), round(d)])
    return {"leaves": leaves, "fruits": fruits}


# ---------------------------------------------------------------- simulation
class Stream:
    def __init__(self, session_id):
        self.session_id = session_id
        self.msgs: list[dict] = []
        self.seq = {"wand": 0, "phone": 0}
        self.t_ms = 0
        self.where = {"section_id": None, "trees_in_section": 0, "step": "wait_section"}

    def emit(self, sender, mtype, **body):
        m = {"v": "1.0", "type": mtype, "session_id": self.session_id,
             "seq": self.seq[sender], "t_ms": int(self.t_ms), "from": sender}
        m.update(body)
        self.seq[sender] += 1
        self.msgs.append(m)
        return m

    def advance(self, seconds, rng, walking=True, x=0.0, y=0.0, mode="walk", battery=None):
        """Move time forward, emitting gps fixes (1 s) and status (2 s)."""
        end = self.t_ms + seconds * 1000
        while self.t_ms + 1000 <= end:
            self.t_ms += 1000
            if walking:
                self.emit("phone", "gps_fix", **to_gps(x, y, rng, rng.uniform(2.5, 4.5)),
                          speed_mps=round(rng.uniform(0.5, 0.75), 2), heading_deg=90.0)
            if (self.t_ms // 1000) % 2 == 0:
                warnings = []
                if walking and rng.random() < 0.03:
                    warnings.append("too_fast")
                self.emit("wand", "status", battery_pct=round(battery(), 1), temp_c=round(rng.uniform(31, 39), 1),
                          mode=mode, fps=round(rng.uniform(14, 16), 1), warnings=warnings, **self.where)
        self.t_ms = end


def simulate(seed: int, orchard_id="ORC-NBL-0412", name="Salah's orchard, Beni Khalled", owner_ref="CUS-00087",
             **cfg):
    configure(**cfg)
    rng = random.Random(seed)
    trees = build_orchard(rng)
    by_pos = {(t["row"], t["idx"]): t for t in trees}
    session_id = str(uuid.UUID(int=rng.getrandbits(128), version=4))
    st = Stream(session_id)
    start_wall = datetime(2026, 12, 14, 8, 30, tzinfo=timezone.utc) + timedelta(minutes=seed % 50)
    batt = {"v": 100.0}

    def battery():
        batt["v"] = max(5.0, 100.0 - st.t_ms / 1000 / 60 * 0.9)
        return batt["v"]

    def walker_xy(row, idx, side):
        """The walker in the alley beside tree (row, idx): half-way to the facing tree, else half a spacing off."""
        t = by_pos[(row, idx)]
        other = by_pos.get((row + 1 if side == "left" else row - 1, idx))
        if other is not None:
            return (t["x"] + other["x"]) / 2, (t["y"] + other["y"]) / 2
        return t["x"], t["y"] + (-ROW_SPACING_M / 2 if side == "left" else ROW_SPACING_M / 2)

    zones_out = [{"id": z["id"], "label": z["label"], "rows": [min(z["rows"]), max(z["rows"])],
                  "trees": len(z["rows"]) * TREES_PER_ROW} for z in ZONES]
    route = plan_route(rng, zones_out, {r: TREES_PER_ROW for r in range(ROWS)}, ROWS,
                       lambda r, i, sd: to_gps(*walker_xy(r, i, sd)))

    st.emit("phone", "session_start", orchard_id=orchard_id, species="citrus",
            variety=VARIETY, seed=seed, route=route, stop_policy=STOP_POLICY)

    counters = {"tree_id": 0, "stop_id": 0, "walk_sum": 0}
    walks: list[int] = []
    stops, clouds = [], {}

    def walk_section(sec):
        row, s0, side = sec["row_id"], sec["first_tree_idx"], sec["side"]
        st.where.update(section_id=sec["section_id"], trees_in_section=0, step="wait_section")
        x0, y0 = walker_xy(row, s0, side)
        st.advance(rng.uniform(15, 35), rng, x=x0 - 2, y=y0, battery=battery)          # transit, long press
        st.where["step"] = "walking"
        counts = []
        for k in range(sec["trees_expected"]):
            i = s0 + k * sec["direction"]
            t = by_pos[(row, i)]
            wx, wy = walker_xy(row, i, side)
            st.advance(rng.uniform(2.6, 3.8) * 2, rng, x=wx, y=wy, battery=battery)  # one row: twice the time per tree
            click_t = max(0, st.t_ms - rng.randint(150, 900))
            parts_walk = {}
            for p in PARTS:
                pdet = min(0.95, WALK_DETECT[p] / t["occl"])
                parts_walk[f"{p[0]}_{p[1]}"] = sum(1 for _ in range(t["fruits"][p]) if rng.random() < pdet)
            wc = sum(parts_walk.values())
            speed = rng.uniform(0.5, 0.8)
            tid = counters["tree_id"]
            st.emit("wand", "tree_observed", tree_id=tid, row_id=row, section_id=sec["section_id"],
                    side=side, tree_idx=i, click_t_ms=int(click_t),
                    gps=to_gps(t["x"], t["y"], rng, rng.uniform(2.0, 4.0)),
                    walk_count=wc, parts=parts_walk,
                    diam_hist=diam_hist(fruit_diams(rng, t, wc)),
                    canopy={"height_m": t["height"], "width_m": round(t["height"] * 1.1, 2),
                            "volume_m3": round(0.52 * t["height"] * (t["height"] * 1.1) ** 2, 1)},
                    quality={"blur_ratio": round(min(0.6, max(0.0, rng.gauss(0.06, 0.04) + (speed - 0.6) * 0.3)), 3),
                             "speed_mps": round(speed, 2), "frames": rng.randint(38, 64),
                             "occlusion_est": round(min(0.9, 0.35 * t["occl"] + rng.gauss(0, 0.04)), 2)},
                    methods=TREE_METHODS)
            st.where["trees_in_section"] = k + 1
            t["tree_id"] = tid
            counters["walk_sum"] += wc
            walks.append(wc)
            counts.append(wc)

            # ---- stop draw sha256-v1 (runs on the wand, reproducible from seed + tree_id)
            mean_so_far = counters["walk_sum"] / len(walks)
            ratio = wc / mean_so_far if mean_so_far > 0 else 1.0
            pi = min(max(STOP_POLICY["base_rate"] * ratio, STOP_POLICY["pi_min"]), STOP_POLICY["pi_max"])
            u, (face, level) = draw_u_part(seed, tid)
            if u < pi and counters["stop_id"] < STOP_POLICY["max_stops"]:
                sweep(t, tid, face, level, parts_walk, pi, u)
                st.where["step"] = "walking"
            counters["tree_id"] += 1
        return counts

    def sweep(t, tid, face, level, parts_walk, pi, u):
        stop_id = counters["stop_id"]
        part = {"face": face, "level": level}
        st.emit("wand", "stop_request", stop_id=stop_id, tree_id=tid, part=part,
                pi_tree=pi, pi_part=1 / 6, draw_u=u, draw_method=DRAW_METHOD)
        true_n = t["fruits"][(face, level)]
        close_n = sum(1 for _ in range(true_n) if rng.random() < CLOSE_DETECT)
        duration = rng.uniform(55, 110) + 0.08 * close_n
        flags = int(close_n * rng.uniform(0.10, 0.2))
        confirmed = int(flags * rng.uniform(0.6, 0.85))
        elapsed = 0.0
        st.where["step"] = "wait_sweep"
        st.advance(rng.uniform(2, 5), rng, walking=False, mode="stop", battery=battery)  # until the short press
        st.where["step"] = "sweeping"
        while elapsed < duration:
            step = min(2.0, duration - elapsed)
            elapsed += step
            st.advance(step, rng, walking=False, mode="stop", battery=battery)
            found = int(close_n * min(1.0, elapsed / duration))
            st.emit("wand", "sweep_progress", stop_id=stop_id,
                    coverage_pct=round(min(100.0, 100 * elapsed / duration), 1),
                    fruits_found=found,
                    radar_flags_open=max(0, int(flags * (1 - elapsed / duration))))
        diams = fruit_diams(rng, t, close_n)
        ripe = int(close_n * min(0.98, max(0.02, rng.uniform(*RIPE) + RIPE_SHIFT)))
        turning = int((close_n - ripe) * rng.uniform(0.5, 0.8))
        dmg = {k: int(close_n * rng.uniform(lo, hi)) for k, lo, hi in
               (("scar", 0.01, 0.04), ("rot", 0.0, 0.012), ("pest", 0.0, 0.02), ("sunburn", 0.0, 0.015))}
        cloud = make_cloud(rng, t, (face, level), diams)
        cloud_bytes = json.dumps(cloud).encode()
        fname = f"spot_{session_id[:8]}_{stop_id:02d}.ply"
        pc = {"file": fname, "points": len(cloud["leaves"]) * 40 + len(cloud["fruits"]) * 300,
              "bytes": len(cloud_bytes) * 37, "sha256": hashlib.sha256(cloud_bytes).hexdigest()}
        clouds[stop_id] = cloud
        st.emit("wand", "sweep_result", stop_id=stop_id, tree_id=tid, part=part,
                close_count=close_n, walk_count_part=parts_walk[f"{face}_{level}"],
                diameters_mm=diams,
                ripeness={"green": close_n - ripe - turning, "turning": turning, "ripe": ripe},
                damage={"count": sum(dmg.values()), "types": dmg},
                radar={"flags": flags, "confirmed": confirmed, "radar_only": flags - confirmed},
                coverage_pct=100.0, duration_s=round(duration, 1), fan_used=True,
                user_chosen=False, pointcloud=pc, methods=SWEEP_METHODS)
        stops.append(pc)
        counters["stop_id"] += 1

    # walking order: zone by zone, core sections in row order; reserves only when the phone activates them
    for z in zones_out:
        secs = [r for r in route if r["zone_id"] == z["id"]]
        counts = []
        for sec in (r for r in secs if not r["reserve"]):
            counts += walk_section(sec)
        reserves = [r for r in secs if r["reserve"]]
        cv = zone_cv(counts)
        if reserves and cv > CV_THRESHOLD:
            st.emit("phone", "route_update", activate=[r["section_id"] for r in reserves], zone_id=z["id"],
                    reason="heterogeneity", cv=round(cv, 4), threshold=CV_THRESHOLD)
            for sec in reserves:
                walk_section(sec)

    st.where.update(section_id=None, trees_in_section=0, step="done")
    st.emit("wand", "status", battery_pct=round(battery(), 1), temp_c=round(rng.uniform(31, 39), 1),
            mode="idle", fps=0.0, warnings=[], **st.where)
    st.emit("phone", "control", action="end")
    st.t_ms += 800
    st.emit("wand", "session_summary", trees_observed=counters["tree_id"], stops_done=counters["stop_id"],
            stops_skipped=0, fruits_walk_total=counters["walk_sum"], files=stops)

    # ------------------------------------------------------------ bundle + truth
    tree_positions = [{"row": t["row"], "idx": t["idx"], "zone": t["zone"], **to_gps(t["x"], t["y"])}
                      for t in trees]
    y_top, y_bot = 3, -(ROWS - 1) * ROW_SPACING_M - 3
    poly = [to_gps(-3, y_bot), to_gps(TREES_PER_ROW * TREE_SPACING_M, y_bot),
            to_gps(TREES_PER_ROW * TREE_SPACING_M, y_top), to_gps(-3, y_top)]
    bundle = {
        "bundle_version": "1.0",
        "session_id": session_id,
        "orchard": {
            "id": orchard_id, "owner_ref": owner_ref, "name": name,
            "species": "citrus", "variety": VARIETY, "trees_declared": ROWS * TREES_PER_ROW,
            "area_ha": round(TREES_PER_ROW * TREE_SPACING_M * ROWS * ROW_SPACING_M / 10_000 + 0.03, 2),
            "polygon": [{"lat": p["lat"], "lon": p["lon"]} for p in poly],
            "origin": {"lat": LAT0, "lon": LON0},
            "zones": zones_out,
            "tree_positions": tree_positions,   # from satellite tree detection, confirmed by operator
        },
        "operator_id": "OPR-007",
        "wand": {"serial": "GW-0002", "firmware": "0.9.3",
                 "model_versions": {"detector": "citrus-yolo-n-2026.11", "tracker": "bytetrack-1.0"}},
        "started_at": start_wall.isoformat(),
        "ended_at": (start_wall + timedelta(milliseconds=st.t_ms)).isoformat(),
        "route": route,
        "stop_policy": STOP_POLICY,
        "seed": seed,
        "messages": [{k: v for k, v in m.items()} for m in st.msgs],
        "files": stops,
    }
    total_fruit = sum(t["total"] for t in trees)
    total_kg = 0.0
    for t in trees:   # true weight: integrate the size distribution of each tree
        mean_w = WEIGHT_A * (t["diam_mean"] ** 3 + 3 * t["diam_mean"] * 36.0) / 1000  # E[d^3] with sd 6
        total_kg += t["total"] * mean_w
    truth = {"seed": seed, "true_fruit": total_fruit, "true_kg": round(total_kg, 1),
             "by_zone": {z["id"]: sum(t["total"] for t in trees if t["zone"] == z["id"]) for z in ZONES}}
    return st, bundle, truth, clouds


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--no-stream", action="store_true")
    args = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    st, bundle, truth, clouds = simulate(args.seed)
    if not args.no_stream:
        with open(OUT / f"session_{args.seed}.ndjson", "w", encoding="utf-8") as f:
            for m in st.msgs:
                f.write(json.dumps(m, ensure_ascii=False) + "\n")
    (OUT / f"bundle_{args.seed}.json").write_text(json.dumps(bundle, ensure_ascii=False), encoding="utf-8")
    (OUT / f"truth_{args.seed}.json").write_text(json.dumps(truth, indent=2), encoding="utf-8")
    (OUT / f"clouds_{args.seed}.json").write_text(json.dumps(clouds), encoding="utf-8")
    n_stops = sum(1 for m in st.msgs if m["type"] == "sweep_result")
    n_trees = sum(1 for m in st.msgs if m["type"] == "tree_observed")
    upd = [m for m in st.msgs if m["type"] == "route_update"]
    print(f"seed {args.seed}: {len(st.msgs)} messages, {n_trees} trees, {n_stops} stops, "
          f"{len(upd)} zone(s) with reserves activated, duration {st.t_ms / 60000:.1f} min, "
          f"true crop {truth['true_kg'] / 1000:.2f} t")


if __name__ == "__main__":
    main()
