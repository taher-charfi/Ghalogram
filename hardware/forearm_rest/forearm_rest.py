"""Ghalogram wand - forearm rest (parametric).

Run:  python forearm_rest.py   -> writes forearm_rest.stl next to this file.
All dimensions in mm. The pole runs along X. The cuff opens upward.
"""
import math
from pathlib import Path

import numpy as np
from manifold3d import Manifold, Mesh

# ---------------- parameters ----------------
POLE_D        = 25.0   # pole outer diameter (measure your tube!)
CLEARANCE     = 0.3    # radial play, so the clamp slides on before tightening
CLAMP_WALL    = 4.0    # clamp ring wall
CLAMP_LEN     = 40.0   # clamp length along the pole
SLIT          = 2.0    # clamp split width
TAB_W         = 10.0   # tightening tab thickness (each side of slit)
TAB_H         = 12.0   # how far the tabs stick out below the ring
BOLT_D        = 4.4    # M4 clearance hole
NUT_AF        = 7.4    # M4 nut across flats (+ tolerance), hex pocket on one tab
NUT_DEPTH     = 3.5

CUFF_R_IN     = 43.0   # inner radius of the cuff (forearm ~ 86 mm wide)
CUFF_WALL     = 3.5
CUFF_LEN      = 90.0   # along the forearm
CUFF_TOP      = 12.0   # how far the cuff walls rise above its axis (wrap)
GAP           = 10.0   # stem height between clamp and cuff
STEM_W        = 26.0   # stem width (Y)
STEM_LEN      = 44.0   # stem length (X)

STRAP_W       = 27.0   # strap slot length (for 25 mm velcro)
STRAP_T       = 4.0    # strap slot height
SEG           = 160    # circle resolution
# --------------------------------------------

r_bore  = POLE_D / 2 + CLEARANCE
r_clamp = r_bore + CLAMP_WALL
r_cuff_o = CUFF_R_IN + CUFF_WALL
H = r_clamp + GAP + r_cuff_o          # height of the cuff axis above the pole axis


def cyl_x(r, length, x0=0.0, y=0.0, z=0.0):
    """Cylinder along X, starting at x0."""
    c = Manifold.cylinder(length, r, r, SEG)          # along +Z
    c = c.rotate((0, 90, 0))                          # now along +X
    return c.translate((x0, y, z))


def box(x0, x1, y0, y1, z0, z1):
    return Manifold.cube((x1 - x0, y1 - y0, z1 - z0)).translate((x0, y0, z0))


cx = CUFF_LEN / 2
# --- cuff: thick tube cut to a U ---
cuff = cyl_x(r_cuff_o, CUFF_LEN, -cx, 0, H) - cyl_x(CUFF_R_IN, CUFF_LEN + 2, -cx - 1, 0, H)
cuff = cuff - box(-cx - 5, cx + 5, -100, 100, H + CUFF_TOP, H + 200)
# round the top edges of the U with small cylinders along X
lip_y = math.sqrt(max((CUFF_R_IN + CUFF_WALL / 2) ** 2 - CUFF_TOP ** 2, 0))
for s in (-1, 1):
    cuff = cuff + cyl_x(CUFF_WALL / 2, CUFF_LEN, -cx, s * lip_y, H + CUFF_TOP)

# strap slots through both side walls, at the cuff axis height
for s in (-1, 1):
    cuff = cuff - box(-STRAP_W / 2, STRAP_W / 2,
                      s * (CUFF_R_IN - 3) if s > 0 else -(r_cuff_o + 3),
                      (r_cuff_o + 3) if s > 0 else -(CUFF_R_IN - 3),
                      H - 14 - STRAP_T / 2, H - 14 + STRAP_T / 2)

# --- stem joining clamp and cuff ---
sx = STEM_LEN / 2
stem = box(-sx, sx, -STEM_W / 2, STEM_W / 2, 0, H - CUFF_R_IN + 2)
# side gussets that flare into the cuff
for s in (-1, 1):
    g = box(-sx, sx, -STEM_W / 2 - 8, STEM_W / 2 + 8, H - r_cuff_o - 2, H - CUFF_R_IN)
    stem = stem + g

# --- split clamp ---
clamp = cyl_x(r_clamp, CLAMP_LEN, -CLAMP_LEN / 2)
tabs = box(-CLAMP_LEN / 2, CLAMP_LEN / 2, -(SLIT / 2 + TAB_W), SLIT / 2 + TAB_W,
           -r_clamp - TAB_H, -r_bore + 2)
clamp = clamp + tabs

body = cuff + stem + clamp
# pole bore and the cuff inner volume must be clear
body = body - cyl_x(r_bore, 400, -200)
body = body - cyl_x(CUFF_R_IN, CUFF_LEN + 2, -cx - 1, 0, H)
# slit
body = body - box(-200, 200, -SLIT / 2, SLIT / 2, -r_clamp - TAB_H - 1, 0)

# M4 bolt holes through the tabs (along Y), two of them
zb = -r_clamp - TAB_H / 2 + 1
for xb in (-CLAMP_LEN / 4, CLAMP_LEN / 4):
    hole = Manifold.cylinder(60, BOLT_D / 2, BOLT_D / 2, 48).rotate((90, 0, 0)).translate((xb, 30, zb))
    body = body - hole
    # hex nut pocket on the +Y tab
    nut = Manifold.cylinder(NUT_DEPTH + 1, NUT_AF / math.sqrt(3), NUT_AF / math.sqrt(3), 6)
    nut = nut.rotate((0, 0, 30)).rotate((-90, 0, 0)).translate((xb, SLIT / 2 + TAB_W - NUT_DEPTH, zb))
    body = body - nut

# ---------------- export ----------------
mesh = body.to_mesh()
verts = np.asarray(mesh.vert_properties)[:, :3]
tris = np.asarray(mesh.tri_verts)
out = Path(__file__).with_name("forearm_rest.stl")
import trimesh
tm = trimesh.Trimesh(verts, tris)
tm.export(out)
print(f"wrote {out}")
print(f"watertight={tm.is_watertight}  volume={tm.volume/1000:.1f} cm3  "
      f"bbox={np.round(tm.extents,1)} mm  PETG mass~{tm.volume/1000*1.27:.0f} g")
