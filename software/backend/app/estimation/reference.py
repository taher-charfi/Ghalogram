"""Reference data owned by the backend (contract §8).

ILLUSTRATIVE VALUES. Size->weight coefficients and close-sweep detection must be calibrated with the
Centre Technique des Agrumes and on harvested, weighed trees; prices must come from real market
bulletins. Moving these to database tables with an effective date is the next step.
"""

VARIETIES = {
    "Maltaise demi-sanguine": {"weight_a": 5.25e-4, "weight_b": 3.0, "close_detect": 0.95, "close_detect_sd": 0.012},
    "Thomson navel": {"weight_a": 5.0e-4, "weight_b": 3.0, "close_detect": 0.95, "close_detect_sd": 0.012},
    "Clementine": {"weight_a": 5.6e-4, "weight_b": 3.0, "close_detect": 0.95, "close_detect_sd": 0.012},
}

MARKET = {  # DT per kg, Cap Bon
    "Maltaise demi-sanguine": {"wholesale_dt_kg": 2.40, "on_tree_low": 1.30, "on_tree_high": 1.70,
                               "picking_dt_kg": 0.15, "transport_dt_kg": 0.12, "market_fee_pct": 6.0},
    "Thomson navel": {"wholesale_dt_kg": 2.00, "on_tree_low": 1.10, "on_tree_high": 1.45,
                      "picking_dt_kg": 0.15, "transport_dt_kg": 0.12, "market_fee_pct": 6.0},
    "Clementine": {"wholesale_dt_kg": 2.80, "on_tree_low": 1.60, "on_tree_high": 2.10,
                   "picking_dt_kg": 0.22, "transport_dt_kg": 0.12, "market_fee_pct": 6.0},
}
MARKET_SOURCE = "Illustrative reference prices (to be replaced by Bir El Kassaa wholesale bulletins)"
MARKET_AS_OF = "2026-12-01"

SIZE_GRADES = [("XL", 85, 200), ("L", 77, 85), ("M", 70, 77), ("S", 63, 70), ("XS", 0, 63)]

KG_PER_WORKER_DAY = 600

# quality thresholds for issuing a report
MIN_STOPS = 10
MIN_COVERAGE_PCT = 95
MAX_BLUR = 0.15
MIN_TREE_SHARE = 0.25
MAX_REL_HALFWIDTH = 0.15
GRADE_A_REL_HALFWIDTH = 0.10
