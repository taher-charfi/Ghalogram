"""Steps D-E through WandSession: fake clock, fake vision feed and button presses -> tree_observed, stop_request,
sweep_progress, sweep_result, session_summary. Every message the wand emits is checked against the contract schema."""
from conftest import assert_valid

from ghalo_wand.autoclick import AutoClicker
from ghalo_wand.draw import draw_u_part
from ghalo_wand.session import WandSession
from ghalo_wand.vision import Observation

SID = "3f6c1a2e-0000-4000-8000-0000000000d1"
START = {"lat": 36.6480, "lon": 10.5950, "acc_m": 3.0}
END = {"lat": 36.6480, "lon": 10.5950 + 30 / 89_500, "acc_m": 3.0}        # ~30 m east: 4 trees, spacing ~10 m
SEED = 966183841                                                          # tree 0: u = 0.0243 -> always drawn


def section(sid, row=3, n=4, reserve=False, **kw):
    return {"section_id": sid, "row_id": row, "alley_id": row, "side": "left", "first_tree_idx": 5,
            "direction": -1, "trees_expected": n, "reserve": reserve, "start": START, "end": END, **kw}


def start_msg(route, seed=SEED, max_stops=30):
    return {"v": "1.0", "type": "session_start", "session_id": SID, "seq": 0, "t_ms": 0,
            "orchard_id": "GH-TEST", "species": "citrus", "variety": "Maltaise demi-sanguine", "seed": seed,
            "route": route, "stop_policy": {"base_rate": .18, "pi_min": .03, "pi_max": .6, "max_stops": max_stops}}


class Rig:
    """A session with a fake clock; `run(seconds)` advances time and feeds one frame every 0.25 s."""

    def __init__(self, clock, route, seed=SEED, max_stops=30, **kw):
        self.clock, self.out, self.events = clock, [], []
        self.s = WandSession(self.out.append, clock=clock, temp=lambda: 50.0, battery=lambda: 90.0,
                             fps=lambda: 3.2, on_event=self.events.append, **kw)
        self.seq = 1
        self.s.handle(start_msg(route, seed=seed, max_stops=max_stops))
        self.visible = []                       # [(track_id, cy)] in view right now

    def phone(self, mtype, **body):
        self.s.handle({"v": "1.0", "type": mtype, "session_id": SID, "seq": self.seq, "t_ms": 0, **body})
        self.seq += 1

    def run(self, seconds, step=0.25, blurred=False, gray=120.0):
        for _ in range(round(seconds / step)):
            self.clock.t += step
            tracks = [(tid, 320, cy, 24, 24, 0.8, 15.0) for tid, cy in self.visible]
            self.s.on_observation(Observation(int(self.clock.t * 1000), 640, 480, tracks, blurred, gray))

    def types(self):
        return [m["type"] for m in self.out if m["type"] != "status"]

    def of(self, mtype):
        return [m for m in self.out if m["type"] == mtype]


def test_full_walk_with_a_stop_and_a_sweep(clock):
    r = Rig(clock, [section(1, n=3)])
    r.s.press("long")                                   # start section 1
    r.phone("gps_fix", **START, speed_mps=0.6, heading_deg=90)
    assert r.s.step == "walking" and r.s.mode == "walk"
    # tree 0: fruits 1, 2 high near the trunk; tree 1: fruit 3 mid
    r.visible = [(1, 60), (2, 80)]
    r.run(1.0)
    r.s.press("short")                                  # trunk 0 at walk time 1.0
    r.run(1.0)
    r.visible = [(3, 240)]
    r.run(2.0)
    r.s.press("short")                                  # trunk 1 at 4.0: tree 0 is sent, and drawn (u = 0.024)
    tree0 = r.of("tree_observed")[0]
    assert tree0["tree_id"] == 0 and tree0["walk_count"] == 2 and tree0["parts"]["alley_high"] == 2
    assert tree0["tree_idx"] == 5 and tree0["row_id"] == 3 and tree0["side"] == "left" and tree0["section_id"] == 1
    assert tree0["gps"] == START and tree0["methods"] == {"diameter": "bbox-fixed-distance", "face": "time-from-trunk", "level": "image-third"}
    assert "canopy" not in tree0 and "occlusion_est" not in tree0["quality"]
    assert tree0["quality"]["speed_mps"] == 0.6 and tree0["quality"]["frames"] == 9
    stop = r.of("stop_request")[0]
    u, part = draw_u_part(SEED, 0)
    assert stop == {**stop, "stop_id": 0, "tree_id": 0, "part": part, "pi_tree": 0.18, "pi_part": 1 / 6,
                    "draw_u": u, "draw_method": "sha256-v1"}
    assert r.s.step == "wait_sweep" and r.s.mode == "stop"

    # close sweep: first short press starts it (no trunk click), second ends it
    r.s.press("short")
    assert r.s.step == "sweeping" and len(r.s._clicks) == 2
    r.visible = [(10, 100), (11, 300)]
    r.run(3.0)
    progress = r.of("sweep_progress")
    assert len(progress) == 3 and progress[-1]["fruits_found"] == 2 and progress[-1]["radar_flags_open"] == 0
    assert progress[0]["coverage_pct"] == 2.5                       # 1 s of the 40 s target
    r.s.press("short")
    res = r.of("sweep_result")[0]
    assert res["close_count"] == 2 and res["walk_count_part"] == 2 and len(res["diameters_mm"]) == 2
    assert res["user_chosen"] is False and res["fan_used"] is False and "pointcloud" not in res
    assert res["methods"] == {"diameter": "bbox-fixed-distance", "coverage": "time", "ripeness": "hue"}
    assert res["ripeness"]["ripe"] == 2 and res["duration_s"] == 3.0
    assert r.s.step == "walking"

    # walk on: the stop did not stretch the walk clock (tree 1's window is still 2 s before its click)
    r.visible = [(3, 240)]
    r.run(1.0)
    r.visible = []
    r.run(1.0)
    r.s.press("short")                                  # trunk 2: tree 1 sent
    r.run(1.0)
    r.s.press("long")                                   # end of section: tree 2 (the last one) sent
    trees = r.of("tree_observed")
    assert [t["tree_id"] for t in trees] == [0, 1, 2] and [t["tree_idx"] for t in trees] == [5, 4, 3]
    assert trees[1]["walk_count"] == 1 and trees[1]["parts"]["alley_mid"] + trees[1]["parts"]["row_mid"] == 1
    assert r.s.step == "done"
    r.phone("control", action="end")
    summ = r.of("session_summary")[0]
    assert summ["trees_observed"] == 3 and summ["fruits_walk_total"] == 3
    assert summ["stops_done"] == 1 and summ["stops_skipped"] == 0
    assert r.types()[:5] == ["tree_observed", "stop_request", "sweep_progress", "sweep_progress", "sweep_progress"]
    assert_valid(r.out)
    st = [m for m in r.out if m["type"] == "status"][0]
    assert st["step"] == "wait_section" and st["section_id"] is None


def test_status_fields_and_modes(clock):
    r = Rig(clock, [section(1, n=4)])
    r.s.press("long")
    r.s.press("short")
    r.s.tick()
    st = r.out[-1]
    assert st["step"] == "walking" and st["section_id"] == 1 and st["trees_in_section"] == 1
    assert st["mode"] == "walk" and st["fps"] == 3.2
    assert_valid(r.out)


def test_trunk_clicks_refused_while_a_stop_is_pending_and_skip_stop(clock):
    r = Rig(clock, [section(1, n=4)])
    r.s.press("long")
    r.s.press("short")
    r.run(1)
    r.s.press("short")                                  # tree 0 drawn
    assert r.s.step == "wait_sweep"
    r.s.press("long")                                   # refused: a stop is pending
    assert r.s.section is not None and any("refusé" in e for e in r.events)
    r.phone("control", action="skip_stop")
    assert r.s.pending is None and r.s.stops_skipped == 1 and r.s.step == "walking"
    r.s.press("short")
    assert len(r.s._clicks) == 3
    r.phone("control", action="end")
    summ = r.of("session_summary")[0]
    assert summ["stops_skipped"] == 1 and summ["trees_observed"] == 3
    assert_valid(r.out)


def test_auto_end_of_section_after_the_last_expected_click(clock):
    r = Rig(clock, [section(1, n=2, start=None, end=None), section(2, n=2)], auto_close_s=4.0)
    r.s.press("long")
    r.s.press("short")
    r.run(2)
    r.s.press("short")                                  # 2/2: tree 0 sent (drawn -> sweep it quickly)
    r.s.press("short")
    r.run(1)
    r.s.press("short")
    assert r.s.step == "walking"
    r.run(3.75)
    assert r.s.step == "walking"
    r.run(0.25)                                         # 4 s of walking without a click
    assert r.s.step == "wait_section" and len(r.of("tree_observed")) == 2
    r.s.press("long")
    assert r.s.section.section_id == 2
    assert_valid(r.out)


def test_route_update_activates_reserve_sections(clock):
    r = Rig(clock, [section(1, n=2), section(7, row=4, n=2, reserve=True)])
    assert r.s.route.order == [1]
    r.s.press("long")
    r.s.press("long")                                   # ended early, no click
    assert r.s.step == "done" and not r.of("tree_observed")
    r.phone("route_update", activate=[7], zone_id="Z1", reason="heterogeneity", cv=0.41, threshold=0.35)
    assert r.s.step == "wait_section"
    r.s.press("long")
    assert r.s.section.section_id == 7 and r.s.section.row_id == 4
    r.s.tick()
    assert r.out[-1]["section_id"] == 7
    assert_valid(r.out)


def test_too_fast_and_tree_skipped_warnings(clock):
    r = Rig(clock, [section(1, n=4)])
    r.phone("gps_fix", **START, speed_mps=0.6, heading_deg=90)
    r.s.press("long")
    r.s.press("short")                                  # trunk at START
    r.s.tick()
    assert r.out[-1]["warnings"] == []
    far = {**START, "lon": START["lon"] + 20 / 89_500}  # ~20 m > 1.7 x 10 m, no click
    r.phone("gps_fix", **far, speed_mps=1.4, heading_deg=90)
    r.s.tick()
    assert set(r.out[-1]["warnings"]) == {"too_fast", "tree_skipped"}
    r.s.press("short")                                  # a click resets the reference position
    r.phone("gps_fix", **far, speed_mps=0.7, heading_deg=90)
    r.s.tick()
    assert r.out[-1]["warnings"] == []
    assert_valid(r.out)


def test_blur_and_low_light_warnings(clock):
    r = Rig(clock, [section(1, n=4)])
    r.s.press("long")
    r.run(2, blurred=True, gray=20.0)
    r.s.tick()
    assert set(r.out[-1]["warnings"]) == {"blur", "low_light"}


def test_pause_ignores_clicks_and_vision(clock):
    r = Rig(clock, [section(1, n=4)])
    r.s.press("long")
    r.phone("control", action="pause")
    assert r.s.mode == "idle"
    r.s.press("short")
    r.visible = [(1, 100)]
    r.run(2)
    assert r.s._clicks == [] and r.s.counter._tracks == {}
    r.phone("control", action="resume")
    assert r.s.mode == "walk"
    r.s.press("short")
    assert len(r.s._clicks) == 1 and r.s._clicks[0][2] == 0.0      # the pause did not move the walk clock


def test_v10_route_without_side_does_not_crash(clock):
    r = Rig(clock, [{"section_id": 1, "row_id": 2, "trees_expected": 12}])
    r.s.press("long")
    r.s.press("short")
    r.run(1)
    r.s.press("long")
    t = r.of("tree_observed")[0]
    assert t["side"] == "left" and t["row_id"] == 2 and t["tree_idx"] == 0
    assert t["gps"]["acc_m"] == 100000.0                # no fix, no planned position: said by the accuracy
    assert_valid(r.out)


def test_gps_falls_back_to_the_planned_position(clock):
    r = Rig(clock, [section(1, n=4)], seed=7)            # seed 7: trees 0 and 1 are not drawn
    r.phone("gps_fix", lat=36.7, lon=10.6, acc_m=15.0, speed_mps=0.5, heading_deg=0)   # too imprecise
    r.s.press("long")
    r.s.press("short")
    r.run(1)
    r.s.press("short")
    r.run(1)
    r.s.press("long")
    g = [t["gps"] for t in r.of("tree_observed")]
    assert g[0] == START
    assert abs(g[1]["lon"] - (START["lon"] + (END["lon"] - START["lon"]) / 3)) < 1e-12


def test_user_sweep_is_not_drawn_and_marked(clock):
    r = Rig(clock, [section(1, n=4)])
    r.s.press("long")
    r.s.press("short")
    r.run(1)
    r.s.press("short")                                  # tree 0 drawn: skip it
    r.phone("control", action="skip_stop")
    r.phone("control", action="user_sweep", tree_id=0)
    assert r.s.step == "wait_sweep"
    r.s.press("short")
    r.visible = [(20, 200)]
    r.run(1)
    r.s.press("short")
    res = r.of("sweep_result")[0]
    assert res["user_chosen"] is True and res["stop_id"] == 1 and res["tree_id"] == 0
    assert res["part"] == {"face": "alley", "level": "mid"}
    assert [m["stop_id"] for m in r.of("stop_request")] == [0]            # no stop_request for the user sweep
    assert r.s.stops_done == 0 and r.s.stops_skipped == 1
    assert_valid(r.out)


def test_end_during_a_section_sends_the_last_tree(clock):
    r = Rig(clock, [section(1, n=4)])
    r.s.press("long")
    r.s.press("short")
    r.run(1)
    r.phone("control", action="end")
    assert len(r.of("tree_observed")) == 1
    summ = r.of("session_summary")[0]
    assert summ["trees_observed"] == 1
    # tree 0 is drawn by the seed and can no longer be swept: counted as skipped
    assert r.of("stop_request") and summ["stops_skipped"] == 1
    assert_valid(r.out)


def test_zero_fruit_trees_and_max_stops(clock):
    r = Rig(clock, [section(1, n=6)], seed=7, max_stops=1)
    for _ in range(6):
        r.s.press("short") if r.s.step == "walking" else r.s.press("long")
        r.run(1)
        if r.s.step == "wait_sweep":
            r.s.press("short")
            r.s.press("short")
    r.s.press("long")
    stops = r.of("stop_request")
    assert len(stops) == 1                              # max_stops respected
    assert all(t["walk_count"] == 0 for t in r.of("tree_observed"))


def test_video_style_simulation_runs_to_the_end(clock):
    """canne.py --video --clics-auto: the AutoClicker presses the button on the (video) clock."""
    r = Rig(clock, [section(1, n=3), section(2, row=4, n=2)], sweep_target_s=6.0)
    auto = AutoClicker(period_s=4.0, sweep_s=6.0)
    tid = 0
    for i in range(400):                                # 100 s of "video"
        if i % 8 == 0:
            tid += 1
        r.visible = [(tid, 100 + 40 * (i % 7)), (1000 + tid, 400)]
        r.run(0.25)
        sec = r.s.section
        for p in auto.presses(clock.t, r.s.step, len(r.s._clicks), sec.trees_expected if sec else 0):
            r.s.press(p)
        if i % 8 == 0:
            r.s.tick()
        if r.s.step == "done":
            break
    assert r.s.step == "done"
    r.phone("control", action="end")
    assert len(r.of("tree_observed")) == 5 and r.of("sweep_result")
    assert all(s["coverage_pct"] == 100.0 for s in r.of("sweep_result"))
    assert sum(len(s["diameters_mm"]) for s in r.of("sweep_result")) > 0
    assert_valid(r.out)
