"""The walking route sent by the phone in session_start (contract §10.1) and a little geometry.

A v1.1 section is one tree row, walked once, seen from one side (`side`). A v1.0 section has no `side`
(two-sided: both rows of the alley, trees alternating). The wand does not try to split a v1.0 section
between two rows: it treats it as one-sided (side "left", row = row_id) so an old phone still gets a
working session instead of a crash.
"""
import math
from dataclasses import dataclass


@dataclass
class Section:
    section_id: int
    row_id: int
    side: str
    first_tree_idx: int
    direction: int
    trees_expected: int
    reserve: bool
    start: dict | None
    end: dict | None
    alley_id: int | None = None
    zone_id: str | None = None
    v10: bool = False                 # came without `side` (v1.0 two-sided section)

    @classmethod
    def from_msg(cls, r: dict) -> "Section":
        return cls(section_id=int(r["section_id"]), row_id=int(r.get("row_id", 0)),
                   side=r.get("side") if r.get("side") in ("left", "right") else "left",
                   first_tree_idx=int(r.get("first_tree_idx", 0) or 0),
                   direction=-1 if r.get("direction") == -1 else 1,
                   trees_expected=int(r.get("trees_expected", 0) or 0),
                   reserve=bool(r.get("reserve", False)),
                   start=_gps(r.get("start")), end=_gps(r.get("end")),
                   alley_id=r.get("alley_id"), zone_id=r.get("zone_id"), v10="side" not in r)

    def tree_idx(self, k: int) -> int:
        return self.first_tree_idx + self.direction * k

    def spacing_m(self) -> float | None:
        """Distance between two trees, from the start and end positions of the section."""
        if not (self.start and self.end) or self.trees_expected < 2:
            return None
        return distance_m(self.start, self.end) / (self.trees_expected - 1)

    def planned_position(self, k: int) -> dict | None:
        """Position of tree k interpolated between `start` and `end` (None without them)."""
        if not (self.start and self.end):
            return (dict(self.start) if self.start else None)
        f = k / (self.trees_expected - 1) if self.trees_expected > 1 else 0.0
        f = min(max(f, 0.0), 1.0)
        a, b = self.start, self.end
        return {"lat": a["lat"] + (b["lat"] - a["lat"]) * f, "lon": a["lon"] + (b["lon"] - a["lon"]) * f,
                "acc_m": max(float(a.get("acc_m", 0)), float(b.get("acc_m", 0)))}


def _gps(g) -> dict | None:
    if not isinstance(g, dict) or "lat" not in g or "lon" not in g:
        return None
    return {"lat": float(g["lat"]), "lon": float(g["lon"]), "acc_m": float(g.get("acc_m", 0.0))}


def distance_m(a: dict, b: dict) -> float:
    """Great-circle distance (haversine), metres."""
    r = 6371000.0
    p1, p2 = math.radians(a["lat"]), math.radians(b["lat"])
    dp, dl = p2 - p1, math.radians(b["lon"] - a["lon"])
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


class Route:
    """Sections of the session and the walking order (non-reserve sections first, in route order)."""

    def __init__(self, sections: list[dict] | None):
        self.sections = {}
        self.order: list[int] = []
        for r in sections or []:
            try:
                s = Section.from_msg(r)
            except (KeyError, TypeError, ValueError):
                continue                              # unusable entry: skip it rather than stop the wand
            self.sections[s.section_id] = s
            if not s.reserve:
                self.order.append(s.section_id)
        self.next_pos = 0                             # index in `order` of the next section to walk

    @property
    def remaining(self) -> int:
        return len(self.order) - self.next_pos

    def activate(self, ids: list[int]) -> list[int]:
        """route_update: append the given reserve sections to the walking order. Returns those added."""
        added = []
        for sid in ids or []:
            s = self.sections.get(sid)
            if s is None or sid in self.order:
                continue
            self.order.append(sid)
            added.append(sid)
        return added

    def take_next(self) -> Section | None:
        if self.next_pos >= len(self.order):
            return None
        s = self.sections[self.order[self.next_pos]]
        self.next_pos += 1
        return s
