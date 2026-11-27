# -*- coding: utf-8 -*-
"""Pièces IMPRIMÉES (simplifiées pour le temps 1 : volumes justes, détails de fixation schématiques).
Toutes les fonctions renvoient un solide CadQuery déjà PLACÉ dans le repère global de la canne."""
import cadquery as cq
import params as P

R_TUBE = P.TUBE_OD / 2
R_BORE = R_TUBE + P.CLEAR_TUBE          # alésage des colliers
COLLAR_T = 4.0                          # épaisseur radiale des colliers
R_COLLAR = R_BORE + COLLAR_T
TONGUE_W = 20.0                         # épaisseur (selon Z) de la languette de la tête dans la fourche
PIN_X_OFF = 15.0                        # axe de charnière : HEAD_X + PIN_X_OFF
PIVOT_X = P.HEAD_X + PIN_X_OFF
EAR_X0, EAR_X1 = P.HEAD_X + 6.5, P.HEAD_X + 22.0     # emprise des oreilles de la fourche
HEAD_BOX_X0 = PIVOT_X + 16.0            # début des boîtiers de tête (dégagement de rotation 90°)
PHONE_STEM_H = 40.0
CAM_LENS_OFF_Y = P.CAM_LENS_UV[0] - P.CAM_W / 2   # décalage de l'objectif (vers +Y) pour centrer le PCB en portrait : +2,47 mm


def box_shell(ix, iy, iz, wall=P.WALL):
    """Boîte à parois, dimensions INTÉRIEURES ix,iy,iz, centrée en X,Y, intérieur de z=0 à z=iz, ouverte en haut.
    Fond de z=-wall à 0."""
    ox, oy, oz = ix + 2 * wall, iy + 2 * wall, iz + wall
    outer = cq.Workplane("XY").box(ox, oy, oz, centered=(True, True, False)).translate((0, 0, -wall))
    outer = outer.edges("|Z").fillet(min(4.0, wall + 1.5))
    inner = cq.Workplane("XY").box(ix, iy, iz + wall, centered=(True, True, False))
    return outer.cut(inner)


def lid(ix, iy, wall=P.WALL, t=None):
    """Couvercle plat (z de 0 à t) avec lèvre de centrage (z de -2 à 0), pour une box_shell(ix, iy)."""
    t = t or wall
    ox, oy = ix + 2 * wall, iy + 2 * wall
    l = cq.Workplane("XY").box(ox, oy, t, centered=(True, True, False)).edges("|Z").fillet(min(4.0, wall + 1.5))
    lip = cq.Workplane("XY").box(ix - 0.6, iy - 0.6, 2.0, centered=(True, True, False)).translate((0, 0, -2.0))
    lip = lip.cut(cq.Workplane("XY").box(ix - 0.6 - 3.2, iy - 0.6 - 3.2, 2.0, centered=(True, True, False)).translate((0, 0, -2.0)))
    return l.union(lip)


def collar(x, length, with_ears=True, ear_dir=-1):
    """Collier fendu autour du tube, centré en x. Oreilles de serrage (2 x M4) côté ear_dir (±Z)."""
    c = cq.Workplane("YZ").circle(R_COLLAR).circle(R_BORE).extrude(length).translate((x - length / 2, 0, 0))
    if with_ears:
        ear = (cq.Workplane("XY").box(length, 2 * R_COLLAR + 6, 9.0)
               .translate((x, 0, ear_dir * (R_COLLAR - 1.0))))
        ear = ear.cut(cq.Workplane("YZ").circle(R_BORE).extrude(length + 2).translate((x - length / 2 - 1, 0, 0)))
        for sy in (-1, 1):
            ear = ear.cut(cq.Workplane("XY").center(x, sy * (R_COLLAR + 0.5)).circle(2.2).extrude(60, both=True))
        c = c.union(ear)
    return c


def cuff():
    """Appui-avant-bras : berceau en U (R int 46) posé sur un collier, centré en CUFF_X, fentes pour sangle velcro."""
    zc = R_TUBE + COLLAR_T + 3.0 + P.CUFF_R          # le bas de l'anneau (zc - R - 3) repose sur le collier
    ring = (cq.Workplane("YZ").circle(P.CUFF_R + 3.0).circle(P.CUFF_R).extrude(P.CUFF_LEN)
            .translate((P.CUFF_X - P.CUFF_LEN / 2, 0, zc)))
    keep = (cq.Workplane("XY").box(P.CUFF_LEN + 2, 2 * P.CUFF_R + 8, P.CUFF_R + 3 + 22, centered=(True, True, False))
            .translate((P.CUFF_X, 0, zc - P.CUFF_R - 4)))
    ring = ring.intersect(keep)
    base = (cq.Workplane("XY").box(50, 30, zc - P.CUFF_R + 2 - R_TUBE - 2.0, centered=(True, True, False))
            .translate((P.CUFF_X, 0, R_TUBE + 2.0)))
    s = ring.union(base).union(collar(P.CUFF_X, 50, ear_dir=-1))
    for sx in (-1, 1):
        s = s.cut(cq.Workplane("XY").box(22, 2 * P.CUFF_R + 12, 4).translate((P.CUFF_X + sx * 28, 0, zc + 10)))
    return s


POD_X, POD_Y = -20.0, 10.0
POD_Z0 = R_COLLAR + 3.0
POD_H = 14.0


def grip():
    """Poignée pistolet sous le tube (inclinée vers l'arrière), collier, et logement du bouton sous le pouce."""
    h = cq.Workplane("XY").rect(P.GRIP_D, P.GRIP_W).extrude(-P.GRIP_H).edges("|Z").fillet(9.0)
    h = h.faces("<Z").edges().fillet(6.0)
    h = h.rotate((0, 0, 0), (0, 1, 0), P.GRIP_RAKE_DEG).translate((-4.0, 0, -R_TUBE - 6.0))
    s = h.union(collar(0.0, 62.0, ear_dir=1))
    pod = cq.Workplane("XY").box(22, 18, POD_H, centered=(True, True, False)).edges("|Z").fillet(4.0)
    pod = pod.translate((POD_X, POD_Y, POD_Z0))
    s = s.union(pod)
    # poche pour la plaque à trous + corps du bouton, puis fenêtre carrée pour le capuchon (découpées après union)
    s = s.cut(cq.Workplane("XY").box(P.PERF_BOARD[0] + 0.6, P.PERF_BOARD[1] + 0.6, 9.5, centered=(True, True, False))
              .translate((POD_X, POD_Y, POD_Z0 - 0.5)))
    s = s.cut(cq.Workplane("XY").center(POD_X, POD_Y).rect(P.BTN_CAP + 0.6, P.BTN_CAP + 0.6)
              .extrude(30).translate((0, 0, POD_Z0 + 9.0)))
    s = s.cut(cq.Workplane("XY").box(6, 3, 6, centered=(True, True, False)).translate((POD_X, POD_Y - 9, POD_Z0)))  # sortie des 2 fils
    return s


def button_pose():
    """(x, y, z) de la base du corps du bouton dans la poignée (axe du plongeur vertical)."""
    return (POD_X, POD_Y, POD_Z0 + P.PERF_BOARD[2] + 3.5)


def phone_mount(x=None):
    """Support téléphone réglable (version imprimée) : collier + tige + plateau incliné + 4 griffes.
    Téléphone en PORTRAIT (longueur selon Y, largeur selon X), écran incliné vers l'opérateur."""
    x = P.PHONE_X if x is None else x
    c = collar(x, 30.0, ear_dir=-1)
    stem = cq.Workplane("XY").circle(7.0).extrude(PHONE_STEM_H).translate((x, 0, R_TUBE))
    plate = cq.Workplane("XY").box(P.PHONE_W_MAX + 2, P.PHONE_L * 0.62, 3.0, centered=(True, True, False))
    for sx in (-1, 1):
        for sy in (-1, 1):
            plate = plate.union(cq.Workplane("XY").box(6, 26, 14, centered=(True, True, False))
                                .translate((sx * (P.PHONE_W / 2 + 3.3), sy * 30, 3.0)))
    plate = plate.rotate((0, 0, 0), (0, 1, 0), -P.PHONE_TILT_DEG).translate((x, 0, R_TUBE + PHONE_STEM_H))
    return c.union(stem).union(plate)


def phone_pose(x=None):
    """(x, y, z) du centre de la face inférieure du plateau et inclinaison (deg) autour de Y."""
    x = P.PHONE_X if x is None else x
    return (x, 0, R_TUBE + PHONE_STEM_H, -P.PHONE_TILT_DEG)


def ebox(x, inner, z_top=None):
    """Boîtier électronique suspendu sous le tube, centré en x. inner=(ix,iy,iz). Face supérieure à z_top,
    intérieur de z_top-WALL-iz à z_top-WALL, couvercle en dessous."""
    ix, iy, iz = inner
    z_top = -R_TUBE - 1.0 if z_top is None else z_top
    b = box_shell(ix, iy, iz).rotate((0, 0, 0), (1, 0, 0), 180).translate((x, 0, z_top - P.WALL))
    for sx in (-1, 1):
        b = b.union(saddle(x + sx * (ix / 2 - 10), 16, z_top))
    return b


def saddle(x, length, z_base):
    """Selle sous le tube (demi-collier inférieur solidaire d'un boîtier) : de z_base à l'axe du tube, 2 trous M4 verticaux."""
    s = cq.Workplane("XY").box(length, 2 * R_COLLAR + 6, 0 - z_base, centered=(True, True, False)).translate((x, 0, z_base))
    s = s.cut(cq.Workplane("YZ").circle(R_BORE).extrude(length + 2).translate((x - length / 2 - 1, 0, 0)))
    for sy in (-1, 1):
        s = s.cut(cq.Workplane("XY").center(x, sy * (R_COLLAR + 0.5)).circle(2.2).extrude(60, both=True))
    return s


def clamp_cap(x, length):
    """Cavalier : demi-collier supérieur + oreilles, 2 vis M4 vers la selle."""
    c = cq.Workplane("YZ").circle(R_COLLAR).circle(R_BORE).extrude(length).translate((x - length / 2, 0, 0))
    ear = cq.Workplane("XY").box(length, 2 * R_COLLAR + 6, 8.0, centered=(True, True, False)).translate((x, 0, 0))
    ear = ear.cut(cq.Workplane("YZ").circle(R_BORE).extrude(length + 2).translate((x - length / 2 - 1, 0, 0)))
    c = c.union(ear).intersect(cq.Workplane("XY").box(length + 2, 60, 40, centered=(True, True, False)).translate((x, 0, 0)))
    for sy in (-1, 1):
        c = c.cut(cq.Workplane("XY").center(x, sy * (R_COLLAR + 0.5)).circle(2.2).extrude(60, both=True))
    return c


def clamp_caps_for_box(x, inner):
    ix = inner[0]
    return clamp_cap(x - ix / 2 + 10, 16).union(clamp_cap(x + ix / 2 - 10, 16))


def ebox_interior_top(z_top=None):
    z_top = -R_TUBE - 1.0 if z_top is None else z_top
    return z_top - P.WALL


def ebox_lid(x, inner, z_top=None):
    ix, iy, iz = inner
    z_top = -R_TUBE - 1.0 if z_top is None else z_top
    return lid(ix, iy).rotate((0, 0, 0), (1, 0, 0), 180).translate((x, 0, z_top - P.WALL - iz))


def yoke():
    """Bouchon de tube + fourche de charnière (axe vertical, boulon M5) à l'extrémité avant du tube."""
    hx = P.HEAD_X
    plug = cq.Workplane("YZ").circle(R_TUBE - P.TUBE_WALL - P.CLEAR_TUBE).extrude(40).translate((hx - 40, 0, 0))
    plug = plug.cut(cq.Workplane("YZ").rect(P.CAM_RIBBON_W + 2, 6).extrude(50).translate((hx - 41, 0, 0)))
    plug = plug.cut(cq.Workplane("XY").center(hx - 25, 0).circle(2.2).extrude(40, both=True))
    neck = cq.Workplane("YZ").circle(R_TUBE + 0.5).extrude(EAR_X0 - hx).translate((hx, 0, 0))
    neck = neck.cut(cq.Workplane("YZ").rect(P.CAM_RIBBON_W + 2, 6).extrude(50).translate((hx - 1, 0, 0)))
    fork = cq.Workplane("XY")
    for sz in (-1, 1):
        z0 = TONGUE_W / 2 + 0.5 if sz > 0 else -TONGUE_W / 2 - 0.5 - 5.0
        fork = fork.union(cq.Workplane("XY").box(EAR_X1 - EAR_X0 + 4, TONGUE_W + 10, 5.0, centered=(True, True, False))
                          .translate(((EAR_X0 + EAR_X1) / 2 - 2, 0, z0)))
    fork = fork.edges("|Z").fillet(4.0)
    s = plug.union(neck).union(fork)
    s = s.cut(cq.Workplane("XY").center(PIVOT_X, 0).circle(2.6).extrude(40, both=True))
    return s


def hinge_pin():
    """Boulon M5 x 45 + écrou papillon : axe de la charnière (serrage = blocage de l'orientation)."""
    hx = PIVOT_X
    bolt = cq.Workplane("XY").center(hx, 0).circle(2.4).extrude(TONGUE_W + 14).translate((0, 0, -TONGUE_W / 2 - 7))
    head = cq.Workplane("XY").center(hx, 0).circle(5.0).extrude(4).translate((0, 0, TONGUE_W / 2 + 7))
    wing = cq.Workplane("XY").center(hx, 0).rect(22, 5).extrude(5).translate((0, 0, -TONGUE_W / 2 - 12))
    return bolt.union(head).union(wing)


def head_tongue(x_end):
    """Languette (épaisseur TONGUE_W selon Z, 16 mm de large) du pivot jusqu'à x_end (doit mordre dans la paroi)."""
    t = cq.Workplane("XY").box(x_end - PIVOT_X, 16.0, TONGUE_W).translate(((x_end + PIVOT_X) / 2, 0, 0))
    t = t.union(cq.Workplane("XY").center(PIVOT_X, 0).circle(8.0).extrude(TONGUE_W / 2, both=True))
    t = t.cut(cq.Workplane("XY").center(PIVOT_X, 0).circle(2.8).extrude(40, both=True))
    return t


def lens_window(wp_face_x, yc, zc, depth=12.0):
    """Fenêtre carrée pour le boîtier objectif 8,5 mm (+ jeu) et 4 trous M2 de la caméra (portrait)."""
    cuts = cq.Workplane("YZ").center(yc, zc).rect(P.CAM_LENS_SQ + 1.0, P.CAM_LENS_SQ + 1.0).extrude(depth).translate((wp_face_x, 0, 0))
    u0, v0 = P.CAM_LENS_UV
    for (u, v) in P.CAM_HOLES:
        cuts = cuts.union(cq.Workplane("YZ").center(yc + (u - u0), zc + (v - v0)).circle(1.0).extrude(depth).translate((wp_face_x, 0, 0)))
    return cuts


# ---------------------------------------------------------------- Têtes
HEAD_A_INNER = (P.PI_L + 11.0, P.PI_W + 6.0, 28.0)      # Pi à plat + boucle de nappe ; 28 = caméra 25 en portrait + jeu
HEAD_MINI_INNER = (12.0, P.CAM_W + 2 * P.CLEAR_FIT + 2, P.CAM_H + 2 * P.CLEAR_FIT + 2)   # (X profondeur, Y, Z)


def head_a_x0():
    """x de la face arrière extérieure du boîtier A."""
    return HEAD_BOX_X0


def head_a_floor_z():
    return -HEAD_A_INNER[2] / 2 - 2.0


def head_a_front_inner_x():
    return head_a_x0() + P.WALL + HEAD_A_INNER[0]


def head_a_cam_z():
    return head_a_floor_z() + 13.0


def head_a():
    """Tête 'tout-en-un' : boîtier du Pi 4, caméra sur la face avant (portrait), fentes d'aération, couvercle dessus."""
    ix, iy, iz = HEAD_A_INNER
    x0 = head_a_x0()
    zf = head_a_floor_z()
    b = box_shell(ix, iy, iz).translate((x0 + P.WALL + ix / 2, 0, zf))
    xf = head_a_front_inner_x()
    zc = head_a_cam_z()
    b = b.cut(lens_window(xf - 1, CAM_LENS_OFF_Y, zc))
    for i in range(6):
        for sy in (-1, 1):
            b = b.cut(cq.Workplane("XY").box(6, 8, 10).translate((x0 + 22 + i * 11, sy * (iy / 2 + P.WALL / 2), zf + 7)))
    b = b.cut(cq.Workplane("YZ").circle(3.5).extrude(10).translate((x0 - 1, 0, zf + 10)))   # passage câble USB-C
    return b.union(head_tongue(x0 + P.WALL - 0.3))


def head_a_lid():
    ix, iy, iz = HEAD_A_INNER
    return lid(ix, iy).translate((head_a_x0() + P.WALL + ix / 2, 0, head_a_floor_z() + iz))


def head_mini_x0():
    """x du début de l'intérieur (la paroi arrière occupe x0-2 .. x0)."""
    return HEAD_BOX_X0 + 2.0


def head_mini():
    """Tête légère : boîtier caméra seule, objectif vers +X, nappe sortant par le côté +Y vers l'arrière."""
    ix, iy, iz = HEAD_MINI_INNER
    x0 = head_mini_x0()
    b = box_shell(iz, iy, ix, wall=2.0)                      # profondeur selon Z local, ouverte en +Z
    b = b.rotate((0, 0, 0), (0, 1, 0), 90)                   # +Z local -> +X : ouverture vers l'avant
    b = b.translate((x0, 0, 0))                              # intérieur de x0 à x0+ix, centré en Y/Z
    b = b.cut(cq.Workplane("XZ").center(x0 + 5, 0).rect(6, P.CAM_RIBBON_W + 1.5).extrude(-(iy / 2 + 3)))   # fente nappe côté +Y
    return b.union(head_tongue(x0 - 0.5))


def head_mini_cover():
    """Façade avant de la tête légère : fenêtre objectif + 4 trous M2 ; vissée sur la boîte."""
    ix, iy, iz = HEAD_MINI_INNER
    x0 = head_mini_x0()
    c = cq.Workplane("YZ").rect(iy + 4, iz + 4).extrude(2.0).translate((x0 + ix, 0, 0)).edges("|X").fillet(3.0)
    c = c.cut(lens_window(x0 + ix - 1, CAM_LENS_OFF_Y, 0.0, depth=4.0))
    return c


def pi_pole_box(x):
    """Boîtier Pi 'coulissant' sur la perche (concept C) : boîte sous le tube avec colliers."""
    inner = (P.PI_L + 6.0, P.PI_W + 6.0, P.PI_H_TOTAL + 4.0)
    return ebox(x, inner), ebox_lid(x, inner), inner
