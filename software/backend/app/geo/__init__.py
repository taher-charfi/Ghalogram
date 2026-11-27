"""Orchard geometry: outline checks, area, tree grid and row detection.

    plane.py   local metric plane around the orchard (metres), polygon checks and area
    grid.py    tree grid from an outline + row bearing + spacings -> tree_positions / zones
    rows.py    row bearing and spacings detected on satellite imagery (2-D Fourier transform)
    canopy.py  crowns around each grid point (vigour, crown size, suggested missing trees); orthophotos
    zoning.py  zones by vigour: optimal contiguous bands of rows (dynamic programming)
    sentinel.py optional Sentinel-2 NDVI at the trees (extra [satellite]), for the vigour zones

Documented in docs/demande-et-verger/README.md §5.
"""
