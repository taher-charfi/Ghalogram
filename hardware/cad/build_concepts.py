# -*- coding: utf-8 -*-
"""Base of the wand assembly: the Part class (solid, mass, centre of gravity), placement helpers, the tube, the
parts common to every version and the head group. Used by the other build_*.py files (no output of its own)."""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import params as P
import components as C
import printed_parts as PP


# ----------------------------------------------------------------- couleurs
COL = dict(tube="#a7adb5", print1="#3b82c4", print2="#5aa6d6", print3="#2c6aa0", print4="#7cc0e6",
           pi="#2e8b57", heatsink="#8c8c8c", cam="#1e7a4a", pb="#3a3a3a", phone="#1b1b1b",
           button="#d64541", ribbon="#e5d6aa", bolt="#6b6b6b", evo="#b56cd6", fan="#e0a030", led="#f2e36b", imu="#8e44ad")

GRAV = 9.81e-3   # N par gramme


class Part:
    def __init__(self, key, label, solid, color, mass=None, group="body", explode=(0, 0, 0), kind="print", fill=0.95,
                 note=""):
        self.key, self.label, self.solid, self.color = key, label, solid, color
        self.group, self.explode, self.kind, self.note = group, explode, kind, note
        v = solid.val() if hasattr(solid, "val") else solid
        self.volume = v.Volume()
        bb = v.BoundingBox()
        self.bbox = (bb.xmin, bb.xmax, bb.ymin, bb.ymax, bb.zmin, bb.zmax)
        self.mass = mass if mass is not None else self.volume * P.PETG_DENSITY * fill
        c = v.Center()
        self.cg = (c.x, c.y, c.z)



def place(solid, rot=(), tr=(0, 0, 0)):
    s = solid
    for axis, deg in rot:
        s = s.rotate((0, 0, 0), axis, deg)
    return s.translate(tr)


def camera_at(front_x, yc, zc):
    """Caméra v2.1 en PORTRAIT, objectif vers +X, base de l'objectif à x = front_x, centre optique en (yc, zc)."""
    u, v = P.CAM_LENS_UV
    return place(C.camera_v2(), rot=[((1, 0, 0), 90), ((0, 0, 1), 90)], tr=(front_x - P.CAM_T, yc - u, zc - v))


def tube_part():
    return Part("tube", "Perche alu Ø25 × 1,5 (L = %d mm)" % P.TUBE_LEN,
                C.tube().translate((-P.TUBE_REAR, 0, 0)), COL["tube"], mass=C.tube_mass(), kind="buy",
                note="tube rond aluminium")


def common_parts(phone_printed=True):
    parts = [tube_part(),
             Part("cuff", "Appui-avant-bras (berceau + sangle)", PP.cuff(), COL["print2"], explode=(0, 0, 70)),
             Part("grip", "Poignée pistolet + logement bouton", PP.grip(), COL["print1"], fill=0.45, explode=(0, 0, -90)),
             ]
    bx, by, bz = PP.button_pose()
    parts.append(Part("button", "Bouton 12 × 12 + capuchon (sur plaque à trous)", C.button().translate((bx, by, bz)),
                      COL["button"], mass=P.BTN_MASS + 2, kind="buy", explode=(0, 70, 0)))
    parts.append(Part("phone_mount", "Support téléphone réglable (imprimé) — ou support vélo du commerce",
                      PP.phone_mount(), COL["print3"], explode=(0, 0, 80)))
    px, py, pz, tilt = PP.phone_pose()
    zc = 3.3 + P.PHONE_T / 2
    ph = place(C.phone(), rot=[((0, 0, 1), 90), ((0, 1, 0), tilt)],
               tr=(px + zc * math.sin(math.radians(tilt)), py, pz + zc * math.cos(math.radians(tilt))))
    parts.append(Part("phone", "Téléphone de l'opérateur en portrait (160 × 75 × 8,5, 190 g)", ph, COL["phone"],
                      mass=P.PHONE_MASS, kind="buy", explode=(0, 0, 150)))
    return parts


def head_group_A():
    """Tête A : Pi 4 + dissipateur + caméra dans un boîtier articulé."""
    ix, iy, iz = PP.HEAD_A_INNER
    x0 = PP.head_a_x0()
    zf = PP.head_a_floor_z()
    xf = PP.head_a_front_inner_x()
    parts = [Part("yoke", "Bouchon de tube + fourche de charnière", PP.yoke(), COL["print4"], fill=0.6, explode=(50, 0, 0)),
             Part("pin", "Boulon M5 × 45 + écrou papillon (orientation de la tête)", PP.hinge_pin(), COL["bolt"],
                  mass=12, kind="buy", explode=(50, 0, 80)),
             Part("head_a", "Tête A : boîtier Pi 4 + caméra (articulé)", PP.head_a(), COL["print1"], group="head",
                  explode=(120, 0, 0)),
             Part("head_a_lid", "Couvercle de tête (accès microSD / ports)", PP.head_a_lid(), COL["print2"], group="head",
                  explode=(120, 0, 80))]
    pi = place(C.pi4(), rot=[((0, 0, 1), 180)], tr=(x0 + P.WALL + 89.5, getattr(PP, 'PI_Y_HEAD', 27.0), zf + 2.0))
    hs = place(C.pi4_heatsink(), rot=[((0, 0, 1), 180)], tr=(x0 + P.WALL + 89.5, getattr(PP, 'PI_Y_HEAD', 27.0), zf + 2.0))
    parts.append(Part("pi", "Raspberry Pi 4 B (dans la tête)", pi, COL["pi"], mass=P.PI_MASS, kind="buy", group="head",
                      explode=(120, 0, -70)))
    parts.append(Part("heatsink", "Dissipateur alu sur le SoC", hs, COL["heatsink"], mass=P.PI_HEATSINK_MASS, kind="buy",
                      group="head", explode=(120, 0, -100)))
    cam = camera_at(xf, PP.CAM_LENS_OFF_Y, PP.head_a_cam_z())
    parts.append(Part("camera", "Camera Module v2.1 (portrait, face avant)", cam, COL["cam"], mass=P.CAM_MASS, kind="buy",
                      group="head", explode=(190, 0, 0)))
    # nappe 15 cm : du connecteur CSI (x0+89-45, y 27-1..27-23.5) vers la caméra, boucle simplifiée
    csi_x = x0 + P.WALL + 89.5 - P.PI_CSI_X
    rib = C.ribbon(xf - 6 - csi_x).translate((csi_x, getattr(PP, 'PI_Y_HEAD', 27.0) - 12.0, zf + 2.0 + 8.5))
    parts.append(Part("ribbon", "Nappe CSI 15 cm (fournie)", rib, COL["ribbon"], mass=2, kind="buy", group="head",
                      explode=(120, 0, 40)))
    return parts


def grip_box(inner, with_pi):
    x = P.BOX_GRIP_X
    z_top = PP.ebox_interior_top()
    parts = [Part("ebox", "Boîtier électronique sous le tube (contrepoids)", PP.ebox(x, inner), COL["print3"],
                  explode=(0, 0, -110)),
             Part("ebox_lid", "Couvercle du boîtier (4 vis M3)", PP.ebox_lid(x, inner), COL["print4"],
                  explode=(0, 0, -190)),
             Part("caps", "Cavaliers de serrage du boîtier (×2, 4 vis M4)", PP.clamp_caps_for_box(x, inner), COL["print2"],
                  explode=(0, 0, 60))]
    if with_pi:
        pi = place(C.pi4(), rot=[((1, 0, 0), 180)], tr=(x - 48 + 2.5, 28.0, z_top - 3.0))
        parts.append(Part("pi", "Raspberry Pi 4 B (composants vers le bas, ports vers l'arrière)", pi, COL["pi"],
                          mass=P.PI_MASS, kind="buy", explode=(0, 0, -130)))
        hs = place(C.pi4_heatsink(), rot=[((1, 0, 0), 180)], tr=(x - 48 + 2.5, 28.0, z_top - 3.0))
        parts.append(Part("heatsink", "Dissipateur alu sur le SoC", hs, COL["heatsink"], mass=P.PI_HEATSINK_MASS,
                          kind="buy", explode=(0, 0, -140)))
        pb_z = z_top - 22.4 - P.PB_T / 2
    else:
        pb_z = z_top - 2 - P.PB_T / 2
    pb = C.power_bank().translate((x, 0, pb_z))
    parts.append(Part("powerbank", "Power bank 5000 mAh (prises vers l'arrière)", pb, COL["pb"], mass=P.PB_MASS,
                      kind="buy", explode=(0, 0, -160)))
    return parts


def concept_A():
    inner = (P.PB_L + 4, P.PB_W + 4, P.PB_T + 4)
    return common_parts() + grip_box(inner, with_pi=False) + head_group_A()


# ----------------------------------------------------------------- variantes de tête (vue dédiée)


# ----------------------------------------------------------------- statistiques
