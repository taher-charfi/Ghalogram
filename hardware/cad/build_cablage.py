# -*- coding: utf-8 -*-
"""Câblage de la canne A2 retenue en 3D : power bank -> tube -> tête, bouton + LED -> tube -> tête.
Used by build_impression.py: assembly() gives every part in place (tube machining, power-bank box window)."""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, HERE)
import cadquery as cq
import params as P
import components as C
import printed_parts as PP
import build_A2_retenue as R          # applique la charnière à goupille (HI.apply)
import hinge_index as HI
import build_concepts as B
import build_concept_A2 as A2
import build_heads_A2 as H
import etude_cablage as E

D_INNER = (H.DEFAULT_INNER[0], H.DEFAULT_INNER[1] + 10, H.DEFAULT_INNER[2])
COL_USB, COL_WIRE, COL_FAN, COL_BUNDLE = "#1c1c1c", "#e67e22", "#c0392b", "#3d3d3d"
EXPECTED = {("plug_a", "powerbank"), ("wires", "button"), ("wires", "status_led"), ("bundle_fix", "collar_c"), ("loop0", "collar_c")}   # branchements voulus
GHOST = {"tube", "grip", "ebox", "ebox_lid", "head_a", "head_a_lid", "cuff", "caps"}


def polytube(pts, r):
    s = None
    pts = [cq.Vector(*p) for p in pts]
    for a, b in zip(pts[:-1], pts[1:]):
        d = b - a
        if d.Length < 1e-6:
            continue
        cyl = cq.Workplane("XY").add(cq.Solid.makeCylinder(r, d.Length, a, d.normalized()))
        s = cyl if s is None else s.union(cyl)
    for p in pts[1:-1]:
        s = s.union(cq.Workplane("XY").add(cq.Solid.makeSphere(r, p, angleDegrees1=-90, angleDegrees2=90)))
    return s


def grip_to_world(p):
    """Repère local poignée -> global (rotation de GRIP_UP_RAKE autour de Y, règle de la main droite)."""
    a = math.radians(A2.GRIP_UP_RAKE)
    x, y, z = p
    return (x * math.cos(a) + z * math.sin(a) + A2.GRIP_X, y, -x * math.sin(a) + z * math.cos(a))


def geometry():
    H.setup(D_INNER)
    hx, px = P.HEAD_X, PP.PIVOT_X
    x0, zf = PP.head_a_x0(), PP.head_a_floor_z()
    cy = HI.cable_y()
    z_in = zf + 10.0
    return dict(hx=hx, px=px, x0=x0, zf=zf, cy=cy, z_in=z_in, xs=HI.slot_center_x(),
                x_usbc=x0 + P.WALL + 89.5 - P.PI_USBC_X, x_hdr=x0 + P.WALL + 89.5 - 16.0)


def cables(g, pb_box):
    hx, px, x0, zf, cy, z_in, xs = g["hx"], g["px"], g["x0"], g["zf"], g["cy"], g["z_in"], g["xs"]
    pb_x0, pb_z = pb_box[0], (pb_box[4] + pb_box[5]) / 2
    parts = []
    # --- prise USB-A dans la power bank (sort par la fenêtre arrière du boîtier)
    plug_a = (cq.Workplane("XY").box(30.0, 16.0, 8.0, centered=(False, True, True)).translate((pb_x0 - 30.0, 0, pb_z))
              .union(cq.Workplane("XY").box(12.0, 12.0, 4.5, centered=(False, True, True)).translate((pb_x0 - 1.0, 0, pb_z))))
    parts.append(B.Part("plug_a", "Prise USB-A branchée sur la power bank (sort par la fenêtre arrière du boîtier)", plug_a,
                        COL_USB, mass=0, kind="cable"))
    # --- câble USB : arrière -> bout du tube ouvert -> dans le tube -> fente avant
    t_end = -P.TUBE_REAR
    usb = [(pb_x0 - 30, 0, pb_z), (t_end - 18, 0, pb_z), (t_end - 22, -3, -10), (t_end - 10, -4.5, -4.5),
           (hx - 64, -4.5, -4.5), (xs, -2.0, -PP.R_TUBE - 2)]
    parts.append(B.Part("usb", "Câble USB-A → USB-C (3 A, ≈ 2 m) : entre par l'arrière du tube ouvert, ressort par la fente avant",
                        polytube(usb, 2.2), COL_USB, mass=40, kind="cable"))
    # --- 4 fils bouton + LED : poignée -> canal -> tube -> fente avant
    T = A2.GRIP_UP_H
    z0 = T - 14.0
    loc = [(R.LED_X, 0, T - 3.6), (R.BTN_X + 2.5, 0, T - 3.6), (R.BTN_X, 0, z0 + 1.0), (R.BTN_X, 0, 2.0)]
    w = [grip_to_world(p) for p in loc]
    w += [(w[-1][0] + 3, 3.5, 4.0), (hx - 64, 3.5, 4.0), (xs + 3, 2.0, -PP.R_TUBE - 2)]
    parts.append(B.Part("wires", "4 fils bouton + LED (GND, GPIO17, GPIO18, 5 V) : poignée → canal → tube",
                        polytube(w, 1.5), COL_WIRE, mass=8, kind="cable"))
    # --- faisceau sous gaine spirale : partie fixe (fente -> anneau, attachée au bras) + boucle libre en U
    F = (px, 0.0, HI.GUIDE_FZ)
    S = (xs, 0.0, -PP.R_TUBE - 2.0)
    pf, _ = E.fixed_path(S, (px, 0.0, HI.GUIDE_FZ + HI.RING_L / 2 + 0.5))
    parts.append(B.Part("bundle_fix", "Faisceau (câble USB + 4 fils) sous gaine spirale : partie FIXE, fente → bras → anneau (≈ 9 cm, 2 rilsans)",
                        E.tube_compound(pf, E.R_BUNDLE), COL_BUNDLE, mass=0, kind="cable"))
    keys = {}
    for deg, lab in ((0, "0°"), (90, "90° gauche"), (-90, "90° droite")):
        Dd, _ = E.entry(deg)
        pts, _ = E.u_path(F, Dd, 16.0)
        k = "loop%d" % deg if deg >= 0 else "loopm90"
        keys[str(deg)] = [k]
        parts.append(B.Part(k, "BOUCLE LIBRE (le câble lui-même, ≈ 10 cm, rien d'imprimé), tête à " + lab,
                            E.tube_compound(pts, E.R_BUNDLE), COL_BUNDLE, mass=0, kind="cable"))
    # --- dans la tête (tournent avec elle) : adaptateur, prise, Dupont = modèles de l'étude
    ports, _ = E.port_parts()
    for p in ports:
        if p.key == "plug_c":
            p.color = COL_USB
        parts.append(p)
    ex, ey = HI.entry_xy()
    X0 = x0 + P.WALL + 89.5
    zp = zf + 2.0 + P.PI_T + 2.75
    yp = PP.PI_Y_HEAD + 6.8
    usb_in = [(ex, ey, zf - 3.0), (ex, ey, zf + 4.0), (ex + 12.0, yp, zp), (X0 - 38.0, yp, zp)]
    parts.append(B.Part("usb_in", "Câble USB dans la tête : monte par le fond, longe le flanc gauche jusqu'à l'adaptateur coudé",
                        polytube(usb_in, 2.2), COL_USB, mass=0, kind="cable", group="head"))
    zw = zf + 27.5
    w_in = [(ex - 3.0, ey - 3.5, zf - 3.0), (ex - 3.0, ey - 3.5, zf + 4.0), (ex - 3.0, ey - 3.5, zw), (ex - 3.0, -31.5, zw),
            (X0 - 19.0, -31.5, zw)]
    parts.append(B.Part("wires_in", "4 fils dans la tête : montent, passent au-dessus des prises USB-A, longent le flanc droit jusqu'aux broches 2, 11, 12, 14",
                        polytube(w_in, 1.5), COL_WIRE, mass=0, kind="cable", group="head"))
    sx, sy = H.soc_xy()
    fan_w = [(sx, sy - 15.5, zf + 27.0), (sx, -31.0, zf + 27.0), (X0 - 12.0, -31.0, zf + 27.0)]
    parts.append(B.Part("fan_w", "2 fils du ventilateur → broches 4 (5 V) et 6 (GND)", polytube(fan_w, 1.0), COL_FAN,
                        mass=0, kind="cable", group="head"))
    # --- colliers rilsan (repères)
    ties = None
    tl = [(t_end - 14, 0, pb_z + 6, 6.0)] + [(float(pf[i][0]), 0.0, float(pf[i][2]), 4.5) for i in (len(pf) // 3, 2 * len(pf) // 3)]
    for (x, y, z, r) in tl:
        tie = cq.Workplane("YZ").circle(r + 1.0).circle(r).extrude(3.5).translate((x - 1.75, y, z))
        ties = tie if ties is None else ties.union(tie)
    parts.append(B.Part("ties", "Colliers rilsan (sortie arrière, pontet du collier passe-câble)", ties, "#f5f5f5", mass=1,
                        kind="buy"))
    return parts, keys


def assembly():
    parts = R.assembly()
    g = geometry()
    out = []
    pb_box = None
    for p in parts:
        if p.key == "powerbank":
            pb_box = p.bbox
    inner = (P.PB_L + 4, P.PB_W + 4, P.PB_T + 4)
    for p in parts:
        if p.key == "tube":
            t = p.solid.cut(HI.tube_machining()).cut(cq.Workplane("XY").center(R.BTN_X, 0).circle(3.0).extrude(PP.R_TUBE + 2))
            p = B.Part("tube", "Perche Ø25 : fente 22 × 8,5 sous l'avant + trou Ø6 sous la poignée (à usiner)", t,
                       B.COL["tube"], mass=p.mass, kind="buy")
        elif p.key == "ebox":
            x = P.BOX_GRIP_X
            win = (cq.Workplane("YZ").center(0, (pb_box[4] + pb_box[5]) / 2).rect(18.0, 10.0).extrude(8)
                   .translate((x - inner[0] / 2 - P.WALL - 3, 0, 0)))
            p = B.Part("ebox", "Boîtier power bank : fenêtre arrière 18 × 10 pour la prise USB-A (et la recharge)",
                       p.solid.cut(win), p.color, explode=p.explode)
        if p.key in GHOST:
            p.ghost = True
        out.append(p)
    out.append(B.Part("collar_c", "IMPRIMÉ : collier passe-câble + bras + anneau en C sous l'axe (1 pièce)",
                      HI.cable_guide(HI.GUIDE_FZ, (0.0, 0.0, -1.0)), "#16a085", explode=(0, 0, -40)))
    cab, keys = cables(g, pb_box)
    return out + cab, keys, g
