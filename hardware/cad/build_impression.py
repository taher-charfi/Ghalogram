# -*- coding: utf-8 -*-
"""Printed parts of the Ghalogram wand: each part alone, oriented for printing -> impression/stl/NN_name.stl
Usage (from hardware/):  python cad/build_impression.py"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, HERE)
import cadquery as cq
import params as P
import build_cablage as BC
import build_concepts as B
import hinge_index as HI

OUT_STL = os.path.join(ROOT, "impression", "stl")
BED = (305.0, 305.0, 300.0)          # Raise3D Pro2 (une buse)
BED_SAFE = 280.0
PLA_DENS = 1.24e-3                   # g/mm³

# fiche par pièce : nom, rôle, nombre, matière, remplissage, parois, dépend de
INFO = {
    "head_a": ("Boîtier de tête", "Contient le Pi 4, la caméra, le ventilateur, la place du radar. Fente d'entrée des câbles dans le fond.",
               "PLA (ou PETG)", "25 %", 3, []),
    "head_a_lid": ("Couvercle de tête", "Ferme la tête, porte le ventilateur (4 vis M3), grille d'air.", "PLA (ou PETG)", "25 %", 3, []),
    "tongue": ("Languette de charnière", "Relie la tête à la fourche : disque Ø30 avec le trou M5 et les 3 trous d'indexage (0°, ±90°).",
               "PLA (ou PETG)", "60 %", 4, []),
    "trap": ("Trappe radar", "Ferme l'emplacement du futur radar XM125 (2 vis M2).", "PLA", "20 %", 2, []),
    "bumpers": ("Pare-chocs de coin", "Protègent les 4 coins de la tête contre les branches.", "TPU de préférence, sinon PLA/PETG", "20 %", 2, []),
    "yoke": ("Bouchon + fourche", "S'enfonce dans le bout du tube, porte les 2 oreilles de la charnière (boulon M5, goupille, boulon de blocage).",
             "PLA (ou PETG)", "60 %", 4, ["Ø intérieur du tube (Ø ext. et épaisseur)"]),
    "collar_c": ("Guide-câble", "Collier autour de la fente avant du tube + bras + anneau en C sous l'axe de la charnière.",
                 "PLA (ou PETG)", "40 %", 4, ["Ø extérieur du tube"]),
    "grip": ("Poignée", "Poignée au-dessus du tube : bouton sous le pouce, LED d'état, canal des 4 fils.", "PLA (ou PETG)", "40 %", 4,
             ["Ø extérieur du tube", "hauteur du capuchon du bouton"]),
    "cuff": ("Appui-avant-bras", "Berceau sous l'avant-bras + passants de sangle.", "PLA (ou PETG)", "30 %", 3, ["Ø extérieur du tube"]),
    "ebox": ("Boîtier power bank", "Sous le tube derrière la main ; fenêtre arrière pour la prise USB-A et la recharge.", "PLA (ou PETG)", "25 %", 3,
             ["Ø extérieur du tube"]),
    "ebox_lid": ("Couvercle power bank", "Ferme le boîtier (4 vis M3).", "PLA (ou PETG)", "25 %", 3, []),
    "caps": ("Cavalier de serrage", "Serre le boîtier power bank sur le tube (2 vis M4 chacun).", "PLA (ou PETG)", "50 %", 4, ["Ø extérieur du tube"]),
}
ORDER = ["yoke", "tongue", "collar_c", "head_a", "head_a_lid", "trap", "bumpers", "grip", "cuff", "ebox", "ebox_lid", "caps"]
# orientations imposées (choisies à la main après comparaison des 6 possibles) :
#   fourche couchée sur le flanc : oreilles debout, AUCUN surplomb, fibres le long de l'axe du tube (sens de l'effort)
#   guide-câble debout sur le bout du collier : le bras monte à ≈ 64°, sans support
FORCE = {"yoke": ((1, 0, 0), -90), "collar_c": ((0, 1, 0), -90)}
BRIM = {"yoke", "collar_c", "grip", "bumpers", "caps", "cuff", "phone_mount"}

ROTS = [((1, 0, 0), 0), ((1, 0, 0), 180), ((1, 0, 0), 90), ((1, 0, 0), -90), ((0, 1, 0), 90), ((0, 1, 0), -90)]


def faces_stats(shape):
    bb = shape.BoundingBox()
    z0 = bb.zmin
    contact = over = 0.0
    for f in shape.Faces():
        try:
            n = f.normalAt()
        except Exception:
            continue
        a = f.Area()
        if n.z < -0.98 and f.geomType() == "PLANE" and abs(f.BoundingBox().zmin - z0) < 0.05:
            contact += a
        elif n.z < -0.72 and f.BoundingBox().zmin > z0 + 0.3:
            over += a           # surface tournée vers le bas à plus de 45° (hors plateau) : support ou pont
    return contact, over, bb


def orient(shape, force=None):
    """Choisit parmi 6 orientations celle qui pose le plus de surface à plat et a le moins de surplombs."""
    best = None
    for ax, ang in ([force] if force else ROTS):
        s = shape.rotate((0, 0, 0), ax, ang) if ang else shape
        c, o, bb = faces_stats(s)
        score = c - 0.6 * o - 0.02 * (bb.zmax - bb.zmin) ** 2
        if best is None or score > best[0]:
            best = (score, s, c, o, (ax, ang))
    _, s, c, o, rot = best
    bb = s.BoundingBox()
    s = s.translate((-bb.xmin, -bb.ymin, -bb.zmin))
    # plus grande dimension le long de X (plateau)
    bb = s.BoundingBox()
    if (bb.ymax - bb.ymin) > (bb.xmax - bb.xmin) + 1:
        s = s.rotate((0, 0, 0), (0, 0, 1), 90)
        bb = s.BoundingBox()
        s = s.translate((-bb.xmin, -bb.ymin, -bb.zmin))
    return s, c, o


def pieces(part):
    v = part.solid.val() if hasattr(part.solid, "val") else part.solid
    sols = v.Solids() if hasattr(v, "Solids") else [v]
    sols = [x for x in sols if x.Volume() > 1.0]
    groups = []
    for so in sols:
        for g in groups:
            if abs(g[0].Volume() - so.Volume()) < 0.01 * so.Volume():
                g.append(so)
                break
        else:
            groups.append([so])
    return groups


def main():
    os.makedirs(OUT_STL, exist_ok=True)
    for f in os.listdir(OUT_STL):
        if f.endswith(".stl"):
            os.remove(os.path.join(OUT_STL, f))
    parts, _, _ = BC.assembly()
    by = {p.key: p for p in parts}
    n = 0
    total_g = 0.0
    for key in ORDER:
        p = by[key]
        name, role, mat, infill, walls, deps = INFO[key]
        for gi, grp in enumerate(pieces(p)):
            n += 1
            qty = len(grp)
            shp, contact, over = orient(grp[0], FORCE.get(key))
            bb = shp.BoundingBox()
            dims = (bb.xmax - bb.xmin, bb.ymax - bb.ymin, bb.zmax - bb.zmin)
            fits = max(dims[0], dims[1]) <= BED_SAFE and dims[2] <= BED[2] - 20
            vol = shp.Volume()
            mass = vol * PLA_DENS
            total_g += mass * qty
            fname = "%02d_%s%s.stl" % (n, key, "" if len(pieces(p)) == 1 else "_%d" % (gi + 1))
            cq.exporters.export(cq.Workplane("XY").add(shp), os.path.join(OUT_STL, fname), tolerance=0.02, angularTolerance=0.1)
            sup = ("aucun" if over < 40 else "quelques ponts / petits surplombs (pas de support si ponts < 10 mm)" if over < 400
                   else "supports conseillés (≈ %.0f cm² en surplomb)" % (over / 100))
            if key in BRIM:
                sup += " · <b>bordure (brim) 5 mm</b> : petite surface posée sur le plateau"
            print("%02d %-28s x%d  %5.0f × %5.0f × %5.0f mm  %6.1f g plein  à plat %.0f cm²  surplomb %.0f cm²  %s"
                  % (n, name, qty, dims[0], dims[1], dims[2], mass, contact / 100, over / 100, "OK" if fits else "TROP GRAND"))
    print("total plein ≈ %.0f g" % total_g)


if __name__ == "__main__":
    main()
