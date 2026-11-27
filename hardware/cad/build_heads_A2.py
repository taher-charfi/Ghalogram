# -*- coding: utf-8 -*-
"""Q6 — comparaison des têtes du concept A2 (Pi 4 + caméra dans la tête).
  a  : compacte ventilée (ouïes hautes + ventilateur 30 mm sous le couvercle)
  b  : compacte stricte (tête A2 actuelle)
  c  : évolutive (LED annulaire Ø50, ventilateur 40 mm, IMU réservés)
  ar : a + logement radar XM125 fermé par une trappe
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
import build_concept_A2 as A2

DEFAULT_INNER = PP.HEAD_A_INNER
DEFAULT_CAMZ = PP.head_a_cam_z
HEAD_KEYS = {"head_a", "head_a_lid", "pi", "heatsink", "camera", "ribbon", "bumpers"}
FAN30 = (30.0, 30.0, 7.0, 6.0)        # L, l, épaisseur, masse
FAN40 = (40.0, 40.0, 10.0, 12.0)


def setup(inner, camz=None):
    PP.HEAD_A_INNER = inner
    PP.head_a_cam_z = camz or DEFAULT_CAMZ


def soc_xy():
    """Centre du SoC du Pi (dans la tête, Pi tourné de 180°)."""
    return PP.head_a_x0() + P.WALL + 89.5 - 25.75, getattr(PP, 'PI_Y_HEAD', 27.0) - 32.5


def fan(dims, x, y, z_top):
    L, l, t, _ = dims
    f = cq.Workplane("XY").box(L, l, t, centered=(True, True, False)).edges("|Z").fillet(2.0)
    f = f.cut(cq.Workplane("XY").circle(L / 2 - 1.5).circle(L * 0.2).extrude(t))
    for i in range(7):   # pales
        f = f.union(cq.Workplane("XY").box(L / 2 - 2, 2.0, t - 1, centered=(False, True, False))
                    .rotate((0, 0, 0), (0, 0, 1), i * 360 / 7 + 10))
    f = f.intersect(cq.Workplane("XY").box(L, l, t, centered=(True, True, False)))
    return f.translate((x, y, z_top - t))


def grille_cut(x, y, d, z0, h=10.0, bar=2.0, slot=2.6):
    cuts = None
    n = int(d // (bar + slot)) + 1
    for i in range(n):
        yy = -d / 2 + i * (bar + slot) + slot / 2
        s = cq.Workplane("XY").box(d, slot, h, centered=(True, True, False)).translate((0, yy, 0))
        cuts = s if cuts is None else cuts.union(s)
    cuts = cuts.intersect(cq.Workplane("XY").circle(d / 2).extrude(h))
    return cuts.translate((x, y, z0))


def fan_screw_holes(x, y, pitch, z0, h=10.0):
    s = None
    for sx in (-1, 1):
        for sy in (-1, 1):
            c = cq.Workplane("XY").center(x + sx * pitch / 2, y + sy * pitch / 2).circle(1.7).extrude(h).translate((0, 0, z0))
            s = c if s is None else s.union(c)
    return s


def high_vents(body, n=5):
    """Ouïes hautes de sortie d'air sur les 2 flancs (en plus des basses d'origine)."""
    ix, iy, iz = PP.HEAD_A_INNER
    x0, zf = PP.head_a_x0(), PP.head_a_floor_z()
    for i in range(n):
        for sy in (-1, 1):
            body = body.cut(cq.Workplane("XY").box(7, 8, 7).translate((x0 + 40 + i * 11, sy * (iy / 2 + P.WALL / 2), zf + iz - 6)))
    return body


def std_head(extra_body=None, lid_fn=None, label_body="Boîtier de tête", label_lid="Couvercle"):
    """Groupe tête A (Pi + dissipateur + caméra + nappe) + pare-chocs, avec retouches éventuelles du boîtier/couvercle."""
    parts = []
    for p in B.head_group_A():
        if p.key in ("yoke", "pin"):
            continue
        if p.key == "head_a" and extra_body:
            p = B.Part("head_a", label_body, extra_body(PP.head_a()), B.COL["print1"], group="head", explode=(110, 0, 0))
        elif p.key == "head_a" :
            p.label = label_body
        if p.key == "head_a_lid":
            solid = lid_fn(PP.head_a_lid()) if lid_fn else PP.head_a_lid()
            p = B.Part("head_a_lid", label_lid, solid, B.COL["print2"], group="head", explode=(110, 0, 90))
        parts.append(p)
    parts.append(B.Part("bumpers", "Pare-chocs aux coins (TPU, sinon PETG)", A2.head_bumpers(), "#e07b39", group="head",
                        explode=(110, 0, 0)))
    return parts


# ------------------------------------------------------------------ variantes


def variant_a(radar=False, led=False):
    inner = (DEFAULT_INNER[0], DEFAULT_INNER[1] + (10.0 if radar else 0.0), DEFAULT_INNER[2])
    setup(inner)
    ix, iy, iz = inner
    sx, sy = soc_xy()
    z_top = PP.head_a_floor_z() + iz
    lid_z = z_top

    def body(b):
        b = high_vents(b)
        if radar:
            xf = PP.head_a_front_inner_x()
            b = b.cut(cq.Workplane("YZ").center(RADAR_Y, RADAR_Z).rect(17.0, 20.0).extrude(10).translate((xf - 2, 0, 0)))
            for zz in (-14.0, 14.0):   # 2 trous M2 de la trappe
                b = b.cut(cq.Workplane("YZ").center(RADAR_Y, RADAR_Z + zz * 0.0 + (13.5 if zz > 0 else -13.5)).circle(0.9)
                          .extrude(10).translate((xf - 2, 0, 0)))
        return b

    lid_top = z_top + P.WALL
    xb = PP.head_a_front_inner_x() + P.WALL           # face avant extérieure

    def lid(l):
        l = l.cut(grille_cut(sx, sy, 27.0, lid_z - 3))
        l = l.cut(fan_screw_holes(sx, sy, 24.0, lid_z - 3))
        if led:
            tab = cq.Workplane("XY").box(16.0, 60.0, 1.2, centered=(False, True, False)).translate((xb - 16.0, 0, lid_top))
            plate = (cq.Workplane("XY").box(2.4, LED_PLATE_W, LED_PLATE_H, centered=(False, True, False))
                     .translate((xb - 2.4, 0, lid_top + 1.2)))
            rib = cq.Workplane("XY").box(10.0, 2.4, 8.0, centered=(False, True, False)).translate((xb - 12.4, 0, lid_top + 1.2))
            l = l.union(tab).union(plate).union(rib)
            l = l.cut(cq.Workplane("XY").center(xb - 9.0, 12.0).circle(2.0).extrude(10).translate((0, 0, lid_top - 4)))  # passage 3 fils
        return l

    parts = std_head(body, lid,
                     label_body="Boîtier : Pi 4 + caméra, ouïes basses (entrée) et hautes (sortie)" + (", logement radar" if radar else ""),
                     label_lid="Couvercle avec grille Ø27 + 4 vis M3 du ventilateur" + (" + bandeau LED à l'avant" if led else ""))
    if led:
        n = 4
        strip = (cq.Workplane("XY").box(1.0, n * 16.67, 10.0, centered=(False, True, False))
                 .translate((xb, 0, lid_top + 1.2 + (LED_PLATE_H - 10.0) / 2)))
        for i in range(n):
            yy = -n * 16.67 / 2 + 16.67 * (i + 0.5)
            strip = strip.union(cq.Workplane("XY").box(1.6, 5.0, 5.0, centered=(False, True, True))
                                .translate((xb + 1.0, yy, lid_top + 1.2 + LED_PLATE_H / 2)))
        parts.append(B.Part("led", "Bande LED WS2812B, 4 LED (5 V, GND, signal GPIO18) collée sur le bandeau",
                            strip, B.COL["led"], mass=4, kind="buy", group="head", explode=(150, 0, 90)))
    parts.append(B.Part("fan", "Ventilateur 5 V 30 × 30 × 7 sous le couvercle (souffle sur le dissipateur)",
                        fan(FAN30, sx, sy, z_top), B.COL["fan"], mass=FAN30[3], kind="buy", group="head", explode=(110, 0, 55)))
    if radar:
        xf = PP.head_a_front_inner_x()
        carrier = (cq.Workplane("YZ").center(RADAR_Y, RADAR_Z).rect(20.0, 24.0).extrude(1.6).translate((xf - 4.6, 0, 0)))
        module = (cq.Workplane("YZ").center(RADAR_Y, RADAR_Z).rect(15.0, 18.6).extrude(2.4).translate((xf - 3.0 + 0.6, 0, 0)))
        parts.append(B.Part("radar", "Emplacement radar XM125 18,6 × 15 sur petite carte (vide au départ)",
                            carrier.union(module), B.COL["imu"], mass=0, kind="future", group="head", explode=(160, 0, 0)))
        trap = (cq.Workplane("YZ").center(RADAR_Y, RADAR_Z).rect(20.0, 33.0).extrude(2.0).translate((xf + P.WALL, 0, 0))
                .edges("|X").fillet(2.5))
        for zz in (-13.5, 13.5):
            trap = trap.cut(cq.Workplane("YZ").center(RADAR_Y, RADAR_Z + zz).circle(1.1).extrude(3).translate((xf + P.WALL - 0.5, 0, 0)))
        parts.append(B.Part("trap", "Trappe radar (2 vis M2) — se retire quand le radar est monté", trap, "#c0392b",
                            group="head", explode=(200, 0, 0)))
    return parts


RADAR_Y, RADAR_Z = -22.0, -2.0
LED_PLATE_W, LED_PLATE_H = 70.0, 12.0


# ------------------------------------------------------------------ assemblage / stats
