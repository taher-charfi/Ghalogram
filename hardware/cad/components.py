# -*- coding: utf-8 -*-
"""Composants ACHETÉS, en volumes simplifiés à leurs vraies dimensions (CadQuery).
Chaque fonction renvoie un solide CadQuery dans son repère local :
  - Pi 4      : coin (0,0,0) = coin de la carte côté USB-C / bord des ports ; X le long des 85 mm, Y le long des 56 mm, Z vers le haut (composants).
  - Caméra v2 : (u, v) = (sens nappe, hauteur) sur le PCB, Z = vers l'objectif. Origine = coin du PCB opposé au connecteur, en bas.
  - Power bank, téléphone : boîte centrée.
  - Bouton    : centré sur l'axe du plongeur, base des pattes à Z = 0.
"""
import math
import cadquery as cq
import params as P


def pi4():
    """Raspberry Pi 4 B : carte + connecteurs saillants (USB-C, 2x micro-HDMI, jack, CSI, GPIO, USB, Ethernet)."""
    L, W, T = P.PI_L, P.PI_W, P.PI_T
    board = (cq.Workplane("XY").box(L, W, T, centered=False)
             .edges("|Z").fillet(P.PI_CORNER_R))
    for (x, y) in P.PI_HOLES:
        board = board.cut(cq.Workplane("XY").center(x, y).circle(P.PI_HOLE_D / 2).extrude(T))
    z0 = T

    def blk(x0, y0, lx, ly, h):
        return cq.Workplane("XY").box(lx, ly, h, centered=False).translate((x0, y0, z0))

    s = board
    s = s.union(blk(P.PI_USBC_X - 4.5, -1.3, 9.0, 7.5, 3.2))            # USB-C
    s = s.union(blk(26.0 - 3.75, -1.0, 7.5, 7.5, 3.0))                  # micro HDMI 0
    s = s.union(blk(39.5 - 3.75, -1.0, 7.5, 7.5, 3.0))                  # micro HDMI 1
    s = s.union(blk(54.0 - 3.5, -2.0, 7.0, 7.0, 6.0))                   # jack audio
    s = s.union(blk(P.PI_CSI_X - 2.75, P.PI_CSI_Y0, 5.5, P.PI_CSI_Y1 - P.PI_CSI_Y0, 5.5))  # connecteur CSI
    s = s.union(blk(1.0, 20.0, 5.5, 22.5, 5.5))                         # connecteur DSI
    s = s.union(blk(P.PI_GPIO_X0, 49.0, P.PI_GPIO_X1 - P.PI_GPIO_X0, 5.0, 8.5))  # header GPIO 40 broches
    s = s.union(blk(L - 21.5, 45.75 - 8.0, 21.5 + 1.5, 16.0, 13.5))     # Ethernet
    s = s.union(blk(L - 17.0, 27.0 - 6.55, 17.0 + 2.0, 13.1, 16.0))     # USB x2
    s = s.union(blk(L - 17.0, 9.0 - 6.55, 17.0 + 2.0, 13.1, 16.0))      # USB x2
    s = s.union(blk(25.75 - 7.5, 32.5 - 7.5, 15.0, 15.0, 2.4))          # SoC BCM2711
    s = s.union(blk(-2.5, 22.0, 14.0, 12.0, 1.5).translate((0, 0, -T - 1.5)))  # microSD (dessous)
    return s


def pi4_heatsink():
    """Dissipateur alu sur le SoC (pièce à acheter, ~5 DT)."""
    return (cq.Workplane("XY").box(15.0, 15.0, P.PI_HEATSINK_H, centered=False)
            .translate((25.75 - 7.5, 32.5 - 7.5, P.PI_T + 2.4)))


def camera_v2():
    """Camera Module v2.1 : PCB 25 x 23.862, 4 trous Ø2.2, objectif carré 8.5, connecteur nappe au dos."""
    W, H, T = P.CAM_W, P.CAM_H, P.CAM_T
    pcb = cq.Workplane("XY").box(W, H, T, centered=False).edges("|Z").fillet(2.0)
    for (u, v) in P.CAM_HOLES:
        pcb = pcb.cut(cq.Workplane("XY").center(u, v).circle(P.CAM_HOLE_D / 2).extrude(T))
    u, v = P.CAM_LENS_UV
    lens = (cq.Workplane("XY").box(P.CAM_LENS_SQ, P.CAM_LENS_SQ, P.CAM_LENS_H, centered=False)
            .translate((u - P.CAM_LENS_SQ / 2, v - P.CAM_LENS_SQ / 2, T)))
    lens = lens.union(cq.Workplane("XY").center(u, v).circle(2.5).extrude(1.0).translate((0, 0, T + P.CAM_LENS_H)))
    conn = (cq.Workplane("XY").box(P.CAM_CONN_W, P.CAM_CONN_L, P.CAM_CONN_H, centered=False)
            .translate((W - P.CAM_CONN_W, (H - P.CAM_CONN_L) / 2, -P.CAM_CONN_H)))
    return pcb.union(lens).union(conn)


def ribbon(length, thickness=0.3):
    """Nappe plate : bande de largeur CAM_RIBBON_W, le long de +X, centrée en Y, épaisseur selon Z."""
    return cq.Workplane("XY").box(length, P.CAM_RIBBON_W, thickness, centered=(False, True, True))


def ribbon_loop(radius, width=None, angle=180.0, thickness=0.4):
    """Portion de nappe pliée : arc de rayon `radius` (axe Y), ouverture `angle` degrés."""
    w = width or P.CAM_RIBBON_W
    return (cq.Workplane("XZ").center(0, 0)
            .circle(radius + thickness / 2).circle(max(radius - thickness / 2, 0.1))
            .extrude(w / 2, both=True)
            .intersect(cq.Workplane("XY").box(2 * radius + 2, w + 2, radius + 1, centered=(True, True, False))))


def power_bank():
    return cq.Workplane("XY").box(P.PB_L, P.PB_W, P.PB_T).edges("|X").fillet(min(5.0, P.PB_T / 2 - 0.5))


def phone():
    return cq.Workplane("XY").box(P.PHONE_L, P.PHONE_W, P.PHONE_T).edges("|Z").fillet(8.0)


def button():
    """Bouton tactile 12 x 12 + capuchon carré + plaque à trous (support)."""
    b = P.BTN_BODY
    body = cq.Workplane("XY").box(b, b, 3.5, centered=(True, True, False))
    plunger = cq.Workplane("XY").circle(3.5 / 2).extrude(P.BTN_BODY_H).translate((0, 0, 0))
    cap = (cq.Workplane("XY").box(P.BTN_CAP, P.BTN_CAP, P.BTN_CAP_H, centered=(True, True, False))
           .edges("|Z").fillet(1.0).translate((0, 0, P.BTN_BODY_H - 1.5)))
    pins = cq.Workplane("XY")
    px, py = P.BTN_PIN_PITCH
    for sx in (-1, 1):
        for sy in (-1, 1):
            pins = pins.union(cq.Workplane("XY").box(0.7, 1.0, 3.5, centered=(True, True, False))
                              .translate((sx * px / 2, sy * py / 2, -3.5)))
    board = cq.Workplane("XY").box(*P.PERF_BOARD, centered=(True, True, False)).translate((0, 0, -3.5 - P.PERF_BOARD[2]))
    return body.union(plunger).union(cap).union(pins).union(board)


def tube(length=None):
    L = length or P.TUBE_LEN
    r, t = P.TUBE_OD / 2, P.TUBE_WALL
    return cq.Workplane("YZ").circle(r).circle(r - t).extrude(L)


def tube_mass(length=None, material=None):
    L = length or P.TUBE_LEN
    m = material or P.TUBE_MATERIAL
    r, t = P.TUBE_OD / 2, P.TUBE_WALL
    area = math.pi * (r ** 2 - (r - t) ** 2)
    return area * L * P.TUBE_DENSITY[m]


def tube_deflection(load_g, length_mm, material=None, od=None, wall=None):
    """Flèche (mm) d'un tube encastré portant une masse `load_g` au bout d'une longueur `length_mm`."""
    m = material or P.TUBE_MATERIAL
    D = od or P.TUBE_OD
    t = wall or P.TUBE_WALL
    d = D - 2 * t
    I = math.pi / 64 * (D ** 4 - d ** 4)
    F = load_g * 9.81e-3
    return F * length_mm ** 3 / (3 * P.TUBE_E_MODULUS[m] * I)
