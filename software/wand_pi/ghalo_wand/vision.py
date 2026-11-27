"""Frames -> tracked orange boxes, in a thread of its own (step D).

The detector takes ~315 ms per frame on the Pi 4 (about 3 fps). Running it in the asyncio thread would freeze
Bluetooth for that long at every frame, so it runs here and hands each result (an Observation) to the session
through a callback (canne.py moves it onto the asyncio loop).

Sources:
* PiCameraSource: Camera Module v2 through picamera2, 640x480. picamera2's "RGB888" format gives the pixels in
  B, G, R order, which is what OpenCV and ultralytics expect (same choice as ai/pi/test_oranges_pi.py).
  Time base: time.monotonic(), the session's clock.
* VideoSource: a video file, frames taken in order (one out of `step`). Time base: the VIDEO time, so a run on
  the same file always gives the same messages (tests, demo). The session clock is then the video clock.
* no source (--sans-camera): no Vision at all; the session still works, every tree has 0 fruit.

Detector: ultralytics YOLO (NCNN export) + ByteTrack, the same call and settings as the team's test script.
ultralytics, cv2 and picamera2 are imported only when used: the PC tests run without them.

Frame measures (numpy only, cheap): per box the median hue of its centre (OpenCV scale 0-180), the blur
(variance of the Laplacian of the grey image, below a threshold = blurred) and the mean grey level (light).
"""
import threading
import time
from dataclasses import dataclass, field
from typing import Callable

import numpy as np


@dataclass
class Observation:
    t_ms: int                      # source time (camera: monotonic clock; video: video time)
    frame_w: int
    frame_h: int
    tracks: list = field(default_factory=list)   # (track_id, cx, cy, w, h, conf, hue) in pixels
    blurred: bool = False
    mean_gray: float = 128.0


# ---------------------------------------------------------------------- frame measures (numpy)
def hue_cv(bgr: np.ndarray) -> np.ndarray:
    """OpenCV-style hue (0-180) of an array of B, G, R pixels."""
    px = bgr.reshape(-1, 3).astype(np.float32)
    b, g, r = px[:, 0], px[:, 1], px[:, 2]
    mx, mn = px.max(axis=1), px.min(axis=1)
    d = np.where(mx - mn == 0, 1, mx - mn)
    h = np.where(mx == r, ((g - b) / d) % 6, np.where(mx == g, (b - r) / d + 2, (r - g) / d + 4)) * 60
    h = np.where(mx - mn == 0, 0, h)
    return h / 2


def box_hue(bgr: np.ndarray, cx: float, cy: float, w: float, h: float) -> float | None:
    """Median hue of the central half of the box (the edges mix leaves and sky)."""
    H, W = bgr.shape[:2]
    x0, x1 = int(max(cx - w / 4, 0)), int(min(cx + w / 4, W))
    y0, y1 = int(max(cy - h / 4, 0)), int(min(cy + h / 4, H))
    if x1 <= x0 or y1 <= y0:
        return None
    return float(np.median(hue_cv(bgr[y0:y1, x0:x1])))


def sharpness(bgr: np.ndarray) -> tuple[float, float]:
    """(variance of the Laplacian, mean grey) on the half-size grey image."""
    g = bgr[::2, ::2].astype(np.float32) @ np.array([0.114, 0.587, 0.299], dtype=np.float32)
    lap = g[1:-1, :-2] + g[1:-1, 2:] + g[:-2, 1:-1] + g[2:, 1:-1] - 4 * g[1:-1, 1:-1]
    return float(lap.var()), float(g.mean())


def measure(frame: np.ndarray, t_ms: int, boxes: list, blur_threshold: float) -> Observation:
    """Observation of one frame from the tracker's boxes [(id, cx, cy, w, h, conf)]."""
    var, gray = sharpness(frame)
    tracks = [(tid, cx, cy, w, h, conf, box_hue(frame, cx, cy, w, h)) for (tid, cx, cy, w, h, conf) in boxes]
    return Observation(t_ms=t_ms, frame_w=frame.shape[1], frame_h=frame.shape[0], tracks=tracks,
                       blurred=var < blur_threshold, mean_gray=gray)


# ---------------------------------------------------------------------- sources
class PiCameraSource:
    live = True                          # frames can be read at any time (the live view uses that while idle)

    def __init__(self, size=(640, 480)):
        self.size = size
        self._cam = None

    def open(self):
        from picamera2 import Picamera2  # comes with Raspberry Pi OS (system site packages)
        cam = Picamera2()
        cam.configure(cam.create_video_configuration(main={"size": self.size, "format": "RGB888"}))
        cam.start()
        time.sleep(2)                    # let exposure and white balance settle
        self._cam = cam

    def read(self):
        frame = self._cam.capture_array()
        return int(time.monotonic() * 1000), frame

    def close(self):
        if self._cam:
            self._cam.stop()


class VideoSource:
    """Frames of a video file in order; `now()` is the video time of the last frame read (seconds)."""
    live = False                         # reading a frame moves the video on: never read one just for the view

    def __init__(self, path: str, frames_per_s: float = 5.0):
        self.path, self.frames_per_s = path, frames_per_s
        self._cap = None
        self._fps = 30.0
        self._index = -1
        self._step = 1
        self.t_s = 0.0

    def open(self):
        import cv2
        cap = cv2.VideoCapture(self.path)
        if not cap.isOpened():
            raise RuntimeError(f"impossible d'ouvrir la vidéo {self.path}")
        self._fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        self._step = max(1, round(self._fps / self.frames_per_s))
        self._cap = cap

    def now(self) -> float:
        return self.t_s

    def read(self):
        frame = None
        for _ in range(self._step):
            ok, frame = self._cap.read()
            if not ok:
                return None
            self._index += 1
        self.t_s = self._index / self._fps
        return int(round(self.t_s * 1000)), frame

    def close(self):
        if self._cap:
            self._cap.release()


# ---------------------------------------------------------------------- detector
class YoloTracker:
    def __init__(self, model_dir: str, imgsz: int = 416, conf: float = 0.35):
        self.model_dir, self.imgsz, self.conf = model_dir, imgsz, conf
        self._model = None
        self._detector = None            # second instance, detection only (lab photos), loaded when first needed

    def open(self):
        from ultralytics import YOLO
        self._model = YOLO(self.model_dir, task="detect")

    def reset(self):
        """Forget the tracks (a new lab recording starts its numbering again)."""
        try:
            for tr in getattr(self._model.predictor, "trackers", None) or []:
                tr.reset()
        except Exception:
            pass

    def detect(self, frame) -> list:
        """Detection without tracking. A separate model instance: once track() has been called, ultralytics runs
        the tracker on that instance's predict() too, and a new fruit seen on one frame only would be dropped
        (ByteTrack confirms new tracks on their second frame)."""
        if self._detector is None:
            from ultralytics import YOLO
            self._detector = YOLO(self.model_dir, task="detect")
        r = self._detector.predict(frame, imgsz=self.imgsz, conf=self.conf, verbose=False)[0]
        b = r.boxes
        if b is None or len(b) == 0:
            return []
        return [(None, *xy, c) for xy, c in zip(b.xywh.tolist(), b.conf.tolist())]

    def track(self, frame) -> list:
        r = self._model.track(frame, persist=True, tracker="bytetrack.yaml", imgsz=self.imgsz, conf=self.conf,
                              verbose=False)[0]
        b = r.boxes
        if b is None or len(b) == 0:
            return []
        xywh = b.xywh.tolist()
        conf = b.conf.tolist()
        ids = b.id.int().tolist() if b.id is not None else [None] * len(xywh)
        return [(ids[i], *xywh[i], conf[i]) for i in range(len(xywh))]


# ---------------------------------------------------------------------- the thread
class Vision:
    """Reads frames, runs the tracker, measures, and calls `on_observation(obs)` (from this thread)."""

    def __init__(self, source, detector, on_observation: Callable[[Observation], None], *,
                 gate: Callable[[], bool] = lambda: True, on_end: Callable[[], None] = lambda: None,
                 on_event: Callable[[str], None] = print, blur_threshold: float = 50.0, preview=None, lab=None):
        self.source, self.detector = source, detector
        self.on_observation, self.gate, self.on_end = on_observation, gate, on_end
        self._event = on_event
        self.blur_threshold = blur_threshold
        self.preview = preview           # LivePreview or None: annotated images for the Wi-Fi live view
        self.lab = lab                   # LabMode or None: gets every processed frame (model test captures)
        self.fps = 0.0                   # measured processing rate (smoothed)
        self.running = False
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self):
        self._thread = threading.Thread(target=self._run, name="vision", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()

    def _run(self):
        try:
            self._event("vision : chargement du modèle et de la caméra…")
            self.detector.open()
            self.source.open()
        except Exception as e:                # missing model or camera: say it, keep the wand alive
            self._event(f"vision indisponible ({type(e).__name__}: {e}) : comptage désactivé")
            return
        self.running = True
        self._event("vision prête")
        last = None
        try:
            while not self._stop.is_set():
                if not self.gate():
                    last = None
                    if self.preview and self.preview.watched() and getattr(self.source, "live", False):
                        self._idle_view()        # someone watches: show the camera, nothing is counted
                    else:
                        time.sleep(0.05)
                    continue
                item = self.source.read()
                if item is None:
                    self._event("fin de la vidéo")
                    self.on_end()
                    break
                t_ms, frame = item
                if self.lab is not None and self.lab.reset_tracker:
                    self.lab.reset_tracker = False
                    if hasattr(self.detector, "reset"):
                        self.detector.reset()
                obs = measure(frame, t_ms, self.detector.track(frame), self.blur_threshold)
                now = time.monotonic()
                if last is not None and now > last:
                    inst = 1.0 / (now - last)
                    self.fps = inst if self.fps == 0 else 0.8 * self.fps + 0.2 * inst
                last = now
                self.on_observation(obs)
                if self.lab is not None:
                    self.lab.on_frame(frame, obs, getattr(self.detector, "detect", None))
                if self.preview:
                    self.preview.update(frame, obs.tracks, counting=True, blurred=obs.blurred)
        except Exception as e:
            self._event(f"vision arrêtée sur une erreur : {type(e).__name__}: {e}")
        finally:
            self.running = False
            self.fps = 0.0
            self.source.close()

    def _idle_view(self):
        _, frame = self.source.read()
        # same tracker call as when counting (ultralytics would run the tracker on predict() too, once track()
        # has been used): the boxes keep their numbers; the counter does not see these frames.
        boxes = self.detector.track(frame)
        var, _ = sharpness(frame)
        self.preview.update(frame, boxes, counting=False, blurred=var < self.blur_threshold)
        time.sleep(0.2)
