"""Steps D-E, pure logic: stop draw sha256-v1, per-tree segmentation, levels, faces, diameters, sweep counts,
frame measures, keyboard parsing, automatic clicks (no camera, no ultralytics, no cv2)."""
import io

import numpy as np
import pytest

from ghalo_wand.autoclick import AutoClicker
from ghalo_wand.button import StdinReader, classify_line
from ghalo_wand.counting import (CountConfig, SectionCounter, SweepCounter, diam_hist, diameter_mm, focal_px,
                                 level_of, ripeness_of)
from ghalo_wand.draw import PI_PART, decide, draw_u_part, pi_tree
from ghalo_wand.vision import box_hue, measure, sharpness


# ---------------------------------------------------------------- draw (contract §10.5)
@pytest.mark.parametrize("seed,tree_id,u,part", [
    (966183841, 0, 0.024301917959219765, "alley_high"),
    (966183841, 1, 0.5900842593132332, "row_high"),
    (966183841, 17, 0.539725729640513, "row_high"),
    (7, 0, 0.18382614969654887, "alley_mid"),
    (7, 42, 0.6468395886097913, "alley_low"),
    (0, 0, 0.6811973287628694, "alley_mid"),
])
def test_draw_reference_vectors(seed, tree_id, u, part):
    got_u, got_part = draw_u_part(seed, tree_id)
    assert got_u == u                                   # exact, not approximately
    assert f"{got_part['face']}_{got_part['level']}" == part


def test_pi_tree_clamp_and_zero_mean():
    pol = {"base_rate": 0.18, "pi_min": 0.03, "pi_max": 0.6}
    assert pi_tree(pol, 10, 10) == 0.18
    assert pi_tree(pol, 100, 10) == 0.6
    assert pi_tree(pol, 0, 10) == 0.03
    assert pi_tree(pol, 0, 0) == 0.18                   # no fruit seen yet: no division by zero


def test_decide_unrounded_and_max_stops():
    pol = {"base_rate": 0.18, "pi_min": 0.03, "pi_max": 0.6, "max_stops": 2}
    d = decide(pol, 966183841, 0, 5, [5], stops_drawn=0)          # u = 0.0243 < pi_min: always drawn
    assert d == {"tree_id": 0, "part": {"face": "alley", "level": "high"}, "pi_tree": 0.18, "pi_part": 1 / 6,
                 "draw_u": 0.024301917959219765, "draw_method": "sha256-v1"}
    assert d["pi_part"] == PI_PART
    assert decide(pol, 966183841, 0, 5, [5], stops_drawn=2) is None
    assert decide(pol, 966183841, 1, 5, [5, 5], stops_drawn=0) is None   # u = 0.59 >= 0.18
    # the mean includes the current tree: 30 fruits among [1, 1, 30] -> ratio 30/10.67 -> pi = 0.506
    d = decide(pol, 7, 3, 30, [1, 1, 30], 0)
    assert d is not None and d["pi_tree"] == 0.18 * (30 / (32 / 3))


# ---------------------------------------------------------------- diameters
def test_diameter_formula_imx219():
    f = focal_px(640)
    assert f == pytest.approx(3.04 / 0.00112 * 640 / 3280)
    assert f == pytest.approx(529.6, abs=0.1)
    assert diameter_mm(25, 1.6, 640) == pytest.approx(25 * 1600 / f)        # ~75.5 mm
    assert diameter_mm(80, 0.45, 640) == pytest.approx(80 * 450 / f)


def test_diam_hist_bins_and_clamping():
    h = diam_hist([39, 40, 44.9, 45, 75.5, 109.9, 130])
    assert h["min_mm"] == 40 and h["bin_mm"] == 5 and len(h["counts"]) == 14
    assert h["counts"][0] == 3 and h["counts"][1] == 1 and h["counts"][7] == 1 and h["counts"][13] == 2
    assert sum(h["counts"]) == 7


def test_levels_and_ripeness():
    cfg = CountConfig()
    assert [level_of(y, cfg) for y in (0.1, 0.5, 0.9)] == ["high", "mid", "low"]
    assert [ripeness_of(h, cfg) for h in (12, 25, 45, 175, None)] == ["ripe", "turning", "green", "ripe", None]


# ---------------------------------------------------------------- segmentation by trunk clicks
def boxes(*tracks):
    """tracks: (id, cy) -> tracker boxes on a 640x480 frame, 24 px wide"""
    return [(tid, 320, cy, 24, 24, 0.8, 15.0) for tid, cy in tracks]


def feed(c, t, *tracks, blurred=False):
    c.add_frame(t, 640, 480, boxes(*tracks), blurred)


def test_fruits_go_to_the_closest_click_and_min_frames():
    c = SectionCounter(CountConfig(min_frames=2))
    feed(c, -1.0, (4, 50))                    # before the first click -> first tree
    feed(c, -0.5, (4, 50))
    assert c.click(0.0) is None               # first click: nothing to send yet
    feed(c, 0.5, (1, 50), (3, 240))           # 1: tree 0, high; 3: seen once -> dropped
    feed(c, 1.0, (1, 50), (5, 400))
    feed(c, 1.5, (5, 400))                    # 5: median 1.25 -> tree 0, low, far from trunk -> row
    feed(c, 2.5, (2, 240))                    # 2: median 2.75 >= boundary 2.0 -> tree 1
    feed(c, 3.0, (2, 240), blurred=True)
    t0 = c.click(4.0)
    assert t0.index == 0 and t0.click_t == 0.0 and t0.walk_count == 3
    assert t0.parts == {"alley_low": 0, "alley_mid": 0, "alley_high": 2, "row_low": 1, "row_mid": 0, "row_high": 0}
    assert t0.frames == 5 and t0.blur_ratio == 0.0
    assert sum(t0.diam_hist["counts"]) == 3
    assert t0.diameters[0] == pytest.approx(diameter_mm(24, 1.6, 640))
    feed(c, 5.0, (2, 240))                    # still tree 1 (already assigned? no: given at the next click)
    t1 = c.close()                            # end of the section: last tree gets the rest
    assert t1.index == 1 and t1.walk_count == 1 and t1.parts["alley_mid"] == 1
    assert t1.frames == 3 and t1.blur_ratio == pytest.approx(1 / 3)
    assert c.close() is None                  # nothing more to send


def test_a_fruit_is_counted_once_even_if_seen_again():
    c = SectionCounter()
    c.click(0.0)
    for t in (0.2, 0.4, 0.6):
        feed(c, t, (9, 100))
    assert c.click(4.0).walk_count == 1
    for t in (4.2, 4.4):
        feed(c, t, (9, 100))                  # the tracker gives the same id again: ignored
    assert c.close().walk_count == 0


def test_face_uses_half_gap_to_the_neighbour_on_its_side():
    c = SectionCounter()
    for t in (0.0, 4.0, 12.0):
        c.clicks.append(t)
    # tree 1 at 4 s: before it the half gap is 2 s, after it 4 s
    assert c.face_of(1, 3.2) == "alley"       # 0.8 / 2 = 0.4
    assert c.face_of(1, 2.8) == "row"         # 1.2 / 2 = 0.6
    assert c.face_of(1, 5.9) == "alley"       # 1.9 / 4 = 0.475
    assert c.face_of(1, 6.5) == "row"         # 2.5 / 4
    single = SectionCounter(CountConfig(default_gap_s=4.0))
    single.clicks.append(10.0)
    assert single.face_of(0, 11.0) == "alley" and single.face_of(0, 11.5) == "row"


def test_min_frames_option_and_no_click_section():
    c = SectionCounter(CountConfig(min_frames=3))
    c.click(0.0)
    feed(c, 0.1, (1, 100))
    feed(c, 0.2, (1, 100))
    assert c.close().walk_count == 0
    assert SectionCounter().close() is None


def test_speed_per_tree_window():
    c = SectionCounter()
    c.click(0.0)
    c.add_speed(0.5, 0.6)
    c.add_speed(1.5, 0.8)
    c.add_speed(3.0, 1.2)                     # after the boundary (2.0): next tree
    assert c.click(4.0).speed_mps == pytest.approx(0.7)
    assert c.close().speed_mps == pytest.approx(1.2)


def test_sweep_counter():
    s = SweepCounter(CountConfig(min_frames=2))
    s.add_frame(0, 640, 480, [(1, 100, 100, 80, 78, .9, 12.0), (2, 300, 300, 70, 70, .9, 40.0),
                              (3, 50, 50, 60, 60, .9, 25.0)])
    s.add_frame(1, 640, 480, [(1, 100, 100, 80, 80, .9, 14.0), (2, 300, 300, 70, 70, .9, 42.0)])
    assert s.fruits_found == 2
    r = s.result()
    assert r["close_count"] == 2 and r["ripeness"] == {"green": 1, "turning": 0, "ripe": 1}
    assert r["diameters_mm"] == [round(diameter_mm(80, 0.45, 640), 1), round(diameter_mm(70, 0.45, 640), 1)]


# ---------------------------------------------------------------- frame measures (numpy)
def test_hue_blur_and_light():
    img = np.zeros((480, 640, 3), dtype=np.uint8)
    img[:, :] = (0, 128, 255)                 # B, G, R: orange, OpenCV hue = 30 deg / 2 = 15
    assert box_hue(img, 320, 240, 40, 40) == pytest.approx(15.06, abs=0.1)
    var, gray = sharpness(img)
    assert var == 0 and gray > 100
    rng = np.random.default_rng(0)
    noisy = rng.integers(0, 255, (480, 640, 3), dtype=np.uint8)
    obs = measure(noisy, 1234, [(7, 320, 240, 40, 40, 0.9)], blur_threshold=50)
    assert not obs.blurred and obs.t_ms == 1234 and obs.frame_w == 640 and obs.tracks[0][0] == 7
    assert measure(img, 0, [], 50).blurred


# ---------------------------------------------------------------- keyboard
def test_keyboard_lines():
    assert classify_line("\n") == ("button", "short")
    assert classify_line("l\n") == ("button", "long")
    assert classify_line('{"type":"gps_fix"}\r\n') == ("json", '{"type":"gps_fix"}')
    assert classify_line("xyz") is None


def test_stdin_reader_dispatches_and_survives_eof():
    presses, jsons, events = [], [], []
    r = StdinReader(jsons.append, presses.append, events.append, stream=io.StringIO('\nl\n{"a":1}\nzz\n'))
    r._run()                                  # in the caller's thread for the test
    assert presses == ["short", "long"] and jsons == ['{"a":1}']
    assert any("stdin fermé" in e for e in events)
    events.clear()
    StdinReader(None, presses.append, events.append, stream=io.StringIO(""))._run()   # headless: EOF at once
    assert any("clavier indisponible" in e for e in events)


# ---------------------------------------------------------------- automatic presses (video simulation)
def test_autoclicker_script():
    a = AutoClicker(period_s=4.0, sweep_s=6.0, gap_s=1.0)
    assert a.presses(0.0, "wait_section", 0, 2) == []
    assert a.presses(1.0, "wait_section", 0, 2) == ["long"]
    assert a.presses(2.0, "walking", 0, 2) == []
    assert a.presses(3.0, "walking", 0, 2) == ["short"]          # half a period after the start
    assert a.presses(7.0, "walking", 1, 2) == ["short"]
    assert a.presses(8.0, "walking", 2, 2) == []
    assert a.presses(9.0, "walking", 2, 2) == ["long"]           # half a period after the last click
    assert a.presses(9.5, "wait_sweep", 0, 2) == ["short"]
    assert a.presses(12.0, "sweeping", 0, 2) == []
    assert a.presses(15.5, "sweeping", 0, 2) == ["short"]
