# -*- coding: utf-8 -*-
"""ÉTUDE DU CÂBLAGE (calculs) :
  1. Ports du Pi réellement utilisés : adaptateur USB-C coudé, connecteurs Dupont sur les broches, ventilateur, nappe -> jeux mesurés.
  2. Boucle de câble à travers la charnière : simulation de -90° à +90°, longueur, rayon de courbure, distance aux pièces.
Used by build_cablage.py (no output of its own)."""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, HERE)
import cadquery as cq
import numpy as np
import params as P
import components as C
import printed_parts as PP
import hinge_index as HI
HI.apply()
import build_concepts as B
import build_heads_A2 as H

R_BUNDLE = 3.5          # faisceau USB + 4 fils sous gaine Ø7
R_USB, R_WIRE = 2.2, 1.5
MIN_GAP = 3.0           # jeu visé entre le faisceau et toute pièce (mm)
MIN_BEND = 16.0         # rayon de courbure minimal visé : 4 × Ø du câble USB (4 mm), usage quasi statique


# ============================================================== géométrie de la tête (d)


def pi_g(xl, yl, zl):
    """Repère local du Pi (coin USB-C, X le long des 85 mm) -> global (Pi tourné de 180° dans la tête)."""
    x0, zf = PP.head_a_x0(), PP.head_a_floor_z()
    return (x0 + P.WALL + 89.5 - xl, PP.PI_Y_HEAD - yl, zf + 2.0 + zl)


def gbox(xl0, xl1, yl0, yl1, zl0, zl1):
    a, b = pi_g(xl0, yl0, zl0), pi_g(xl1, yl1, zl1)
    lo = [min(a[i], b[i]) for i in range(3)]
    hi = [max(a[i], b[i]) for i in range(3)]
    return cq.Workplane("XY").box(hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2], centered=False).translate(tuple(lo))


T_BOARD = P.PI_T
PINS = {2: "5 V LED", 4: "5 V ventilateur", 6: "GND ventilateur", 9: "GND bouton", 11: "GPIO17 bouton", 12: "GPIO18 LED", 14: "GND LED"}


def pin_xy(n):
    k = (n - 1) // 2
    return 8.37 + 2.54 * k, (53.77 if n % 2 == 0 else 51.23)


def port_parts():
    parts = []
    # adaptateur USB-C coudé : corps devant la prise (vers la paroi), sortie femelle vers l'arrière de la tête
    xc, z0, z1 = P.PI_USBC_X, T_BOARD - 1.0, T_BOARD + 6.5
    body = gbox(xc - 6.0, xc + 6.0, -2.1, -2.1 - 8.2, z0, z1)
    branch = gbox(xc + 6.0, xc + 18.0, -3.3, -10.3, z0, z1)
    parts.append(B.Part("adapter", "Adaptateur USB-C coudé 90° (12 × 9 mm devant la prise)", body.union(branch), "#555b66",
                        mass=3, kind="buy", group="head"))
    plug = gbox(xc + 18.0, xc + 38.0, -3.55, -10.05, T_BOARD - 0.5, T_BOARD + 6.0)
    parts.append(B.Part("plug_c", "Prise USB-C droite du câble (20 mm)", plug, "#1c1c1c", mass=0, kind="cable", group="head"))
    dup = None
    for n in PINS:
        x, y = pin_xy(n)
        d = gbox(x - 1.25, x + 1.25, y - 1.25, y + 1.25, T_BOARD + 8.5, T_BOARD + 8.5 + 14.0)
        dup = d if dup is None else dup.union(d)
    parts.append(B.Part("dupont", "7 connecteurs Dupont femelles (14 mm) sur les broches 2, 4, 6, 9, 11, 12, 14", dup, "#2b2b2b",
                        mass=2, kind="buy", group="head"))
    return parts, plug


# ============================================================== boucle à travers la charnière


# ---------------------------------------------------------------- trajets construits (droites + arcs : rayons EXACTS)
def arc2(c, r, a0, a1, n=14):
    t = np.linspace(math.radians(a0), math.radians(a1), n)
    return [(c[0] + r * math.cos(x), c[1] + r * math.sin(x)) for x in t]


def u_path(F, D, R):
    """Boucle en U dans le plan vertical (axe, point d'entrée) : descend de l'anneau, arc R, fond plat, arc R, remonte dans le fond de la tête."""
    d = np.array([D[0] - F[0], D[1] - F[1]])
    w = float(np.linalg.norm(d))
    e = d / w
    zb = F[2] - 4.0                          # 4 mm sous l'anneau, puis courbe
    pts2 = [(0.0, F[2]), (0.0, zb)]
    pts2 += arc2((R, zb), R, 180, 270)[1:]
    pts2 += arc2((w - R, zb), R, 270, 360)
    pts2 += [(w, D[2])]
    pts = np.array([(F[0] + e[0] * a, F[1] + e[1] * a, z) for a, z in pts2])
    return pts, w


def fixed_path(S, F, R1=14.0, R2=14.0):
    """Sortie du tube (vers le bas) -> arc R1 -> horizontale le long du bras -> coude R2 -> descend dans l'anneau."""
    zt = F[2] + R2                            # altitude de la partie horizontale
    zs = zt + R1
    pts2 = [(S[0], S[2])]
    if S[2] > zs:
        pts2.append((S[0], zs))
    pts2 += arc2((S[0] + R1, zs), R1, 180, 270)[1:]
    pts2 += arc2((F[0] - R2, zt - R2), R2, 90, 0)
    pts2 += [(F[0], F[2])]
    return np.array([(x, 0.0, z) for x, z in pts2]), zt


def tube_compound(pts, r, skip0=0.0, skip1=0.0):
    seg = np.cumsum(np.r_[0, np.linalg.norm(np.diff(pts, axis=0), axis=1)])
    tot = seg[-1]
    sols = []
    for i in range(len(pts) - 1):
        if seg[i] < skip0 or seg[i + 1] > tot - skip1:
            continue
        a, b = cq.Vector(*pts[i]), cq.Vector(*pts[i + 1])
        d = b - a
        if d.Length > 1e-6:
            sols.append(cq.Solid.makeCylinder(r, d.Length, a, d.normalized()))
    return cq.Compound.makeCompound(sols)


def rotz(p, deg, c):
    a = math.radians(deg)
    x, y = p[0] - c[0], p[1] - c[1]
    return (c[0] + x * math.cos(a) - y * math.sin(a), c[1] + x * math.sin(a) + y * math.cos(a), p[2])


def entry(deg):
    """Point d'entrée dans la tête (face extérieure de la fente) et direction d'entrée, tête tournée de deg."""
    px = PP.PIVOT_X
    ex, ey = HI.entry_xy()
    D0 = (ex, ey, PP.head_a_floor_z() - P.WALL)
    D = rotz(D0, deg, (px, 0))
    v = (0.0, 0.0, 1.0)
    return D, v
