"""Price and duration of a measurement visit.

ILLUSTRATIVE TARIFF (same as the demo data): 60 DT for the first hectare, 15 DT per further hectare
started; 15 DT less on a tour day (the operator is already in the area), never below 45 DT.
The price shown to the grower is an estimate: the operator confirms the area on site.
"""
from __future__ import annotations

import math

BASE_DT = 60.0
PER_EXTRA_HA_DT = 15.0
TOUR_DISCOUNT_DT = 15.0
MIN_PRICE_DT = 45.0
TREES_PER_HA_GUESS = 300          # when the grower gives a number of trees but no outline

SETUP_MIN = 30                    # arrive, check the outline and the grid, owner's questions
MIN_PER_HA = 25                   # walking the drawn sections and the close sweeps


def area_guess(area_ha: float | None, trees: int | None) -> float:
    if area_ha:
        return area_ha
    return max(0.1, (trees or TREES_PER_HA_GUESS) / TREES_PER_HA_GUESS)


def price_dt(area_ha: float, tour: bool = False) -> float:
    extra = max(0, math.ceil(area_ha - 1e-9) - 1)
    p = BASE_DT + PER_EXTRA_HA_DT * extra
    if tour:
        p = max(MIN_PRICE_DT, p - TOUR_DISCOUNT_DT)
    return float(p)


def duration_min(area_ha: float) -> int:
    return int(SETUP_MIN + math.ceil(MIN_PER_HA * max(area_ha, 0.5)))
