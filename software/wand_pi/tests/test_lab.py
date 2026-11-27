"""Lab mode (app « Ghalogram Labo »): photo / video / whole tree captures, saved files, ground truth."""
import json

import numpy as np
import pytest

from ghalo_wand.lab import LabMode, weight_g, yolo_lines
from ghalo_wand.vision import Observation

cv2 = pytest.importorskip("cv2")


class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


def frame():
    f = np.zeros((480, 640, 3), np.uint8)
    f[200:260, 300:360] = (0, 140, 255)
    return f


def obs(tracks):
    return Observation(t_ms=0, frame_w=640, frame_h=480, tracks=tracks)


@pytest.fixture
def lab(tmp_path):
    sent, clock = [], Clock()
    lab = LabMode(tmp_path, sent.append, on_event=lambda t: None, clock=clock, min_frames=2, fps=lambda: 3.0)
    lab.sent, lab.clock = sent, clock
    return lab


def types(sent):
    return [m["type"] for m in sent]


def test_photo_counts_detections_and_saves_labels(lab, tmp_path):
    lab.handle({"type": "lab_start", "mode": "photo", "distance_m": 0.5, "label": {"orchard": "Essai", "tree": "R3-T7"}})
    assert not lab.wants_frames
    lab.press("short")
    assert lab.wants_frames
    boxes = [(None, 330.0, 230.0, 60.0, 60.0, 0.9), (None, 100.0, 100.0, 50.0, 48.0, 0.8)]
    lab.on_frame(frame(), obs([]), detect=lambda f: boxes)
    assert not lab.wants_frames
    res = next(m for m in lab.sent if m["type"] == "lab_result")
    assert res["count"] == 2 and res["mode"] == "photo"
    d = tmp_path / res["capture_id"]
    for f in ("raw.jpg", "annotated.jpg", "raw.txt", "result.json"):
        assert (d / f).is_file()
    assert len((d / "raw.txt").read_text().splitlines()) == 2
    full = json.loads((d / "result.json").read_text(encoding="utf-8"))
    assert full["label"]["tree"] == "R3-T7" and len(full["diameters_mm"]) == 2
    # 60 px at 0.5 m on a 640 px image: 60 * 500 / (3.04 / 0.00112 * 640 / 3280) = 56.6 mm
    assert full["diameters_mm"][0] == pytest.approx(56.6, abs=0.1)
    assert full["weight_kg"] == pytest.approx(sum(weight_g(d, 5.25e-4, 3) for d in full["diameters_mm"]) / 1000, abs=0.002)


def test_tree_recording_counts_each_track_once(lab, tmp_path):
    lab.handle({"type": "lab_start", "mode": "tree", "distance_m": 1.0})
    lab.press("short")                                    # start
    assert lab.recording and lab.wants_frames and lab.reset_tracker
    for i in range(6):
        lab.clock.t += 0.5
        tracks = [(1, 300.0, 200.0, 40.0, 40.0, 0.9), (2, 100.0, 100.0, 30.0, 30.0, 0.8)]
        if i == 3:
            tracks.append((3, 50.0, 50.0, 20.0, 20.0, 0.5))   # seen once: not counted
        lab.on_frame(frame(), obs(tracks))
    assert lab.live()["lab_count"] == 2
    lab.press("short")                                    # stop
    res = next(m for m in lab.sent if m["type"] == "lab_result")
    assert res["count"] == 2 and res["max_in_frame"] == 3 and res["tracks_total"] == 3 and res["frames"] == 6
    d = tmp_path / res["capture_id"]
    for f in ("raw.mp4", "annotated.mp4", "frames.jsonl", "result.json"):
        assert (d / f).is_file() and (d / f).stat().st_size > 0
    assert len((d / "frames.jsonl").read_text().splitlines()) == 6
    assert list((d / "keyframes").glob("*.jpg"))


def test_long_press_cancels_and_deletes(lab, tmp_path):
    lab.handle({"type": "lab_start", "mode": "video"})
    lab.press("short")
    lab.on_frame(frame(), obs([(1, 300.0, 200.0, 40.0, 40.0, 0.9)]))
    lab.press("long")
    assert not lab.recording and "lab_result" not in types(lab.sent)
    assert list(tmp_path.iterdir()) == []


def test_ground_truth_is_written_into_the_result(lab, tmp_path):
    lab.handle({"type": "lab_start", "mode": "photo"})
    lab.press("short")
    lab.on_frame(frame(), obs([]), detect=lambda f: [(None, 330.0, 230.0, 60.0, 60.0, 0.9)])
    cid = next(m for m in lab.sent if m["type"] == "lab_result")["capture_id"]
    lab.handle({"type": "lab_truth", "capture_id": cid, "count": 3, "weight_kg": 0.55, "tags": ["contre-jour"],
                "notes": "deux oranges cachées"})
    full = json.loads((tmp_path / cid / "result.json").read_text(encoding="utf-8"))
    assert full["ground_truth"]["count"] == 3 and full["ground_truth"]["tags"] == ["contre-jour"]
    assert "lab_truth_saved" in types(lab.sent)
    lab.handle({"type": "lab_truth", "capture_id": "../etc", "count": 1})
    assert lab.sent[-1]["type"] == "lab_error"


def test_inactive_lab_ignores_presses_and_session_takes_over(lab):
    lab.press("short")
    assert not lab.wants_frames
    lab.handle({"type": "lab_start", "mode": "video"})
    lab.press("short")
    lab.stop_for_session()
    assert not lab.active and not lab.recording


def test_yolo_lines_are_normalised():
    assert yolo_lines([(None, 320.0, 240.0, 64.0, 48.0, 0.9)], 640, 480) == "0 0.500000 0.500000 0.100000 0.100000\n"
