# -*- coding: utf-8 -*-
"""TEMPS 1 — assemble les concepts A, B, C (+ variantes de tête), calcule masses / centre de gravité / moments,
et exporte les maillages compacts pour la page HTML autonome.
Usage :  python cad/build_concepts.py   (depuis le dossier 'phase 3')
Sortie :  cad/out/concepts.json
"""
import base64
import json
import math
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadquery as cq
import numpy as np
import params as P
import components as C
import printed_parts as PP

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "cad", "out")
os.makedirs(OUT, exist_ok=True)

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

    def mesh_b64(self, tol=0.25, ang=0.35):
        v = self.solid.val() if hasattr(self.solid, "val") else self.solid
        verts, tris = v.tessellate(tol, ang)
        arr = np.array([(p.x, p.y, p.z) for p in verts], dtype=np.float64)
        q = np.round(arr / 0.05).astype(np.int16)
        idx = np.array(tris, dtype=np.uint32).ravel()
        if len(arr) < 65535:
            idx_b = idx.astype(np.uint16).tobytes()
            itype = "u16"
        else:
            idx_b = idx.tobytes()
            itype = "u32"
        return dict(nv=len(arr), nt=len(tris), itype=itype,
                    pos=base64.b64encode(q.tobytes()).decode(), idx=base64.b64encode(idx_b).decode())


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


def head_group_mini():
    ix, iy, iz = PP.HEAD_MINI_INNER
    x0 = PP.head_mini_x0()
    parts = [Part("yoke", "Bouchon de tube + fourche de charnière", PP.yoke(), COL["print4"], fill=0.6, explode=(50, 0, 0)),
             Part("pin", "Boulon M5 × 45 + écrou papillon (orientation de la tête)", PP.hinge_pin(), COL["bolt"],
                  mass=12, kind="buy", explode=(50, 0, 80)),
             Part("head_mini", "Tête légère : boîtier caméra (articulé)", PP.head_mini(), COL["print1"], group="head",
                  explode=(110, 0, 0)),
             Part("head_mini_cover", "Façade caméra (fenêtre + 4 vis M2)", PP.head_mini_cover(), COL["print2"],
                  group="head", explode=(190, 0, 0))]
    cam = camera_at(x0 + ix, PP.CAM_LENS_OFF_Y, 0.0)
    parts.append(Part("camera", "Camera Module v2.1 (portrait)", cam, COL["cam"], mass=P.CAM_MASS, kind="buy",
                      group="head", explode=(150, 0, 0)))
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


def concept_B():
    inner = (max(P.PI_L + 4, P.PB_L) + 4, max(P.PI_W + 2, P.PB_W) + 4, P.PI_H_TOTAL + P.PB_T + 6)
    parts = common_parts() + grip_box(inner, with_pi=True) + head_group_mini()
    rib = C.ribbon(P.HEAD_X - 40 - (P.BOX_GRIP_X + 40)).translate((P.BOX_GRIP_X + 40, 0, 0))
    parts.append(Part("ribbon_long", "Nappe CSI longue ≈ 1 m (à acheter) — passe DANS le tube", rib, COL["ribbon"],
                      mass=8, kind="buy", explode=(0, 0, 0)))
    return parts


def concept_C(pibox_x=None):
    pibox_x = P.HEAD_X - 150 if pibox_x is None else pibox_x
    inner = (P.PB_L + 4, P.PB_W + 4, P.PB_T + 4)
    parts = common_parts() + grip_box(inner, with_pi=False) + head_group_mini()
    box, lidp, pin = PP.pi_pole_box(pibox_x)
    z_top = PP.ebox_interior_top()
    parts.append(Part("pibox", "Boîtier Pi coulissant sur la perche (position = longueur de nappe)", box, COL["print3"],
                      explode=(0, 0, -100)))
    parts.append(Part("pibox_lid", "Couvercle boîtier Pi", lidp, COL["print4"], explode=(0, 0, -160)))
    parts.append(Part("pibox_caps", "Cavaliers du boîtier Pi (×2)", PP.clamp_caps_for_box(pibox_x, pin), COL["print2"], explode=(0, 0, 60)))
    pi = place(C.pi4(), rot=[((1, 0, 0), 180)], tr=(pibox_x - 45.5 + 2.5, 28.0, z_top - 3.0))
    parts.append(Part("pi", "Raspberry Pi 4 B (composants vers le bas)", pi, COL["pi"], mass=P.PI_MASS, kind="buy",
                      explode=(0, 0, -120)))
    hs = place(C.pi4_heatsink(), rot=[((1, 0, 0), 180)], tr=(pibox_x - 45.5 + 2.5, 28.0, z_top - 3.0))
    parts.append(Part("heatsink", "Dissipateur alu sur le SoC", hs, COL["heatsink"], mass=P.PI_HEATSINK_MASS,
                      kind="buy", explode=(0, 0, -130)))
    rib = C.ribbon(P.HEAD_X + 4 - (pibox_x + 49)).translate((pibox_x + 49, 0, -19.0))
    parts.append(Part("ribbon_mid", "Nappe CSI 30 cm sous le tube (gaine imprimée)", rib, COL["ribbon"], mass=4,
                      kind="buy", explode=(0, 0, 40)))
    return parts


# ----------------------------------------------------------------- variantes de tête (vue dédiée)
def head_variants():
    """Tête compacte vs tête évolutive (emplacements réservés LED / ventilateur 40 mm / IMU)."""
    parts = []
    # --- compacte (décalée en Y = +90)
    for p in head_group_mini():
        if p.key in ("yoke", "pin"):
            continue
        p.solid = p.solid.translate((-PP.PIVOT_X, 90, 0))
        p.key = "c_" + p.key
        p.group = "compact"
        p.explode = (p.explode[0], 0, 0)
        parts.append(Part(p.key, p.label, p.solid, p.color, mass=p.mass if p.kind == "buy" else None, group="compact",
                          explode=p.explode, kind=p.kind, fill=0.95))
    # --- évolutive (Y = -90) : boîte 24 (X) x 84 (Y) x 104 (Z) intérieure
    ix, iy, iz = 24.0, 84.0, 104.0
    x0 = PP.HEAD_BOX_X0 - PP.PIVOT_X + 2.0
    b = PP.box_shell(iz, iy, ix, wall=2.0).rotate((0, 0, 0), (0, 1, 0), 90).translate((x0, -90, 0))
    tongue = PP.head_tongue(PP.PIVOT_X + x0 - 0.5).translate((-PP.PIVOT_X, -90, 0))
    b = b.union(tongue)
    zcam = 24.0           # caméra + anneau LED en haut, ventilateur en bas
    cover = cq.Workplane("YZ").rect(iy + 4, iz + 4).extrude(2.0).translate((x0 + ix, -90, 0)).edges("|X").fillet(4.0)
    cover = cover.cut(PP.lens_window(x0 + ix - 1, -90 + PP.CAM_LENS_OFF_Y, zcam, depth=4.0))
    cover = cover.cut(cq.Workplane("YZ").circle(26.0).circle(19.0).extrude(4).translate((x0 + ix - 1, -90, zcam)))   # fenêtre anneau LED
    for i in range(5):   # grille ventilateur 40 mm
        cover = cover.cut(cq.Workplane("YZ").rect(34, 3).extrude(4).translate((x0 + ix - 1, -90, -32 + i * 6)))
    parts.append(Part("e_head", "Tête évolutive : boîtier (emplacements réservés)", b, COL["evo"], group="evo", explode=(110, 0, 0)))
    parts.append(Part("e_cover", "Façade évolutive : fenêtre caméra + anneau LED + grille ventilateur", cover, COL["print2"],
                      group="evo", explode=(190, 0, 0)))
    parts.append(Part("e_camera", "Camera v2.1", camera_at(x0 + ix, -90 + PP.CAM_LENS_OFF_Y, zcam), COL["cam"], mass=P.CAM_MASS, kind="buy",
                      group="evo", explode=(150, 0, 0)))
    ring = cq.Workplane("YZ").circle(25.0).circle(18.0).extrude(3.0).translate((x0 + ix - 4, -90, zcam))
    parts.append(Part("e_led", "Emplacement anneau LED Ø50 (vide au départ)", ring, COL["led"], mass=0, kind="future",
                      group="evo", explode=(150, 0, 0)))
    fan = cq.Workplane("YZ").rect(40, 40).extrude(10.0).translate((x0 + ix - 12, -90, -32))
    fan = fan.cut(cq.Workplane("YZ").circle(18.5).extrude(10.0).translate((x0 + ix - 12, -90, -32)))
    parts.append(Part("e_fan", "Emplacement ventilateur 40 × 40 × 10 (vide au départ)", fan, COL["fan"], mass=0, kind="future",
                      group="evo", explode=(150, 0, -30)))
    imu = cq.Workplane("XY").box(16, 21, 3).translate((x0 + 9, -90 - 28, zcam))
    parts.append(Part("e_imu", "Emplacement IMU 21 × 16 (MPU-6050, vide au départ)", imu, COL["imu"], mass=0, kind="future",
                      group="evo", explode=(80, 0, 40)))
    return parts


# ----------------------------------------------------------------- statistiques
def stats(parts, label):
    m_tot = sum(p.mass for p in parts)
    mx = sum(p.mass * p.cg[0] for p in parts) / m_tot
    mz = sum(p.mass * p.cg[2] for p in parts) / m_tot
    moment = sum(p.mass * GRAV * p.cg[0] for p in parts) / 1000.0           # N·m autour de la main
    m_front = sum(p.mass * GRAV * p.cg[0] for p in parts if p.cg[0] > 0) / 1000.0
    m_rear = -sum(p.mass * GRAV * p.cg[0] for p in parts if p.cg[0] <= 0) / 1000.0
    head_mass = sum(p.mass for p in parts if p.group == "head")
    beyond = sum(p.mass for p in parts if p.cg[0] > P.HEAD_X - 40)
    cuff_force = moment / (-P.CUFF_X / 1000.0)                               # N que l'avant-bras reprend dans le berceau
    printed = [(p.label, round(p.mass), [round(p.bbox[1] - p.bbox[0]), round(p.bbox[3] - p.bbox[2]), round(p.bbox[5] - p.bbox[4])])
               for p in parts if p.kind == "print"]
    print_mass = sum(p.mass for p in parts if p.kind == "print")
    tube_len_front = P.HEAD_X
    defl = C.tube_deflection(beyond, tube_len_front)
    return dict(label=label, mass_total=round(m_tot), cg_x=round(mx), cg_z=round(mz), moment_hand=round(moment, 2),
                moment_front=round(m_front, 2), moment_rear=round(m_rear, 2), head_mass=round(head_mass),
                mass_beyond_tube_end=round(beyond), cuff_force_N=round(cuff_force, 1), cuff_force_kgf=round(cuff_force / 9.81, 2),
                print_mass=round(print_mass), printed=printed, deflection_mm=round(defl, 1),
                fits_bed=all(max(b) <= P.PRINT_MAX for _, _, b in printed))


def export(concepts, heads):
    out = dict(params=dict(TUBE_OD=P.TUBE_OD, TUBE_WALL=P.TUBE_WALL, TUBE_LEN=P.TUBE_LEN, TUBE_REAR=P.TUBE_REAR,
                           HEAD_X=P.HEAD_X, CUFF_X=P.CUFF_X, PHONE_X=P.PHONE_X, BOX_GRIP_X=P.BOX_GRIP_X,
                           HINGE_X=P.HEAD_X + PP.PIN_X_OFF, GRIP_H=P.GRIP_H),
               concepts=[], heads=None)
    for cid, title, parts in concepts:
        st = stats(parts, title)
        print("[%s] %s : masse %d g, CG x=%d mm, moment main %.2f N·m, tête %d g, appui %.1f N" %
              (cid, title, st["mass_total"], st["cg_x"], st["moment_hand"], st["head_mass"], st["cuff_force_N"]))
        out["concepts"].append(dict(id=cid, title=title, stats=st,
                                    parts=[dict(key=p.key, label=p.label, color=p.color, group=p.group, kind=p.kind,
                                                mass=round(p.mass, 1), explode=p.explode, cg=[round(c) for c in p.cg],
                                                bbox=[round(b, 1) for b in p.bbox], mesh=p.mesh_b64()) for p in parts]))
    out["heads"] = [dict(key=p.key, label=p.label, color=p.color, group=p.group, kind=p.kind, mass=round(p.mass, 1),
                         explode=p.explode, bbox=[round(b, 1) for b in p.bbox], mesh=p.mesh_b64(0.15, 0.3)) for p in heads]
    path = os.path.join(OUT, "concepts.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f)
    print("écrit", path, round(os.path.getsize(path) / 1e6, 2), "Mo")
    return out


if __name__ == "__main__":
    concepts = [("A", "Concept A — « Tête active » : Pi 4 dans la tête, power bank à la poignée", concept_A()),
                ("B", "Concept B — « Tête légère » : Pi 4 + power bank à la poignée, nappe 1 m dans le tube", concept_B()),
                ("C", "Concept C — « Pi coulissant » : tête légère + boîtier Pi déplaçable sur la perche", concept_C())]
    heads = head_variants()
    export(concepts, heads)
