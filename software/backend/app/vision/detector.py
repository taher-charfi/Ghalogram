"""Orange detector: the team's YOLO11n model (ai/, trained at 416 px, one class), run with ONNX Runtime.

No torch and no Ultralytics on the server: the exported `best.onnx` is read by onnxruntime, the letterbox,
decoding and non-maximum suppression are done here with numpy.

A whole tree seen from the alley puts each orange at a few pixels once shrunk to 416 px, so large photos are
also cut into overlapping tiles (each tile is closer to the scale the model was trained on) and the boxes of
the whole photo and of the tiles are merged.

`get_detector()` returns None when onnxruntime is not installed or the model file is missing: the analyser
then falls back to its demo figures and says so on the photo.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Box:
    """One detected fruit, in fractions of the photo (0..1)."""
    x0: float
    y0: float
    x1: float
    y1: float
    conf: float

    @property
    def cx(self) -> float:
        return (self.x0 + self.x1) / 2

    @property
    def cy(self) -> float:
        return (self.y0 + self.y1) / 2


def nms(boxes: np.ndarray, scores: np.ndarray, iou: float) -> list[int]:
    """Greedy non-maximum suppression; boxes are x0, y0, x1, y1."""
    order = scores.argsort()[::-1]
    keep = []
    area = (boxes[:, 2] - boxes[:, 0]) * (boxes[:, 3] - boxes[:, 1])
    while order.size:
        i = order[0]
        keep.append(int(i))
        if order.size == 1:
            break
        rest = order[1:]
        xx0 = np.maximum(boxes[i, 0], boxes[rest, 0])
        yy0 = np.maximum(boxes[i, 1], boxes[rest, 1])
        xx1 = np.minimum(boxes[i, 2], boxes[rest, 2])
        yy1 = np.minimum(boxes[i, 3], boxes[rest, 3])
        inter = np.clip(xx1 - xx0, 0, None) * np.clip(yy1 - yy0, 0, None)
        o = inter / (area[i] + area[rest] - inter + 1e-9)
        order = rest[o < iou]
    return keep


class OrangeDetector:
    def __init__(self, model_path: Path, conf: float = 0.36, iou: float = 0.5, imgsz: int = 416):
        import onnxruntime as ort   # optional dependency

        opts = ort.SessionOptions()
        opts.log_severity_level = 3
        self.session = ort.InferenceSession(str(model_path), opts, providers=["CPUExecutionProvider"])
        self.input = self.session.get_inputs()[0].name
        shape = self.session.get_inputs()[0].shape
        self.imgsz = shape[2] if isinstance(shape[2], int) else imgsz
        self.conf, self.iou = conf, iou
        self.model_id = Path(model_path).stem          # e.g. oranges-yolo11n

    # ------------------------------------------------------------------ one square input
    def _run(self, im: Image.Image) -> tuple[np.ndarray, np.ndarray]:
        """Boxes (pixels of `im`) and scores for one image, letterboxed to the model size."""
        w, h = im.size
        s = self.imgsz / max(w, h)
        nw, nh = max(1, round(w * s)), max(1, round(h * s))
        canvas = Image.new("RGB", (self.imgsz, self.imgsz), (114, 114, 114))
        px, py = (self.imgsz - nw) // 2, (self.imgsz - nh) // 2
        canvas.paste(im.resize((nw, nh), Image.BILINEAR), (px, py))
        x = np.asarray(canvas, dtype=np.float32).transpose(2, 0, 1)[None] / 255.0
        out = self.session.run(None, {self.input: x})[0][0]          # (4 + classes, anchors)
        if out.shape[0] > out.shape[1]:
            out = out.T
        scores = out[4:].max(axis=0)
        sel = scores >= self.conf
        if not sel.any():
            return np.zeros((0, 4), np.float32), np.zeros(0, np.float32)
        cx, cy, bw, bh = out[0, sel], out[1, sel], out[2, sel], out[3, sel]
        b = np.stack([cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2], axis=1)
        b[:, [0, 2]] = (b[:, [0, 2]] - px) / s
        b[:, [1, 3]] = (b[:, [1, 3]] - py) / s
        b[:, [0, 2]] = b[:, [0, 2]].clip(0, w)
        b[:, [1, 3]] = b[:, [1, 3]].clip(0, h)
        return b, scores[sel]

    # ------------------------------------------------------------------ whole photo
    def detect(self, im: Image.Image, tiles: bool = True) -> list[Box]:
        w, h = im.size
        all_b, all_s = [], []
        b, s = self._run(im)
        all_b.append(b)
        all_s.append(s)
        n = round(max(w, h) / (self.imgsz * 1.6)) if tiles else 0
        if n >= 2:                                       # n x n overlapping tiles
            tw, th = w / n * 1.25, h / n * 1.25
            for i in range(n):
                for j in range(n):
                    x0 = min(max(0, i * w / n - (tw - w / n) / 2), w - tw)
                    y0 = min(max(0, j * h / n - (th - h / n) / 2), h - th)
                    crop = im.crop((round(x0), round(y0), round(x0 + tw), round(y0 + th)))
                    b, s = self._run(crop)
                    if len(b):
                        b = b + np.array([round(x0), round(y0), round(x0), round(y0)], np.float32)
                        all_b.append(b)
                        all_s.append(s)
        boxes = np.concatenate(all_b) if all_b else np.zeros((0, 4), np.float32)
        scores = np.concatenate(all_s) if all_s else np.zeros(0, np.float32)
        if not len(boxes):
            return []
        keep = nms(boxes, scores, self.iou)
        return [Box(float(boxes[k, 0] / w), float(boxes[k, 1] / h), float(boxes[k, 2] / w), float(boxes[k, 3] / h),
                    float(scores[k])) for k in keep]


@lru_cache
def get_detector() -> OrangeDetector | None:
    from ..config import get_settings

    s = get_settings()
    path = s.detector_model
    if not path or not Path(path).is_file():
        log.warning("orange detector: model file not found (%s), photos use the demo analyser", path)
        return None
    try:
        return OrangeDetector(Path(path), conf=s.detector_conf)
    except ImportError:
        log.warning("orange detector: onnxruntime is not installed, photos use the demo analyser")
        return None
