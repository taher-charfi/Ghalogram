# -*- coding: utf-8 -*-
"""Pièce jaune « rotule + tige + bague de serrage en 2 parties » du support téléphone Ghalogram (équipe Orbis).
Rotule Ø15 mm (IMPOSÉ) -> col Ø9 -> tige verticale Ø14 -> embase -> DEMI-BAGUE BASSE (cradle) autour de la baguette
+ DEMI-BAGUE HAUTE (chapeau) ; les deux sont serrées par 4 vis M4 + 4 écrous.
Repère : Z vertical (axe de la tige), centre de la rotule à l'origine, axe de la baguette = X à la hauteur ZC.
La baguette est le tube alu Ø25 x 1,5 du projet (params.py). Pièces existantes inchangées.
Usage : python cad/build_rotule_tige.py ->
   impression/stl/16a_rotule_tige_base.stl  (tige + demi-bague basse, 1 pièce)
   impression/stl/16b_rotule_bague_haut.stl (demi-bague haute)
   cad/step/rotule_tige_base.step, rotule_bague_haut.step, assemblage_rotule.step"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, HERE)
import cadquery as cq
import params as P

# ---------------- rotule (IMPOSÉ : Ø15 mm)
BALL_R = 7.5
BALL_FLAT = 0.8
NECK_D, NECK_Z1 = 9.0, 16.0
BALL_TO_TUBE = 20.0                      # centre de la rotule -> dessous de la baguette (tige Ø14 supprimée)
BOSS_Z0 = 15.0
BOSS_D = 22.0
# ---------------- bague (mêmes règles que printed_parts.collar : jeu 0,2 mm/côté, paroi 4 mm)
R_TUBE = P.TUBE_OD / 2
R_BORE = R_TUBE + P.CLEAR_TUBE           # 12,7
R_OUT = R_BORE + 4.0                     # 16,7
CL = 30.0                                # longueur de la bague le long de la baguette
GAP = 0.6                                # écart entre demi-coques (0,3 de chaque côté) : c'est lui qui permet de serrer
EAR_W = 8.5                              # largeur des oreilles au-delà du rayon extérieur
EAR_Z0, EAR_Z1 = -8.0, 7.0               # oreilles : de ZC-8 (écrou, dessous) à ZC+7 (tête de vis, dessus)
SCREW_Y = R_OUT + 4.5                    # axe des vis : y = ±21,2
SCREW_X = 8.0                            # 2 vis par côté : x = ±8
SCREW_D, HEAD_D, HEAD_DEPTH = 4.4, 7.8, 4.2
NUT_AF, NUT_T = 7.0, 3.4
ZC = BALL_TO_TUBE + P.TUBE_OD / 2        # hauteur de l'axe de la baguette : 32,5


def _cyl_x(r, length, z=ZC):
    return cq.Workplane("YZ").workplane(offset=-length / 2).center(0, z).circle(r).extrude(length)


def _clamp_blank():
    """Anneau + oreilles, avant découpe en deux moitiés."""
    ring = _cyl_x(R_OUT, CL)
    for sy in (-1, 1):
        ear = (cq.Workplane("XY").box(CL, EAR_W + 6.0, EAR_Z1 - EAR_Z0, centered=(True, True, True))
               .translate((0, sy * (R_OUT - 3.0 + (EAR_W + 6.0) / 2), ZC + (EAR_Z0 + EAR_Z1) / 2))
               .edges("|X and >Y" if sy > 0 else "|X and <Y").chamfer(3.5))
        ring = ring.union(ear)
    return ring


def build_base():
    ball = cq.Workplane("XY").sphere(BALL_R)
    ball = ball.cut(cq.Workplane("XY").box(30, 30, 10, centered=(True, True, False)).translate((0, 0, -BALL_R - 10 + BALL_FLAT)))
    neck = cq.Workplane("XY").circle(NECK_D / 2).extrude(NECK_Z1 + 1)
    boss = cq.Workplane("XY").workplane(offset=BOSS_Z0).circle(BOSS_D / 2).extrude(ZC - BOSS_Z0 - 4.0)
    boss = boss.faces("<Z").edges().chamfer(3.0)
    blank = _clamp_blank()
    # moitié basse : tout ce qui est sous ZC - GAP/2
    low = blank.intersect(cq.Workplane("XY").box(100, 100, 100, centered=(True, True, False)).translate((0, 0, ZC - GAP / 2 - 100)))
    low = low.union(boss)
    low = low.cut(_cyl_x(R_BORE, CL + 4))
    # pas d'oreille sous le plan du fond d'oreille : dessous plat pour l'impression (pont de 7 mm, bords chanfreinés)
    base = ball.union(neck).union(low)
    base = base.cut(_cyl_x(R_BORE, CL + 4))
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y = sx * SCREW_X, sy * SCREW_Y
            base = base.cut(cq.Workplane("XY").workplane(offset=ZC - 30).center(x, y).circle(SCREW_D / 2).extrude(60))
            base = base.cut(cq.Workplane("XY").workplane(offset=ZC + EAR_Z0 - 0.1).center(x, y)
                            .polygon(6, NUT_AF / 0.8660254).extrude(NUT_T + 0.1))          # écrou M4 emprisonné (sous l'oreille)
    return base


def build_cap():
    blank = _clamp_blank()
    top = blank.intersect(cq.Workplane("XY").box(100, 100, 100, centered=(True, True, False)).translate((0, 0, ZC + GAP / 2)))
    top = top.cut(_cyl_x(R_BORE, CL + 4))
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y = sx * SCREW_X, sy * SCREW_Y
            top = top.cut(cq.Workplane("XY").workplane(offset=ZC - 30).center(x, y).circle(SCREW_D / 2).extrude(60))
            top = top.cut(cq.Workplane("XY").workplane(offset=ZC + EAR_Z1 - HEAD_DEPTH).center(x, y).circle(HEAD_D / 2).extrude(HEAD_DEPTH + 1))
    return top


def main():
    base, cap = build_base(), build_cap()
    tube = _cyl_x(R_TUBE, 90).cut(_cyl_x(R_TUBE - P.TUBE_WALL, 92))
    screws = None
    for sx in (-1, 1):
        for sy in (-1, 1):
            s = (cq.Workplane("XY").workplane(offset=ZC + EAR_Z0 + 1).center(sx * SCREW_X, sy * SCREW_Y).circle(2.0).extrude(EAR_Z1 - EAR_Z0 - 1 - HEAD_DEPTH + 4.0 + 0.0)
                 .union(cq.Workplane("XY").workplane(offset=ZC + EAR_Z1 - HEAD_DEPTH).center(sx * SCREW_X, sy * SCREW_Y).circle(3.5).extrude(4.0)))
            screws = s if screws is None else screws.union(s)
    socket = (cq.Workplane("XY").box(40, 40, 28, centered=(True, True, False)).translate((0, 0, -BALL_R - 6))
              .cut(cq.Workplane("XY").sphere(BALL_R + 0.3)).cut(cq.Workplane("XY").circle(5.5).extrude(40)))
    os.makedirs(os.path.join(HERE, "step"), exist_ok=True)
    stl = os.path.join(ROOT, "impression", "stl")
    for old in ("16_rotule_tige.stl",):
        if os.path.exists(os.path.join(stl, old)):
            os.remove(os.path.join(stl, old))
    if os.path.exists(os.path.join(HERE, "step", "rotule_tige.step")):
        os.remove(os.path.join(HERE, "step", "rotule_tige.step"))
    cq.exporters.export(base, os.path.join(HERE, "step", "rotule_tige_base.step"))
    cq.exporters.export(cap, os.path.join(HERE, "step", "rotule_bague_haut.step"))
    # chapeau imprimé à l'envers (oreilles à plat sur le plateau)
    cap_print = cap.rotate((0, 0, 0), (1, 0, 0), 180)
    cq.exporters.export(base, os.path.join(stl, "16a_rotule_tige_base.stl"), tolerance=0.02, angularTolerance=0.1)
    cq.exporters.export(cap_print, os.path.join(stl, "16b_rotule_bague_haut.stl"), tolerance=0.02, angularTolerance=0.1)
    asm = (cq.Assembly()
           .add(base, name="rotule_tige_base", color=cq.Color(0.96, 0.75, 0.25))
           .add(cap, name="bague_haut", color=cq.Color(0.98, 0.85, 0.4))
           .add(tube, name="baguette_tube_25x1_5", color=cq.Color(0.7, 0.7, 0.75))
           .add(screws, name="vis_M4_x4", color=cq.Color(0.2, 0.2, 0.2))
           .add(socket, name="logement_temoin_existant", color=cq.Color(0.1, 0.2, 0.9, 0.35)))
    asm.save(os.path.join(HERE, "step", "assemblage_rotule.step"))
    for n, s in (("base", base), ("cap", cap)):
        bb = s.val().BoundingBox()
        print("%s: volume %.0f mm3 (~%.1f g PETG) bbox %.1f x %.1f x %.1f  z %.1f..%.1f" % (
            n, s.val().Volume(), s.val().Volume() * 1.27e-3 * 0.85, bb.xlen, bb.ylen, bb.zlen, bb.zmin, bb.zmax))
    print("ZC (axe baguette) = %.1f" % ZC)
    for a, b, n in ((base, tube, "base/tube"), (cap, tube, "chapeau/tube"), (base, cap, "base/chapeau"), (base, socket, "rotule/logement")):
        print("interférence %s : %.2f mm3" % (n, a.intersect(b).val().Volume()))
    print("vis dans la base+chapeau (attendu = 0 hors tête) : %.2f" % (screws.intersect(base).val().Volume() + screws.intersect(cap).val().Volume()))


if __name__ == "__main__":
    main()
