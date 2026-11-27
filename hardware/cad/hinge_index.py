# -*- coding: utf-8 -*-
"""Charnière de tête à GOUPILLE D'INDEXATION (Q7 option a, version détaillée).

Principe (vue de dessus, P = axe du pivot) :
  - fourche fixée au bout du tube : 2 oreilles (haut / bas, 5 mm) reliées par 2 colonnes de butée Ø5 à ±130°, r = 18 ;
  - boulon M5 vertical en P = axe de rotation ; écrou papillon dessous = supprime le jeu (serrage léger) ;
  - languette de la tête = disque r 15 + bras de 16 mm vers la tête, épaisseur 20 ;
  - 1 trou Ø4,3 dans les deux oreilles en P + (-10, 0) ; 3 trous dans le disque de la languette :
        (-10, 0) -> tête à 0° (balayage, caméra dans l'axe de la perche)
        (0, +10) -> tête à +90° (marche, caméra vers la gauche)
        (0, -10) -> tête à -90° (marche, caméra vers la droite)
  - goupille Ø4 × 40 à anneau, traversant oreille haute + languette + oreille basse = verrou positif ;
  - le bras de la languette vient buter contre les colonnes juste après ±90° : la tête ne peut pas faire un tour complet.
apply() remplace la charnière simplifiée de printed_parts.py (à appeler AVANT de construire les pièces)."""
import math
import cadquery as cq
import params as P
import printed_parts as PP

PIVOT_OFF = 22.0          # pivot à HEAD_X + 22
EAR_T = 5.0               # épaisseur des oreilles
GAP = 0.5                 # jeu languette / oreille
DISC_R = 15.0             # disque de la languette
EAR_FRONT_R = 16.0        # rayon de l'avant des oreilles
EAR_HALF_W = 21.0         # demi-largeur de la partie arrière des oreilles
POST_R, POST_D, POST_A = 18.0, 5.0, 130.0   # colonnes de butée
IDX_R, IDX_D = 10.0, 4.3                    # trous d'indexation
NECK_END = 5.0
HEAD_CLEAR = 25.0         # face arrière de la tête à P + 25 (dégagement de rotation, pare-chocs compris)
PIN_LEN = 34.0   # raccourcie : ne dépasse plus sous l'oreille basse (laisse passer le câble)
HEAD_IZ = 32.0            # hauteur intérieure de tête : +4 mm pour les fils Dupont au-dessus du connecteur 40 broches
PI_Y_HEAD = 23.0          # Pi décalé de 4 mm vers -Y : 12 mm libres côté USB-C pour l'adaptateur coudé
EYELET = (4.0, 17.0)      # œillet de la cordelette (relatif à HEAD_X), oreille haute


def pivot_x():
    return P.HEAD_X + PIVOT_OFF


def _z_ear(sz):
    t2 = PP.TONGUE_W / 2 + GAP
    return t2 if sz > 0 else -t2 - EAR_T


def index_holes_ear():
    """3 trous dans les oreilles, aux mêmes positions que ceux de la languette : dans chaque position (0°, ±90°),
    au moins 2 trous sont alignés -> 1 goupille = rotation possible ; goupille + boulon M4 = tête bloquée (plan B)."""
    return [(-IDX_R, 0.0), (0.0, IDX_R), (0.0, -IDX_R)]


def index_holes_tongue():
    return [(-IDX_R, 0.0), (0.0, IDX_R), (0.0, -IDX_R)]


def yoke():
    hx, px = P.HEAD_X, pivot_x()
    plug = cq.Workplane("YZ").circle(PP.R_TUBE - P.TUBE_WALL - P.CLEAR_TUBE).extrude(40).translate((hx - 40, 0, 0))
    plug = plug.cut(cq.Workplane("XY").center(hx - 25, 0).circle(2.2).extrude(40, both=True))          # vis M4 de fixation dans le tube
    neck = cq.Workplane("YZ").circle(PP.R_TUBE + 0.5).extrude(NECK_END).translate((hx, 0, 0))
    s = plug.union(neck)
    for sz in (-1, 1):
        rear = cq.Workplane("XY").box(px - hx - 0.7, 2 * EAR_HALF_W, EAR_T, centered=(False, True, False)).translate((hx + 0.7, 0, _z_ear(sz)))
        front = cq.Workplane("XY").center(px, 0).circle(EAR_FRONT_R).extrude(EAR_T).translate((0, 0, _z_ear(sz)))
        ear = rear.union(front)
        s = s.union(ear)
    for sa in (-1, 1):   # colonnes de butée (relient les 2 oreilles)
        a = math.radians(sa * POST_A)
        s = s.union(cq.Workplane("XY").center(px + POST_R * math.cos(a), POST_R * math.sin(a)).circle(POST_D / 2)
                    .extrude(PP.TONGUE_W + 2 * GAP + 0.2).translate((0, 0, -PP.TONGUE_W / 2 - GAP - 0.1)))
    s = s.cut(cq.Workplane("XY").center(px, 0).circle(2.7).extrude(60, both=True))                    # boulon M5
    s = s.cut(cq.Workplane("XY").center(hx + EYELET[0], EYELET[1]).circle(1.5).extrude(EAR_T + 2)
              .translate((0, 0, _z_ear(1) - 1)))                                                    # œillet cordelette
    for (dx, dy) in index_holes_ear():
        s = s.cut(cq.Workplane("XY").center(px + dx, dy).circle(IDX_D / 2).extrude(60, both=True))  # goupille
    return s


def head_tongue(x_end):
    px = pivot_x()
    t = cq.Workplane("XY").box(x_end - px, 16.0, PP.TONGUE_W).translate(((x_end + px) / 2, 0, 0))
    t = t.union(cq.Workplane("XY").center(px, 0).circle(DISC_R).extrude(PP.TONGUE_W / 2, both=True))
    t = t.cut(cq.Workplane("XY").center(px, 0).circle(2.8).extrude(40, both=True))
    for (dx, dy) in index_holes_tongue():
        t = t.cut(cq.Workplane("XY").center(px + dx, dy).circle(IDX_D / 2).extrude(40, both=True))
    return t


def bolt():
    px = pivot_x()
    zt = PP.TONGUE_W / 2 + GAP + EAR_T
    b = cq.Workplane("XY").center(px, 0).circle(2.4).extrude(2 * zt + 6).translate((0, 0, -zt - 6))
    head = cq.Workplane("XY").center(px, 0).polygon(6, 9.2).extrude(3.5).translate((0, 0, zt))
    washer = cq.Workplane("XY").center(px, 0).circle(5.0).circle(2.7).extrude(1.0).translate((0, 0, -zt - 1.0))
    return b.union(head).union(washer)


def wing_nut():
    """Écrou frein (nylstop) M5 : serré une fois à la clé, supprime le jeu sans gêner les trous d'indexation."""
    px = pivot_x()
    zb = -(PP.TONGUE_W / 2 + GAP + EAR_T) - 1.0
    hexn = cq.Workplane("XY").center(px, 0).polygon(6, 9.2).extrude(4.0).translate((0, 0, zb - 4.0))
    ny = cq.Workplane("XY").center(px, 0).circle(3.9).extrude(1.5).translate((0, 0, zb - 5.5))
    return hexn.union(ny).cut(cq.Workplane("XY").center(px, 0).circle(2.4).extrude(20).translate((0, 0, zb - 10)))


def lock_bolt(hole=(0.0, -IDX_R)):
    """PLAN B : boulon M4 x 40 + écrou dans un 2e trou aligné -> tête bloquée par 2 axes."""
    px = pivot_x()
    dx, dy = hole
    zt = PP.TONGUE_W / 2 + GAP + EAR_T
    b = cq.Workplane("XY").center(px + dx, dy).circle(1.95).extrude(2 * zt + 6).translate((0, 0, -zt - 5))
    head = cq.Workplane("XY").center(px + dx, dy).polygon(6, 7.5).extrude(2.8).translate((0, 0, zt))
    nut = cq.Workplane("XY").center(px + dx, dy).polygon(6, 7.9).extrude(3.2).translate((0, 0, -zt - 3.2))
    return b.union(head).union(nut)


def aligned_holes(deg):
    """Trous des oreilles alignés avec un trou de la languette quand la tête est tournée de `deg`."""
    a = math.radians(deg)
    rot = [(x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)) for x, y in index_holes_tongue()]
    return [e for e in index_holes_ear() if any(abs(e[0] - r[0]) < 0.01 and abs(e[1] - r[1]) < 0.01 for r in rot)]


# ---------------------------------------------------------------- languette SÉPARÉE + logement à l'arrière de la tête
SOCK_D, SOCK_IN, SOCK_T = 8.0, 8.2, 4.0      # profondeur du logement, demi-largeur intérieure, épaisseur des joues


def head_a_sep():
    """Boîtier de tête SANS languette : logement à 2 joues à l'arrière (vis M3 traversante), passage câble décalé sur le flanc."""
    ix, iy, iz = PP.HEAD_A_INNER
    x0, zf = PP.head_a_x0(), PP.head_a_floor_z()
    b = PP.box_shell(ix, iy, iz).translate((x0 + P.WALL + ix / 2, 0, zf))
    xf, zc = PP.head_a_front_inner_x(), PP.head_a_cam_z()
    b = b.cut(PP.lens_window(xf - 1, PP.CAM_LENS_OFF_Y, zc))
    for i in range(6):
        for sy in (-1, 1):
            b = b.cut(cq.Workplane("XY").box(6, 8, 10).translate((x0 + 22 + i * 11, sy * (iy / 2 + P.WALL / 2), zf + 7)))
    ex, ey = entry_xy()
    b = b.cut(cq.Workplane("XY").center(ex, ey).slot2D(ENTRY_W, ENTRY_H, 0).extrude(P.WALL + 4)
              .translate((0, 0, zf - P.WALL - 2)))            # fente d'entrée DANS LE FOND, côté arrière : prise USB-C + 4 fils
    for sy in (-1, 1):
        cheek = (cq.Workplane("XY").box(SOCK_D + 0.5, SOCK_T, PP.TONGUE_W, centered=(False, False, True))
                 .translate((x0 - SOCK_D, SOCK_IN if sy > 0 else -SOCK_IN - SOCK_T, 0)))
        b = b.union(cheek)
    b = b.cut(cq.Workplane("XZ").center(x0 - SOCK_D / 2, 0).circle(1.65).extrude(40, both=True))
    return b


ENTRY_W, ENTRY_H = 14.0, 8.5      # fente d'entrée des câbles (passe une prise USB-C droite)


def cable_y():
    return PP.HEAD_A_INNER[1] / 2 - 7.5


ENTRY_DX = 14.0                   # centre de la fente du fond : à 14 mm de la face arrière de la tête


def entry_xy():
    return PP.head_a_x0() + ENTRY_DX, cable_y()


# ---------------------------------------------------------------- sortie des câbles à l'avant du tube
SLOT_X0, SLOT_X1, SLOT_W = 62.0, 40.0, 8.5   # fente sous le tube de HEAD_X-62 à HEAD_X-40, largeur 8,5 (à usiner)
COLLAR_L = 34.0


def slot_center_x():
    return P.HEAD_X - (SLOT_X0 + SLOT_X1) / 2


def tube_machining():
    """Usinages du tube (à faire à la perceuse / lime) : fente de sortie sous l'avant + trou Ø6 sous la poignée."""
    hx = P.HEAD_X
    slot = (cq.Workplane("XY").center(slot_center_x(), 0).slot2D(SLOT_X0 - SLOT_X1, SLOT_W, 0)
            .extrude(PP.R_TUBE).translate((0, 0, -PP.R_TUBE - 1)))
    return slot


def cable_collar():
    """Collier passe-câble imprimé autour de la fente : bords arrondis (pas de frottement sur l'alu), oreilles M4 en haut,
    pontet sous la sortie pour un collier rilsan."""
    xc = slot_center_x()
    c = PP.collar(xc, COLLAR_L, with_ears=True, ear_dir=1)
    c = c.cut(cq.Workplane("XY").center(xc, 0).slot2D(SLOT_X0 - SLOT_X1 + 6, SLOT_W + 5, 0).extrude(20)
              .translate((0, 0, -PP.R_COLLAR - 2)))
    bridge = (cq.Workplane("XY").box(6.0, 2 * PP.R_COLLAR - 4, 3.0).translate((xc + COLLAR_L / 2 - 4, 0, -PP.R_COLLAR - 6.5)))
    for sy in (-1, 1):
        bridge = bridge.union(cq.Workplane("XY").box(6.0, 3.0, PP.R_COLLAR + 6.5 - 8.0, centered=(True, True, False))
                              .translate((xc + COLLAR_L / 2 - 4, sy * (PP.R_COLLAR - 3.5), -PP.R_COLLAR - 6.5)))
    return c.union(bridge)


def tongue_sep():
    """Languette imprimée À PART (à plat, sans support) : disque Ø30 + bras, emboîtée entre les joues, 1 vis M3."""
    x0 = PP.head_a_x0()
    t = head_tongue(x0 - 0.3)
    return t.cut(cq.Workplane("XZ").center(x0 - SOCK_D / 2, 0).circle(1.65).extrude(40, both=True))


def tongue_screw():
    x0 = PP.head_a_x0()
    yo = SOCK_IN + SOCK_T
    b = cq.Workplane("XZ").center(x0 - SOCK_D / 2, 0).circle(1.45).extrude(yo + 2.5, both=True)
    head = cq.Workplane("XZ").center(x0 - SOCK_D / 2, 0).circle(2.75).extrude(3.0).translate((0, yo + 3.0, 0))
    nut = cq.Workplane("XZ").center(x0 - SOCK_D / 2, 0).polygon(6, 6.3).extrude(2.4).translate((0, -yo, 0))
    return b.union(head).union(nut)


def index_pin():
    px = pivot_x()
    dx, dy = index_holes_ear()[0]
    zt = PP.TONGUE_W / 2 + GAP + EAR_T
    shaft = cq.Workplane("XY").center(px + dx, dy).circle(1.95).extrude(PIN_LEN).translate((0, 0, zt + 1.5 - PIN_LEN))
    collar = cq.Workplane("XY").center(px + dx, dy).circle(3.2).extrude(1.5).translate((0, 0, zt))
    ring = (cq.Workplane("XZ").center(px + dx, zt + 9.0).circle(6.5).circle(5.0).extrude(0.9, both=True)
            .translate((0, dy, 0)))
    return shaft.union(collar).union(ring)


def lanyard():
    """Cordelette (simplifiée) entre l'anneau de la goupille et l'œillet Ø3 de l'oreille haute."""
    px = pivot_x()
    dx, dy = index_holes_ear()[0]
    zt = PP.TONGUE_W / 2 + GAP + EAR_T
    ex, ey = EYELET
    p0 = cq.Vector(px + dx, dy + 0.0, zt + 15.0)
    p1 = cq.Vector(P.HEAD_X + ex, ey, zt + 0.5)
    mid = cq.Vector((p0.x + p1.x) / 2 - 3, (p0.y + p1.y) / 2 + 3, zt + 12)
    return _tube_between([p0, mid, p1], 0.8)


def _tube_between(pts, r):
    s = None
    for a, b in zip(pts[:-1], pts[1:]):
        d = b - a
        L = d.Length
        cyl = cq.Solid.makeCylinder(r, L, a, d.normalized())
        s = cq.Workplane("XY").add(cyl) if s is None else s.union(cq.Workplane("XY").add(cyl))
    return s


def apply():
    """Remplace la charnière simplifiée dans printed_parts (pivot, fourche, languette, boulon)."""
    PP.PIN_X_OFF = PIVOT_OFF
    PP.PIVOT_X = pivot_x()
    PP.HEAD_BOX_X0 = pivot_x() + HEAD_CLEAR
    PP.yoke = yoke
    PP.head_tongue = head_tongue
    PP.hinge_pin = lambda: bolt().union(wing_nut())
    PP.head_a = head_a_sep
    PP.PI_Y_HEAD = PI_Y_HEAD
    if PP.HEAD_A_INNER[2] < HEAD_IZ:
        PP.HEAD_A_INNER = (PP.HEAD_A_INNER[0], PP.HEAD_A_INNER[1], HEAD_IZ)


# ---------------------------------------------------------------- bras guide-câble (prolonge le collier jusque sous l'axe)
RING_RI, RING_RO, RING_L = 4.5, 7.0, 8.0     # anneau vertical : faisceau sous gaine Ø7
RING_C_OPEN = 5.0                            # ouverture du C
GUIDE_FZ = -44.5                             # centre de l'anneau (calculé par etude_cablage.py)
ARM_Y, ARM_T, ARM_H = -8.0, 5.0, 7.0         # barre latérale (côté -Y), section 5 × 7


def _bar(a, b, t, h):
    """Barre rectangulaire t (Y) × h (perpendiculaire) de a à b dans un plan Y = cte."""
    dx, dz = b[0] - a[0], b[2] - a[2]
    ln = math.hypot(dx, dz)
    ang = math.degrees(math.atan2(dz, dx))
    return (cq.Workplane("XY").box(ln + h, t, h).rotate((0, 0, 0), (0, 1, 0), -ang)
            .translate(((a[0] + b[0]) / 2, a[1], (a[2] + b[2]) / 2)))


def cable_guide(fz, u=(0.0, 0.0, 1.0)):
    """Collier passe-câble + bras + anneau vertical centré SOUS l'axe de rotation (x = pivot, z = fz).
    Une seule pièce imprimée : rien à percer dans la fourche."""
    px = pivot_x()
    xc = slot_center_x()
    a = (xc + 6.0, ARM_Y, -PP.R_COLLAR + 1.0)
    b = (px, ARM_Y, fz)
    arm = _bar(a, b, ARM_T, ARM_H)
    v = cq.Vector(*u).normalized()
    c = cq.Vector(px, 0, fz)
    ring = cq.Workplane("XY").add(cq.Solid.makeCylinder(RING_RO, RING_L, c - v * (RING_L / 2), v))
    hole = cq.Workplane("XY").add(cq.Solid.makeCylinder(RING_RI, RING_L + 4, c - v * (RING_L / 2 + 2), v))
    # 2 fentes rilsan dans la barre (le segment fixe y est attaché)
    g = cable_collar().union(arm).union(ring).cut(hole)
    # anneau OUVERT en C (fente 5 mm côté +Y) : on y clipse le faisceau par le côté (les prises ne passent pas dans Ø9)
    g = g.cut(cq.Workplane("XY").add(cq.Solid.makeBox(RING_C_OPEN, RING_RO + 2, RING_L + 4,
                                                      cq.Vector(px - RING_C_OPEN / 2, 0, fz - RING_L / 2 - 2))))
    for t in (0.35, 0.7):
        x, z = a[0] + t * (b[0] - a[0]), a[2] + t * (b[2] - a[2])
        g = g.cut(cq.Workplane("XY").box(3.0, ARM_T + 2, 1.6).translate((x, ARM_Y, z)))
    return g
