"""From tracked detections to per-tree counts (step D) and close-sweep counts (step E). Pure logic, no hardware.

Inputs are the tracker's boxes per frame (vision.Observation) and the operator's trunk clicks.

Rules (contract §10.3, wand program plan):
* A fruit is one tracker id; it counts once, and only if seen on at least `min_frames` frames
  (a box seen on a single frame is often a false detection).
* Trees: the operator clicks when a trunk is in front of the camera. A fruit belongs to the tree whose click is
  the closest in time to the fruit's representative time (median of its observation times): the boundary
  between two trees is half-way between their clicks. Before the first click -> first tree; after the last
  click -> last tree. Tree k is closed at click k+1 (or when the section ends).
* Level: with the IMU (imu.py), the height of the fruit above the ground: camera height + distance x tan(elevation),
  where the elevation is the camera's pitch plus the fruit's angle in the image ("imu-elevation"); low under
  `level_low_max_m`, high over `level_high_min_m`. Without the IMU: vertical position of the box in the image
  (image y grows downwards: top third = high, "image-third"), which depends on how the wand is held.
* Face: time distance to the tree's own click, relative to half the gap to the neighbouring click on the same
  side. Near the trunk (<= 0.5) the camera looks at the canopy face turned to the alley -> `alley`; farther,
  towards the gap between two trees, it looks at the faces turned along the row -> `row`.
* Diameter: d_mm = box_px * distance_mm / f_px. The wand has NO depth camera, so the camera-to-fruit distance
  is ASSUMED (walk 1.6 m, close sweep 0.45 m by default). The figures are therefore approximate; the backend's
  size model is calibrated on the close-sweep diameters, which are taken at a short, steadier distance.

All times given to this module are "walk time" in seconds: a clock that only runs while walking, so stops and
pauses do not stretch the gap between two clicks (the session takes care of it).
"""
import math
from dataclasses import dataclass, field
from statistics import median

from .draw import PART_KEYS

# Raspberry Pi Camera Module v2 (Sony IMX219): 3.04 mm lens, 1.12 um pixels, 3280 px across the full sensor.
FOCAL_MM, PIXEL_MM, SENSOR_W_PX = 3.04, 0.00112, 3280
HIST_MIN_MM, HIST_BIN_MM, HIST_BINS = 40, 5, 14


def focal_px(frame_w: int) -> float:
    """Focal length in pixels of the image actually processed (full field of view scaled to frame_w)."""
    return FOCAL_MM / PIXEL_MM * frame_w / SENSOR_W_PX


def diameter_mm(box_px: float, distance_m: float, frame_w: int) -> float:
    return box_px * distance_m * 1000 / focal_px(frame_w)


def pixel_angles(cx: float, cy: float, frame_w: int, frame_h: int) -> tuple[float, float]:
    """Angular offset (degrees) of an image point from the optical axis: (+ = right, + = up)."""
    f = focal_px(frame_w)
    return math.degrees(math.atan((cx - frame_w / 2) / f)), math.degrees(math.atan((frame_h / 2 - cy) / f))


def ray(pose, cx: float, cy: float, frame_w: int, frame_h: int) -> tuple[float, float]:
    """(yaw, elevation) in degrees of image point (cx, cy) seen with the head in `pose` (imu.Pose):
    the pixel's offset is rotated by the roll, then added to the optical axis direction."""
    dx, dy = pixel_angles(cx, cy, frame_w, frame_h)
    r = math.radians(pose.roll_deg)
    return (pose.yaw_deg + dx * math.cos(r) - dy * math.sin(r),
            pose.pitch_deg + dx * math.sin(r) + dy * math.cos(r))


def diam_hist(diams: list[float]) -> dict:
    """14 bins of 5 mm from 40 mm. Values outside 40-110 mm go to the first / last bin, so the
    histogram total equals the walk count."""
    counts = [0] * HIST_BINS
    for d in diams:
        i = int((d - HIST_MIN_MM) // HIST_BIN_MM)
        counts[min(max(i, 0), HIST_BINS - 1)] += 1
    return {"min_mm": HIST_MIN_MM, "bin_mm": HIST_BIN_MM, "counts": counts}


@dataclass
class CountConfig:
    min_frames: int = 2
    level_high_max: float = 1 / 3        # normalised box centre y below this -> high
    level_mid_max: float = 2 / 3         # below this -> mid, else low
    cam_height_m: float = 1.2            # with the IMU: height of the camera above the ground while walking
    level_low_max_m: float = 1.1         # fruit lower than this -> low
    level_high_min_m: float = 1.9        # higher than this -> high, between -> mid
    face_alley_max: float = 0.5          # time-from-trunk ratio up to this -> alley, else row
    walk_distance_m: float = 1.6
    close_distance_m: float = 0.45
    default_gap_s: float = 4.0           # tree gap assumed when a section has only one click
    ripe_hue_max: float = 18.0           # OpenCV hue 0-180: below -> ripe (orange)
    green_hue_min: float = 30.0          # above -> green, between -> turning
    red_hue_min: float = 160.0           # hue wraps at 180: deep red (blood orange) counts as ripe


@dataclass
class Track:
    times: list = field(default_factory=list)
    ys: list = field(default_factory=list)          # normalised centre y (0 top, 1 bottom)
    sizes: list = field(default_factory=list)       # max(w, h) in px
    hues: list = field(default_factory=list)
    elevs: list = field(default_factory=list)       # elevation of the fruit (deg), frames seen with an IMU pose
    frame_w: int = 640

    def add(self, t, cy_norm, size, hue, frame_w, elev=None):
        self.times.append(t)
        self.ys.append(cy_norm)
        self.sizes.append(size)
        if hue is not None:
            self.hues.append(hue)
        if elev is not None:
            self.elevs.append(elev)
        self.frame_w = frame_w

    @property
    def frames(self) -> int:
        return len(self.times)

    @property
    def t_rep(self) -> float:
        return median(self.times)


def level_of(y_norm: float, cfg: CountConfig) -> str:
    if y_norm < cfg.level_high_max:
        return "high"
    return "mid" if y_norm < cfg.level_mid_max else "low"


def level_from_elevation(elev_deg: float, distance_m: float, cfg: CountConfig) -> str:
    h = cfg.cam_height_m + distance_m * math.tan(math.radians(max(-80.0, min(80.0, elev_deg))))
    if h < cfg.level_low_max_m:
        return "low"
    return "high" if h > cfg.level_high_min_m else "mid"


def track_level(tr: "Track", cfg: CountConfig) -> tuple[str, bool]:
    """(level, True if from the IMU elevation). The IMU is used when most frames of the track had a pose."""
    if tr.elevs and len(tr.elevs) * 2 >= tr.frames:
        return level_from_elevation(median(tr.elevs), cfg.walk_distance_m, cfg), True
    return level_of(median(tr.ys), cfg), False


def ripeness_of(hue: float | None, cfg: CountConfig) -> str | None:
    if hue is None:
        return None
    if hue >= cfg.red_hue_min or hue < cfg.ripe_hue_max:
        return "ripe"
    return "turning" if hue <= cfg.green_hue_min else "green"


def _feed(tracks: dict, t: float, frame_w: int, frame_h: int, boxes, pose=None) -> None:
    for (tid, cx, cy, w, h, conf, hue) in boxes:
        if tid is None:                               # detection the tracker did not confirm yet
            continue
        tr = tracks.get(tid)
        if tr is None:
            tr = tracks[tid] = Track()
        elev = ray(pose, cx, cy, frame_w, frame_h)[1] if pose is not None else None
        tr.add(t, cy / frame_h if frame_h else 0.5, max(w, h), hue, frame_w, elev)


@dataclass
class TreeCount:
    """What the walk gives for one tree (the tree_observed figures)."""
    index: int                    # k: 0-based position of the tree in the section
    click_t: float                # walk time of its click
    walk_count: int
    parts: dict
    diam_hist: dict
    diameters: list
    frames: int
    blur_ratio: float
    speed_mps: float | None
    level_method: str = "image-third"   # "imu-elevation" when every fruit's level came from the IMU


class SectionCounter:
    """Counts one section: frames and clicks in, one TreeCount per tree out."""

    def __init__(self, cfg: CountConfig | None = None):
        self.cfg = cfg or CountConfig()
        self.clicks: list[float] = []
        self._tracks: dict = {}                       # live tracks, not yet given to a tree
        self._done: set = set()                       # track ids already given (or dropped)
        self._frames: list = []                       # (t, blurred) of frames not yet given to a tree
        self._speeds: list = []                       # (t, speed_mps) from the phone GPS
        self.emitted = 0                              # trees closed so far

    # ---------------------------------------------------------------- inputs
    def add_frame(self, t: float, frame_w: int, frame_h: int, boxes, blurred: bool = False, pose=None) -> None:
        """One frame; `pose` (imu.Pose at the frame time) when the head has an IMU."""
        self._frames.append((t, blurred))
        _feed(self._tracks, t, frame_w, frame_h, [b for b in boxes if b[0] not in self._done], pose)

    def add_speed(self, t: float, speed_mps: float) -> None:
        self._speeds.append((t, speed_mps))

    def click(self, t: float) -> TreeCount | None:
        """A trunk click. Returns the previous tree, now complete (None at the first click)."""
        self.clicks.append(t)
        if len(self.clicks) < 2:
            return None
        k = len(self.clicks) - 2
        return self._close_tree(k, boundary=(self.clicks[k] + self.clicks[k + 1]) / 2)

    def close(self) -> TreeCount | None:
        """End of the section: the last clicked tree gets everything left. None if there was no click."""
        if not self.clicks or self.emitted >= len(self.clicks):
            return None
        return self._close_tree(len(self.clicks) - 1, boundary=float("inf"))

    # ---------------------------------------------------------------- one tree
    def open_fruits(self) -> int:
        """Fruits seen since the last tree was sent (enough frames to count): the live count of the tree in front."""
        return sum(1 for tr in list(self._tracks.values()) if tr.frames >= self.cfg.min_frames)

    def _half_gap(self, k: int, before: bool) -> float:
        c = self.clicks
        if before and k > 0:
            return (c[k] - c[k - 1]) / 2
        if not before and k + 1 < len(c):
            return (c[k + 1] - c[k]) / 2
        # no neighbour on that side: use the other side's gap, or the default
        if k > 0:
            return (c[k] - c[k - 1]) / 2
        if k + 1 < len(c):
            return (c[k + 1] - c[k]) / 2
        return self.cfg.default_gap_s / 2

    def face_of(self, k: int, t_rep: float) -> str:
        dt = t_rep - self.clicks[k]
        half = self._half_gap(k, before=dt < 0)
        ratio = abs(dt) / half if half > 0 else 0.0
        return "alley" if ratio <= self.cfg.face_alley_max else "row"

    def _close_tree(self, k: int, boundary: float) -> TreeCount:
        cfg = self.cfg
        parts = {key: 0 for key in PART_KEYS}
        diams = []
        imu_levels = []
        for tid, tr in list(self._tracks.items()):
            if tr.t_rep >= boundary:
                continue                              # belongs to a later tree
            del self._tracks[tid]
            self._done.add(tid)
            if tr.frames < cfg.min_frames:
                continue                              # too short: most likely a false detection
            level, by_imu = track_level(tr, cfg)
            imu_levels.append(by_imu)
            parts[f"{self.face_of(k, tr.t_rep)}_{level}"] += 1
            diams.append(diameter_mm(median(tr.sizes), cfg.walk_distance_m, tr.frame_w))
        frames = [f for f in self._frames if f[0] < boundary]
        self._frames = [f for f in self._frames if f[0] >= boundary]
        lo = (self.clicks[k - 1] + self.clicks[k]) / 2 if k > 0 else float("-inf")
        speeds = [v for (t, v) in self._speeds if lo <= t < boundary]
        self._speeds = [s for s in self._speeds if s[0] >= boundary]
        self.emitted = k + 1
        n = sum(parts.values())
        return TreeCount(index=k, click_t=self.clicks[k], walk_count=n, parts=parts, diam_hist=diam_hist(diams),
                         diameters=diams, frames=len(frames),
                         blur_ratio=(sum(1 for f in frames if f[1]) / len(frames)) if frames else 0.0,
                         speed_mps=(sum(speeds) / len(speeds)) if speeds else None,
                         level_method="imu-elevation" if imu_levels and all(imu_levels)
                         else "mixed" if any(imu_levels) else "image-third")


class SweepCounter:
    """Close sweep of one tree part: every fruit seen on >= min_frames frames during the sweep."""

    def __init__(self, cfg: CountConfig | None = None):
        self.cfg = cfg or CountConfig()
        self._tracks: dict = {}

    def add_frame(self, t: float, frame_w: int, frame_h: int, boxes, blurred: bool = False, pose=None) -> None:
        _feed(self._tracks, t, frame_w, frame_h, boxes, pose)

    def counted(self) -> list[Track]:
        return [tr for tr in self._tracks.values() if tr.frames >= self.cfg.min_frames]

    @property
    def fruits_found(self) -> int:
        return len(self.counted())

    def result(self) -> dict:
        """close_count, diameters_mm (one per fruit, close distance) and ripeness from the hue."""
        cfg = self.cfg
        fruits = self.counted()
        ripeness = {"green": 0, "turning": 0, "ripe": 0}
        for tr in fruits:
            r = ripeness_of(median(tr.hues) if tr.hues else None, cfg)
            if r:
                ripeness[r] += 1
        return {"close_count": len(fruits),
                "diameters_mm": [round(diameter_mm(median(tr.sizes), cfg.close_distance_m, tr.frame_w), 1)
                                 for tr in fruits],
                "ripeness": ripeness}
