# -*- coding: utf-8 -*-
"""Concept A2 « tête active renforcée » : poignée corrigée AU-DESSUS du tube (alignée avec l'avant-bras,
comme un détecteur de métaux), bouton sur le dessus de la poignée sous le pouce, pare-chocs de tête,
silhouette fantôme de l'avant-bras et de la main pour montrer la prise en main.
Used by build_A2_retenue.py (no output of its own)."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, HERE)
import cadquery as cq
import params as P
import components as C
import printed_parts as PP
import build_concepts as B

GRIP_UP_H = 105.0          # hauteur de la poignée au-dessus de l'axe du tube
GRIP_UP_RAKE = -15.0       # haut de la poignée incliné vers l'opérateur
GRIP_X = 0.0


def _grip_frame(s):
    """Repère local poignée (base z=0 sur l'axe du tube) -> global."""
    return s.rotate((0, 0, 0), (0, 1, 0), GRIP_UP_RAKE).translate((GRIP_X, 0, 0))


def grip_up():
    T = GRIP_UP_H
    h = (cq.Workplane("XY").rect(P.GRIP_D, P.GRIP_W).extrude(T - 8.0).translate((0, 0, 8.0))
         .edges("|Z").fillet(9.0))
    h = h.faces(">Z").edges().fillet(5.0)
    z0 = T - 14.0
    h = h.cut(cq.Workplane("XY").box(P.PERF_BOARD[0] + 0.6, P.PERF_BOARD[1] + 0.6, 9.5, centered=(True, True, False))
              .translate((0, 0, z0 - 0.5)))
    h = h.cut(cq.Workplane("XY").rect(P.BTN_CAP + 0.6, P.BTN_CAP + 0.6).extrude(30).translate((0, 0, z0 + 9.0)))
    h = h.cut(cq.Workplane("XY").circle(3.0).extrude(z0).translate((0, 0, 0)))          # canal des 2 fils vers le tube
    h = _grip_frame(h)
    s = h.union(PP.collar(GRIP_X, 62.0, ear_dir=-1))
    s = s.cut(cq.Workplane("YZ").circle(PP.R_BORE).extrude(80).translate((GRIP_X - 40, 0, 0)))
    s = s.cut(cq.Workplane("XY").center(GRIP_X, 0).circle(3.0).extrude(PP.R_TUBE + 6))   # perçage Ø6 dans le tube (à percer aussi)
    return s


def button_up():
    z0 = GRIP_UP_H - 14.0
    return _grip_frame(C.button().translate((0, 0, z0 + P.PERF_BOARD[2] + 3.5)))


def head_bumpers():
    """Pare-chocs aux 4 arêtes verticales avant + 2 arrière de la tête A (TPU conseillé, sinon PETG)."""
    ix, iy, iz = PP.HEAD_A_INNER
    x0 = PP.head_a_x0()
    zf = PP.head_a_floor_z()
    xa, xb = x0, x0 + 2 * P.WALL + ix
    ya = iy / 2 + P.WALL
    z_lo, z_hi = zf - P.WALL - 1.0, zf + iz + P.WALL + 1.0
    s = None
    for x in (xa, xb):
        for y in (-ya, ya):
            b = (cq.Workplane("XY").box(12, 12, z_hi - z_lo, centered=(True, True, False))
                 .edges("|Z").fillet(4.0).translate((x, y, z_lo)))
            s = b if s is None else s.union(b)
    box = (cq.Workplane("XY").box(xb - xa, 2 * ya, z_hi - z_lo + 2, centered=(False, True, False))
           .translate((xa, 0, z_lo - 1)))
    return s.cut(box)


def concept_A2():
    parts = []
    for p in B.concept_A():
        if p.key in ("grip", "button"):
            continue
        parts.append(p)
    parts.insert(1, B.Part("grip", "Poignée (au-dessus du tube) + logement bouton", grip_up(), B.COL["print1"],
                           fill=0.45, explode=(0, 0, 110)))
    parts.insert(2, B.Part("button", "Bouton 12 × 12 sous le pouce (plaque à trous)", button_up(), B.COL["button"],
                           mass=P.BTN_MASS + 2, kind="buy", explode=(0, 0, 170)))
    parts.append(B.Part("bumpers", "Pare-chocs de tête (TPU ou PETG)", head_bumpers(), "#e07b39", group="head",
                        explode=(120, 0, 0)))
    return parts
