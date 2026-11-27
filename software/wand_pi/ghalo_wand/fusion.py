"""Radar-camera fusion and swept-area map at a stop (Phase 2.1, section II-D, steps 2 and 3).

Directions. A direction is (yaw, elevation) in degrees, in the frame of the current sweep: yaw is the IMU's
relative heading (+ = right), elevation is above the horizon. The camera's optical axis points at
(pose.yaw, pose.pitch); a pixel adds its angular offset (counting.pixel_angles), rotated by the roll.
The radar is mounted next to the camera, looking the same way: its echoes are placed on the optical axis at the
measured range. (Its beam is wide, so the direction of an echo is known to some 10-20 degrees; the motion of
the sweep, seen by the IMU, is what separates echoes - the reason the Phase 2.1 design pairs radar and IMU.)
The head's translation is not measured (no depth camera, no visual odometry): positions are directions plus a
range from the head, good for the ~40 s of a sweep made from one place.

HiddenFruitMap. In each radar frame the closest strong echo is the leaf wall the camera sees. An echo between
`gap_m` and `behind_max_m` FARTHER, not much weaker, is a candidate hidden fruit. Candidates close in space
(< `merge_m`) are one flag; a flag counts once it was seen `min_hits` times (one frame alone is often a branch
or noise). Each fruit the camera counts during the sweep confirms the open flag in its direction (within
`confirm_deg`): the fan or the operator uncovered it. At the end: flags, confirmed, radar_only = flags never
confirmed. Radar-only flags are reported, never counted (design rule).

SweepCoverage. The part to sweep is a fan of directions around where the head pointed when the sweep started
(+-`span_yaw` x +-`span_elev`). It is cut into `cell_deg` cells; a cell is swept when the centre of the image
(the sharp zone, +-`foot_yaw` x +-`foot_elev`) passed over it. coverage_pct = swept cells / all cells. The
least-swept side gives the operator a hint ("plus à gauche").
"""
import math
from dataclasses import dataclass

from .counting import ray  # noqa: F401  (direction of an image point, used by the session)


def angle_between(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Great-circle angle in degrees between two (yaw, elevation) directions."""
    y1, e1, y2, e2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    c = math.sin(e1) * math.sin(e2) + math.cos(e1) * math.cos(e2) * math.cos(y1 - y2)
    return math.degrees(math.acos(max(-1.0, min(1.0, c))))


def to_xyz(direction: tuple[float, float], r: float) -> tuple[float, float, float]:
    y, e = math.radians(direction[0]), math.radians(direction[1])
    return (r * math.cos(e) * math.sin(y), r * math.sin(e), r * math.cos(e) * math.cos(y))


def side_word(d_yaw: float, d_elev: float) -> str:
    """Where to move the head, in words for the phone and the console."""
    h = "à droite" if d_yaw > 0 else "à gauche"
    v = "plus haut" if d_elev > 0 else "plus bas"
    if abs(d_yaw) < 8 and abs(d_elev) < 8:
        return "droit devant"
    if abs(d_yaw) >= 2 * abs(d_elev):
        return h
    if abs(d_elev) >= 2 * abs(d_yaw):
        return v
    return f"{v}, {h}"


@dataclass
class FusionConfig:
    gap_m: float = 0.05            # an echo at least this far behind the leaf wall is a candidate
    behind_max_m: float = 0.50     # beyond this behind the wall: another branch, the trunk or the next tree
    max_range_m: float = 1.10      # a stop is swept at 30-50 cm: farther echoes are not this part
    rel_db: float = 10.0           # candidate at most this many dB weaker than the leaf wall
    min_db: float = -60.0          # absolute floor of a usable echo
    merge_m: float = 0.08          # candidates closer than this are the same flag
    min_hits: int = 2              # radar frames needed before a candidate becomes a flag
    confirm_deg: float = 12.0      # a camera fruit this close in direction confirms a flag
    min_frames: int = 2            # camera: same rule as the count (counting.CountConfig.min_frames)


class _Flag:
    __slots__ = ("xyz", "direction", "range_m", "hits", "first_t", "confirmed_by")

    def __init__(self, xyz, direction, range_m, t):
        self.xyz, self.direction, self.range_m = xyz, direction, range_m
        self.hits, self.first_t, self.confirmed_by = 1, t, None


class HiddenFruitMap:
    def __init__(self, cfg: FusionConfig | None = None):
        self.cfg = cfg or FusionConfig()
        self._flags: list[_Flag] = []
        self._fruits: dict = {}            # camera track id -> [directions]
        self.radar_frames = 0
        self.localized = True              # False once an echo had to be placed without the IMU

    # ---- radar
    def add_radar(self, frame, pose) -> int:
        """One radar frame and the head pose at that time (None without IMU). Returns new candidates."""
        cfg = self.cfg
        self.radar_frames += 1
        peaks = [(r, s) for r, s in frame.peaks if r <= cfg.max_range_m and s >= cfg.min_db]
        if len(peaks) < 2:
            return 0
        wall_r, wall_db = peaks[0]
        direction = (pose.yaw_deg, pose.pitch_deg) if pose is not None else (0.0, 0.0)
        if pose is None:
            self.localized = False
        new = 0
        for r, s in peaks[1:]:
            if not (cfg.gap_m <= r - wall_r <= cfg.behind_max_m and s >= wall_db - cfg.rel_db):
                continue
            xyz = to_xyz(direction, r)
            near = min(self._flags, key=lambda f: _dist(f.xyz, xyz), default=None)
            if near is not None and _dist(near.xyz, xyz) < cfg.merge_m:
                near.hits += 1                         # same spot again: average its position
                k = near.hits
                near.xyz = tuple((a * (k - 1) + b) / k for a, b in zip(near.xyz, xyz))
                near.range_m = (near.range_m * (k - 1) + r) / k
            else:
                self._flags.append(_Flag(xyz, direction, r, frame.t))
                new += 1
        return new

    # ---- camera
    def add_fruit(self, track_id, direction: tuple[float, float]):
        """One camera sighting (track id, direction) during the sweep."""
        self._fruits.setdefault(track_id, []).append(direction)

    def _confirm(self):
        """Each counted fruit confirms the closest unconfirmed flag in its direction (one flag per fruit)."""
        for f in self._flags:
            f.confirmed_by = None
        flags = self.flags_list
        for tid, dirs in self._fruits.items():
            if len(dirs) < self.cfg.min_frames:
                continue
            d = (sum(x[0] for x in dirs) / len(dirs), sum(x[1] for x in dirs) / len(dirs))
            free = [f for f in flags if f.confirmed_by is None and angle_between(_dir_of(f), d) <= self.cfg.confirm_deg]
            if free:
                min(free, key=lambda f: angle_between(_dir_of(f), d)).confirmed_by = tid

    # ---- results
    @property
    def flags_list(self) -> list[_Flag]:
        return [f for f in self._flags if f.hits >= self.cfg.min_hits]

    @property
    def open_flags(self) -> int:
        self._confirm()
        return sum(1 for f in self.flags_list if f.confirmed_by is None)

    def summary(self) -> dict:
        self._confirm()
        flags = self.flags_list
        confirmed = sum(1 for f in flags if f.confirmed_by is not None)
        return {"flags": len(flags), "confirmed": confirmed, "radar_only": len(flags) - confirmed}

    def hint(self, pose) -> dict | None:
        """Where the closest open flag is from where the head points now (None if none or no IMU)."""
        if pose is None or not self.localized:
            return None
        self._confirm()
        here = (pose.yaw_deg, pose.pitch_deg)
        open_ = [f for f in self.flags_list if f.confirmed_by is None]
        if not open_:
            return None
        f = min(open_, key=lambda f: angle_between(_dir_of(f), here))
        d = _dir_of(f)
        dy, de = d[0] - here[0], d[1] - here[1]
        return {"d_yaw_deg": round(dy, 1), "d_elev_deg": round(de, 1), "range_m": round(f.range_m, 2),
                "text": side_word(dy, de)}


def _dist(a, b):
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


def _dir_of(f: _Flag) -> tuple[float, float]:
    x, y, z = f.xyz
    r = math.sqrt(x * x + y * y + z * z) or 1.0
    return (math.degrees(math.atan2(x, z)), math.degrees(math.asin(max(-1.0, min(1.0, y / r)))))


class SweepCoverage:
    def __init__(self, span_yaw: float = 40.0, span_elev: float = 30.0, cell_deg: float = 10.0,
                 foot_yaw: float = 12.0, foot_elev: float = 9.0):
        self.span_yaw, self.span_elev, self.cell = span_yaw, span_elev, cell_deg
        self.foot_yaw, self.foot_elev = foot_yaw, foot_elev
        self.nx = max(1, round(2 * span_yaw / cell_deg))
        self.ny = max(1, round(2 * span_elev / cell_deg))
        self._swept: set = set()
        self.origin: tuple[float, float] | None = None

    def add(self, pose):
        if pose is None:
            return
        if self.origin is None:
            self.origin = (pose.yaw_deg, pose.pitch_deg)
        y = pose.yaw_deg - self.origin[0] + self.span_yaw          # 0 .. 2*span inside the part
        e = pose.pitch_deg - self.origin[1] + self.span_elev
        for i in range(self.nx):
            cy = (i + 0.5) * self.cell
            if abs(cy - y) > self.foot_yaw:
                continue
            for j in range(self.ny):
                if abs((j + 0.5) * self.cell - e) <= self.foot_elev:
                    self._swept.add((i, j))

    @property
    def pct(self) -> float:
        return round(100.0 * len(self._swept) / (self.nx * self.ny), 1)

    def hint(self) -> str | None:
        """The side of the part with the fewest swept cells ('à gauche', 'plus haut'...)."""
        if self.origin is None or self.pct >= 100:
            return None
        half_x, half_y = self.nx / 2, self.ny / 2
        sides = {
            "à gauche": sum(1 for i, _ in self._swept if i < half_x) / max(1, self.ny * math.floor(half_x)),
            "à droite": sum(1 for i, _ in self._swept if i >= half_x) / max(1, self.ny * math.ceil(half_x)),
            "plus bas": sum(1 for _, j in self._swept if j < half_y) / max(1, self.nx * math.floor(half_y)),
            "plus haut": sum(1 for _, j in self._swept if j >= half_y) / max(1, self.nx * math.ceil(half_y)),
        }
        return min(sides, key=sides.get)
