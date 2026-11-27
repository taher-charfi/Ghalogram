"""A local metric plane around an orchard, and the polygon checks done on it.

Orchards span a few hundred metres, so a local tangent plane (east/north metres around the outline's
centre, on the WGS84 ellipsoid) is as accurate as UTM here (< 0.01 % on area) and needs no projection
library. Points are (lat, lon) in degrees on the way in, (x east, y north) in metres inside.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

_A = 6_378_137.0                 # WGS84 semi-major axis (m)
_E2 = 6.694379990141317e-3       # WGS84 first eccentricity squared

LatLon = tuple[float, float]
XY = tuple[float, float]


class OutlineError(ValueError):
    """The outline cannot be used; the message is shown to the operator or the grower (French)."""


@dataclass(frozen=True)
class LocalPlane:
    lat0: float
    lon0: float

    @property
    def _scales(self) -> tuple[float, float]:
        phi = math.radians(self.lat0)
        w = math.sqrt(1 - _E2 * math.sin(phi) ** 2)
        m_per_rad_lat = _A * (1 - _E2) / w ** 3          # meridian radius of curvature
        m_per_rad_lon = _A / w * math.cos(phi)            # prime-vertical radius x cos(lat)
        return math.radians(1) * m_per_rad_lat, math.radians(1) * m_per_rad_lon

    def to_xy(self, p: LatLon) -> XY:
        ky, kx = self._scales
        return ((p[1] - self.lon0) * kx, (p[0] - self.lat0) * ky)

    def to_latlon(self, q: XY) -> LatLon:
        ky, kx = self._scales
        return (self.lat0 + q[1] / ky, self.lon0 + q[0] / kx)

    @classmethod
    def around(cls, pts: list[LatLon]) -> "LocalPlane":
        lats, lons = [p[0] for p in pts], [p[1] for p in pts]
        return cls((min(lats) + max(lats)) / 2, (min(lons) + max(lons)) / 2)


# ---------------------------------------------------------------- polygon helpers (metres)
def signed_area(ring: list[XY]) -> float:
    """Shoelace formula; > 0 when the ring turns anticlockwise."""
    s = 0.0
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        s += x1 * y2 - x2 * y1
    return s / 2


def area(ring: list[XY]) -> float:
    return abs(signed_area(ring))


def _cross(o: XY, a: XY, b: XY) -> float:
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def _segments_cross(p1: XY, p2: XY, p3: XY, p4: XY) -> bool:
    """Proper crossing of two segments (touching at an end does not count)."""
    d1, d2 = _cross(p3, p4, p1), _cross(p3, p4, p2)
    d3, d4 = _cross(p1, p2, p3), _cross(p1, p2, p4)
    return (d1 * d2 < 0) and (d3 * d4 < 0)


def self_intersections(ring: list[XY]) -> list[tuple[int, int]]:
    """Pairs of edge indices that cross (edge i joins vertex i to vertex i+1)."""
    n, out = len(ring), []
    for i in range(n):
        for j in range(i + 1, n):
            if j == i + 1 or (i == 0 and j == n - 1):
                continue                                   # neighbouring edges share a vertex
            if _segments_cross(ring[i], ring[(i + 1) % n], ring[j], ring[(j + 1) % n]):
                out.append((i, j))
    return out


def point_in_ring(p: XY, ring: list[XY]) -> bool:
    """Even-odd rule."""
    x, y = p
    inside = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


def distance_to_ring(p: XY, ring: list[XY]) -> float:
    best = math.inf
    for a, b in zip(ring, ring[1:] + ring[:1]):
        abx, aby = b[0] - a[0], b[1] - a[1]
        L2 = abx * abx + aby * aby
        t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * abx + (p[1] - a[1]) * aby) / L2))
        best = min(best, math.hypot(p[0] - a[0] - t * abx, p[1] - a[1] - t * aby))
    return best


def convex_hull(pts: list[XY]) -> list[XY]:
    """Andrew's monotone chain, anticlockwise."""
    pts = sorted(set(pts))
    if len(pts) < 3:
        return pts
    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and _cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and _cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def long_side_bearing(ring: list[XY]) -> float:
    """Bearing (degrees from north, clockwise, 0-180) of the long side of the minimum-area rectangle
    around the outline: the default row direction before any detection."""
    hull = convex_hull(ring)
    best = (math.inf, 0.0)
    for a, b in zip(hull, hull[1:] + hull[:1]):
        ang = math.atan2(b[1] - a[1], b[0] - a[0])
        c, s = math.cos(-ang), math.sin(-ang)
        xs = [x * c - y * s for x, y in hull]
        ys = [x * s + y * c for x, y in hull]
        w, h = max(xs) - min(xs), max(ys) - min(ys)
        if w * h < best[0]:
            long_ang = ang if w >= h else ang + math.pi / 2
            best = (w * h, long_ang)
    east_angle = best[1]                                    # angle from east, anticlockwise
    return round((90 - math.degrees(east_angle)) % 180, 1)


# ---------------------------------------------------------------- outline as given by the apps
MIN_HA, MAX_HA, MAX_VERTICES = 0.02, 200.0, 300


def parse_ring(raw) -> list[LatLon]:
    """Accepts [{lat, lon}, ...] (the format already used by `orchards.polygon`) or [[lat, lon], ...]."""
    if not isinstance(raw, list):
        raise OutlineError("Le contour doit être une liste de points.")
    pts: list[LatLon] = []
    for p in raw:
        lat, lon = (p.get("lat"), p.get("lon")) if isinstance(p, dict) else (p[0], p[1]) if isinstance(p, (list, tuple)) and len(p) >= 2 else (None, None)
        if not isinstance(lat, (int, float)) or not isinstance(lon, (int, float)) or not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise OutlineError("Un point du contour n'a pas de coordonnées valides.")
        pts.append((float(lat), float(lon)))
    if len(pts) > 1 and pts[0] == pts[-1]:
        pts = pts[:-1]                                      # closed ring given: drop the repeat
    return pts


@dataclass
class Outline:
    plane: LocalPlane
    outer: list[XY]                 # anticlockwise
    holes: list[list[XY]]           # clockwise
    area_m2: float

    @property
    def area_ha(self) -> float:
        return self.area_m2 / 10_000


def check_outline(outer_raw, holes_raw=None) -> Outline:
    """Validates an outline (and optional holes: wells, buildings) and returns it in metres.
    Invalid outlines are refused, never repaired silently."""
    outer = parse_ring(outer_raw)
    if len(outer) < 3:
        raise OutlineError("Il faut au moins 3 coins pour tracer le verger.")
    if len(outer) > MAX_VERTICES:
        raise OutlineError(f"Le contour a trop de points (maximum {MAX_VERTICES}).")
    holes = [parse_ring(h) for h in (holes_raw or [])]
    plane = LocalPlane.around(outer)
    o = [plane.to_xy(p) for p in outer]
    if self_intersections(o):
        raise OutlineError("Deux côtés du contour se croisent : déplacez un coin.")
    if signed_area(o) < 0:
        o.reverse()
    hs = []
    for h in holes:
        if len(h) < 3:
            raise OutlineError("Une zone exclue doit avoir au moins 3 coins.")
        hx = [plane.to_xy(p) for p in h]
        if self_intersections(hx):
            raise OutlineError("Deux côtés d'une zone exclue se croisent.")
        if not all(point_in_ring(p, o) for p in hx):
            raise OutlineError("Une zone exclue doit être entièrement dans le verger.")
        if signed_area(hx) > 0:
            hx.reverse()
        hs.append(hx)
    a = area(o) - sum(area(h) for h in hs)
    if a < MIN_HA * 10_000:
        raise OutlineError(f"Le verger est trop petit ({a / 10_000:.2f} ha) : vérifiez le contour.".replace(".", ",", 1))
    if a > MAX_HA * 10_000:
        raise OutlineError(f"Le verger est trop grand (plus de {MAX_HA:.0f} ha) : tracez un bloc à la fois.")
    return Outline(plane, o, hs, a)


def ring_to_json(ring: list[XY], plane: LocalPlane) -> list[dict]:
    return [{"lat": round(la, 7), "lon": round(lo, 7)} for la, lo in (plane.to_latlon(q) for q in ring)]
