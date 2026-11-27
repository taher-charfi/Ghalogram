"""The real orange detector (app/vision/detector.py) and how the analyser uses it.

The other tests run the demo analyser (DETECTOR_MODEL="" in conftest.py). These load the model file
directly and are skipped when onnxruntime or models/oranges-yolo11n.onnx is not there.
"""
import hashlib
import io
import random
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFilter

from app.vision import analyzer
from app.vision.detector import Box, OrangeDetector, nms

MODEL = Path(__file__).resolve().parent.parent / "models" / "oranges-yolo11n.onnx"


def orchard_photo(n_side: int = 5, size: int = 640) -> Image.Image:
    """Leaves, and n_side x n_side oranges on a regular grid."""
    rng = random.Random(3)
    im = Image.new("RGB", (size, size), (40, 80, 35))
    d = ImageDraw.Draw(im)
    for _ in range(1500):
        x, y = rng.randrange(size), rng.randrange(size)
        d.ellipse((x, y, x + rng.randint(8, 20), y + rng.randint(5, 12)),
                  fill=(rng.randint(20, 70), rng.randint(70, 120), rng.randint(20, 50)))
    step = size // n_side
    for i in range(n_side):
        for j in range(n_side):
            x, y = step // 2 + i * step, step // 2 + j * step
            d.ellipse((x - 17, y - 17, x + 17, y + 17), fill=(240, 150, 30))
            d.ellipse((x - 9, y - 11, x - 1, y - 3), fill=(255, 190, 90))
    return im.filter(ImageFilter.GaussianBlur(1))


def test_nms_keeps_one_box_per_fruit():
    boxes = np.array([[0, 0, 10, 10], [1, 1, 11, 11], [50, 50, 60, 60]], np.float32)
    keep = nms(boxes, np.array([.9, .8, .7], np.float32), iou=.5)
    assert sorted(keep) == [0, 2]


def test_parts_follow_the_place_on_the_photo():
    frame = (0, 0, 1, 1)
    assert analyzer.part_of(Box(.45, .05, .55, .1, .9), frame) == "alley_high"    # centre, top
    assert analyzer.part_of(Box(.02, .45, .08, .55, .9), frame) == "row_mid"      # side, middle
    assert analyzer.part_of(Box(.9, .9, .95, .95, .9), frame) == "row_low"


@pytest.fixture(scope="module")
def detector():
    pytest.importorskip("onnxruntime")
    if not MODEL.is_file():
        pytest.skip("model file not present")
    return OrangeDetector(MODEL)


def test_detector_counts_the_oranges(detector):
    assert len(detector.detect(orchard_photo(), tiles=False)) == 25


def test_analyser_uses_the_model(detector, monkeypatch):
    monkeypatch.setattr(analyzer, "get_detector", lambda: detector)
    b = io.BytesIO()
    orchard_photo().save(b, "JPEG", quality=92)
    raw = b.getvalue()
    sha = hashlib.sha256(raw).hexdigest()

    tree = analyzer.analyze(raw, sha, "tree", "Maltaise demi-sanguine")
    assert tree.data["model"] == "oranges-yolo11n"
    assert 22 <= tree.data["walk_count"] <= 28
    assert sum(tree.data["parts"].values()) == tree.data["walk_count"]
    assert tree.data["parts"]["alley_mid"] > 0 and tree.data["parts"]["row_mid"] > 0
    assert sum(tree.data["diam_hist"]["counts"]) == tree.data["walk_count"]
    assert tree.data["quality"]["blur_ratio"] in (0.0, 1.0)

    sweep = analyzer.analyze(raw, sha, "sweep", "Maltaise demi-sanguine", face="alley", level="mid", walk_count_part=4)
    n = sweep.data["close_count"]
    assert n == 25 and len(sweep.data["diameters_mm"]) == n
    assert sum(sweep.data["ripeness"].values()) == n
    assert sweep.data["ripeness"]["ripe"] >= 20                  # orange discs read as ripe
    Image.open(io.BytesIO(sweep.annotated_jpeg)).verify()
