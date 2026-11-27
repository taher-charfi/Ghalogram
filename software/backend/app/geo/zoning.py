"""Zones by vigour: contiguous bands of rows that differ in canopy (improvement B).

The zone format does not change ({id, label, rows: [a, b], trees} + optional `vigour_class`, `mean_vigour`),
so the route planner, the estimator and the app read vigour zones like the equal bands of grid.py.

Method
  * per-row vigour v_r = mean vigour of the row's trees (crown cover around each grid point, canopy.py; or
    Sentinel-2 NDVI at the tree positions, sentinel.py). Rows without any analysed tree take the mean of
    their nearest analysed neighbours;
  * for k = 1..4 bands (each >= MIN_ROWS rows), the optimal split of the row sequence into k contiguous bands
    minimising the within-band sum of squares SSE_k = sum_bands sum_rows (v_r - mean_band)^2, found exactly
    by dynamic programming (O(k n^2));
  * k is the smallest number of bands after which one more band explains less than GAIN_MIN (10 %) of the
    total variance: start at k = 1 and go to k + 1 while (SSE_k - SSE_{k+1}) / SSE_1 >= 10 %. A uniform
    orchard therefore stays one zone;
  * class of a band from its mean m against the orchard mean M: "forte" if m > 1.1 M, "faible" if m < 0.9 M,
    else "moyenne" (one band: "moyenne").
"""
from __future__ import annotations

MIN_ROWS = 4
MAX_ZONES = 4
GAIN_MIN = 0.10
CLASS_BAND = 0.10


def fill_rows(row_vigour: dict[int, float], n_rows: int) -> list[float] | None:
    """Vigour of rows 0..n-1; rows with no value take the mean of their nearest neighbours with one."""
    known = sorted(r for r, v in row_vigour.items() if v is not None and 0 <= r < n_rows)
    if not known:
        return None
    out = []
    for r in range(n_rows):
        if r in row_vigour and row_vigour[r] is not None:
            out.append(float(row_vigour[r]))
            continue
        lo = max((k for k in known if k < r), default=None)
        hi = min((k for k in known if k > r), default=None)
        vals = [row_vigour[k] for k in (lo, hi) if k is not None]
        out.append(sum(vals) / len(vals))
    return out


def segment(values: list[float], k: int, min_len: int = MIN_ROWS) -> tuple[float, list[tuple[int, int]]] | None:
    """Optimal split of `values` into k contiguous bands of >= min_len items, minimising the within-band
    sum of squares. Returns (SSE, [(start, end_inclusive), ...]) or None if k bands cannot fit."""
    n = len(values)
    if k < 1 or n < k * min_len:
        return None
    p1, p2 = [0.0], [0.0]
    for x in values:
        p1.append(p1[-1] + x)
        p2.append(p2[-1] + x * x)

    def cost(i, j):                    # items i..j-1
        s, m = p1[j] - p1[i], j - i
        return (p2[j] - p2[i]) - s * s / m

    INF = float("inf")
    best = [[INF] * (n + 1) for _ in range(k + 1)]
    arg = [[-1] * (n + 1) for _ in range(k + 1)]
    best[0][0] = 0.0
    for b in range(1, k + 1):
        for j in range(b * min_len, n + 1):
            for i in range((b - 1) * min_len, j - min_len + 1):
                if best[b - 1][i] == INF:
                    continue
                c = best[b - 1][i] + cost(i, j)
                if c < best[b][j] - 1e-12:
                    best[b][j], arg[b][j] = c, i
    if best[k][n] == INF:
        return None
    bands, j = [], n
    for b in range(k, 0, -1):
        i = arg[b][j]
        bands.append((i, j - 1))
        j = i
    return max(0.0, best[k][n]), bands[::-1]


def choose_k(values: list[float], max_zones: int = MAX_ZONES, min_len: int = MIN_ROWS,
             gain_min: float = GAIN_MIN) -> tuple[int, list[tuple[int, int]], list[float]]:
    """(k, bands, [SSE_1 .. SSE_kmax]) with the stopping rule of the module docstring."""
    sols = []
    for k in range(1, max_zones + 1):
        s = segment(values, k, min_len)
        if s is None:
            break
        sols.append(s)
    if not sols:
        return 1, [(0, len(values) - 1)], []
    sse = [s[0] for s in sols]
    k = 1
    while k < len(sols) and sse[0] > 1e-12 and (sse[k - 1] - sse[k]) / sse[0] >= gain_min:
        k += 1
    return k, sols[k - 1][1], sse


def vigour_zones(row_values: list[float], trees: list[dict]) -> list[dict]:
    """Zones in the grid.py format, with `vigour_class` and `mean_vigour`."""
    n = len(row_values)
    k, bands, _ = choose_k(row_values)
    overall = sum(row_values) / n if n else 0.0
    out = []
    for z, (a, b) in enumerate(bands):
        m = sum(row_values[a:b + 1]) / (b - a + 1)
        if k == 1 or overall <= 0:
            cls = "moyenne"
        elif m > (1 + CLASS_BAND) * overall:
            cls = "forte"
        elif m < (1 - CLASS_BAND) * overall:
            cls = "faible"
        else:
            cls = "moyenne"
        out.append({"id": "ABCD"[z], "label": f"Rangs {a + 1} à {b + 1}" if a != b else f"Rang {a + 1}",
                    "rows": [a, b], "trees": sum(1 for t in trees if a <= t["row"] <= b),
                    "vigour_class": cls, "mean_vigour": round(m, 3)})
    return out
