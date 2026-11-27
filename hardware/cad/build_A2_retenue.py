# -*- coding: utf-8 -*-
"""Canne A2 RETENUE (décisions du 2026-11-17) :
  Q4 a (tube unique) · Q5 c (support vélo acheté + imprimé en secours) · Q6 d (tête ventilée 30 mm, élargie, logement radar + trappe)
  · voyant d'état = 1 LED WS2812B sur la poignée, devant le bouton (pas de bandeau LED sur la tête).
Usage : python cad/build_A2_retenue.py  ->  ghalogram_canne_A2_retenue.html"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, HERE)
import cadquery as cq
import params as P
import components as C
import printed_parts as PP
import hinge_index as HI
HI.apply()
import build_concepts as B
import build_concept_A2 as A2
import build_heads_A2 as H

BTN_X = -4.0          # bouton reculé de 4 mm pour libérer la place de la LED devant lui
LED_X = 10.0          # centre de la LED d'état (repère local poignée)
LED_PCB = (10.0, 16.7, 0.4)    # morceau de bande WS2812B coupé (1 LED)
LED_BODY = (5.0, 5.0, 1.6)
SKIN = 1.2            # peau imprimée au-dessus de la LED


def grip_led():
    T = A2.GRIP_UP_H
    h = (cq.Workplane("XY").rect(P.GRIP_D, P.GRIP_W).extrude(T - 8.0).translate((0, 0, 8.0))
         .edges("|Z").fillet(9.0))
    h = h.faces(">Z").edges().fillet(5.0)
    z0 = T - 14.0
    # plaque à trous du bouton tournée de 90° (15 mm selon X) pour laisser la place à la LED
    h = h.cut(cq.Workplane("XY").box(P.PERF_BOARD[1] + 0.6, P.PERF_BOARD[0] + 0.6, 9.5, centered=(True, True, False))
              .translate((BTN_X, 0, z0 - 0.5)))
    h = h.cut(cq.Workplane("XY").rect(P.BTN_CAP + 0.6, P.BTN_CAP + 0.6).extrude(30).translate((BTN_X, 0, z0 + 9.0)))
    # logement LED : morceau de bande sous une peau de 1,2 mm, fenêtre 6 x 6 au-dessus de la LED
    z_led_top = T - SKIN
    pocket = (cq.Workplane("XY").box(LED_PCB[0] + 0.6 + 2.0, LED_PCB[1] + 0.6, 3.0, centered=(True, True, False))
              .translate((LED_X - 1.0, 0, z_led_top - 3.0)))
    h = h.cut(pocket)
    h = h.cut(cq.Workplane("XY").rect(6.0, 6.0).extrude(10).translate((LED_X, 0, z_led_top - 1)))
    # canal vertical des 4 fils (bouton 2 + LED 5V/signal, GND commun) vers le tube
    h = h.cut(cq.Workplane("XY").circle(3.0).extrude(z0).translate((BTN_X, 0, 0)))
    h = h.cut(cq.Workplane("XY").box(abs(LED_X - BTN_X), 4.0, 4.0, centered=(False, True, False))
              .translate((BTN_X, 0, z_led_top - 3.0)))          # liaison logement LED -> logement bouton
    h = A2._grip_frame(h)
    s = h.union(PP.collar(A2.GRIP_X, 62.0, ear_dir=-1))
    s = s.cut(cq.Workplane("YZ").circle(PP.R_BORE).extrude(80).translate((A2.GRIP_X - 40, 0, 0)))
    s = s.cut(cq.Workplane("XY").center(A2.GRIP_X + BTN_X, 0).circle(3.0).extrude(PP.R_TUBE + 6))
    return s


def button_led():
    z0 = A2.GRIP_UP_H - 14.0
    b = C.button().rotate((0, 0, 0), (0, 0, 1), 90).translate((BTN_X, 0, z0 + P.PERF_BOARD[2] + 3.5))
    return A2._grip_frame(b)


def status_led():
    T = A2.GRIP_UP_H
    z_led_top = T - SKIN
    pcb = cq.Workplane("XY").box(*LED_PCB, centered=(True, True, False)).translate((LED_X, 0, z_led_top - LED_BODY[2] - LED_PCB[2]))
    body = cq.Workplane("XY").box(*LED_BODY, centered=(True, True, False)).translate((LED_X, 0, z_led_top - LED_BODY[2]))
    lens = cq.Workplane("XY").circle(1.8).extrude(0.3).translate((LED_X, 0, z_led_top - 0.3))
    return A2._grip_frame(pcb.union(body).union(lens.translate((0, 0, -0.01))))


def assembly():
    H.setup(H.DEFAULT_INNER)
    base = [p for p in A2.concept_A2() if p.key not in H.HEAD_KEYS | {"grip", "button"}]
    for p in base:
        if p.key == "phone_mount":
            p.label = "Support téléphone (vélo acheté ; version imprimée en secours)"
    head = H.variant_a(radar=True, led=False)
    head.append(B.Part("tongue", "Languette de charnière (pièce séparée, 3 trous d'indexation)", HI.tongue_sep(), "#1f5f99",
                       group="head", explode=(120, 0, 0)))
    head.append(B.Part("tscrew", "Vis M3 × 30 + écrou (languette)", HI.tongue_screw(), B.COL["bolt"], mass=2, kind="buy",
                       group="head", explode=(120, 40, 0)))
    head.append(B.Part("hpin", "Goupille Ø4 × 40 à anneau + cordelette", HI.index_pin().union(HI.lanyard()), "#c0392b",
                       mass=5, kind="buy", explode=(0, 0, 60)))
    H.setup(H.DEFAULT_INNER)
    grip = [B.Part("grip", "Poignée au-dessus du tube : bouton + LED d'état", grip_led(), B.COL["print1"], fill=0.45,
                   explode=(0, 0, 110)),
            B.Part("button", "Bouton 12 × 12 sous le pouce (plaque à trous)", button_led(), B.COL["button"],
                   mass=P.BTN_MASS + 2, kind="buy", explode=(0, 0, 170)),
            B.Part("status_led", "LED d'état WS2812B (1 LED coupée de la bande) devant le bouton", status_led(), "#f2e36b",
                   mass=0.5, kind="buy", explode=(0, 0, 150))]
    return base[:1] + grip + base[1:] + head


def main():
    parts = assembly()
    st = B.stats(parts, "A2 retenue")
    col = []
    for i, p in enumerate(parts):
        for q in parts[i + 1:]:
            try:
                v = p.solid.intersect(q.solid).val().Volume()
            except Exception:
                v = 0
            if v > 1.0:
                col.append("%s × %s : %.0f mm³" % (p.key, q.key, v))
    print("A2 retenue : masse %d g, CG %d mm, moment %.2f N·m, tête %d g, appui %.1f kgf, imprimé %d g, plateau OK %s"
          % (st["mass_total"], st["cg_x"], st["moment_hand"], st["head_mass"], st["cuff_force_kgf"], st["print_mass"], st["fits_bed"]))
    print("collisions :", col or "aucune")
    arm = B.Part("arm", "Avant-bras et main de l'opérateur (silhouette)", A2.ghost_arm(), "#e8b996", mass=0, kind="human")
    js = lambda ps, tol: [dict(key=p.key, label=p.label, color=p.color, group=p.group, kind=p.kind, mass=round(p.mass, 1),
                               explode=p.explode, bbox=[round(b, 1) for b in p.bbox], mesh=p.mesh_b64(*tol)) for p in ps]
    full = js(parts + [arm], (0.25, 0.35))
    grip_keys = {"grip", "button", "status_led", "tube", "cuff"}
    close = js([p for p in parts if p.key in grip_keys] + [arm], (0.12, 0.25))
    head_parts = js([p for p in parts if p.group == "head" or p.key in ("yoke", "pin", "hpin")], (0.15, 0.3))
    rows = "".join("<tr><td>%s</td><td>%d × %d × %d</td><td>%d g</td></tr>" % (l, *bb, m) for l, m, bb in st["printed"])
    style = re.search(r"<style>.*?</style>", open(os.path.join(ROOT, "designs", "ghalogram_canne_tetes_A2.html"), encoding="utf-8").read(), re.S).group(0)
    viewer = open(os.path.join(HERE, "viewer.js"), encoding="utf-8").read()
    f = lambda x: ("%.2f" % x).replace(".", ",")
    H.setup((H.DEFAULT_INNER[0], H.DEFAULT_INNER[1] + 10, H.DEFAULT_INNER[2]))
    head_tgt = [PP.head_a_x0() + 30, 0, 5]
    H.setup(H.DEFAULT_INNER)
    html = """<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Canne A2 retenue</title>
%(style)s</head><body><div class="wrap">
<h1>Canne A2 retenue : tête (d) + LED d'état sur la poignée</h1>
<p>Décisions intégrées : <b>Q4</b> tube unique · <b>Q5</b> support vélo acheté (imprimé en secours) · <b>Q6</b> tête (d) ventilée avec logement radar · <b>voyant</b> : 1 LED WS2812B sur la poignée, sans bandeau sur la tête. Restent ouverts : Q2 (alu ou acier), Q3 (longueur), Q7 à Q12.</p>
<p class="small">Glisser : tourner · molette : zoom · clic droit : déplacer · curseur « Éclaté » pour ouvrir · décocher une pièce pour la cacher · « Mode marche » tourne la tête de 90°.</p>
<div class="stats">
<div class="stat"><b>%(mass)d g</b><span>canne complète, téléphone compris</span></div>
<div class="stat"><b>%(head)d g</b><span>tête (Pi, caméra, ventilateur, pare-chocs)</span></div>
<div class="stat"><b>%(mom)s N·m</b><span>effort au poignet</span></div>
<div class="stat"><b>%(cuff)s kgf</b><span>appui de l'avant-bras dans le berceau</span></div>
<div class="stat"><b>%(pr)d g</b><span>PETG imprimé</span></div>
</div>
<section class="card"><h2>1. La canne entière</h2><div id="v-full"></div></section>
<section class="card"><h2>2. La poignée : bouton et LED d'état</h2>
<p class="small">Vue depuis la place de l'opérateur (derrière et au-dessus). Cochez « Avant-bras et main » dans la liste pour voir la prise en main.</p><div id="v-grip"></div>
<ul>
<li>Le <b>bouton</b> est sous le pouce. Il a été reculé de 4 mm et sa plaque tournée de 90° pour libérer la place devant lui.</li>
<li>La <b>LED d'état</b> (jaune) est juste devant le bouton, sous une peau de 1,2 mm percée d'une fenêtre 6 × 6 : le pouce ne la cache pas et l'opérateur la voit d'en haut, <b>quelle que soit l'orientation de la tête</b>.</li>
<li>Couleurs prévues : vert = compte · flash blanc = arbre suivant enregistré · orange = Pi chaud ou batterie faible · rouge = erreur (caméra, téléphone).</li>
<li>Câblage : <b>4 fils</b> (bouton ×2, LED 5 V et signal, masse commune) descendent dans la poignée, entrent dans le tube et vont jusqu'au Pi dans la tête.</li>
</ul></section>
<section class="card"><h2>3. La tête (d)</h2><div id="v-head"></div>
<ul>
<li>Pi 4 à plat au fond, <b>caméra en façade</b>, dissipateur sur la puce, <b>ventilateur 30 mm sous le couvercle</b> (grille sur le dessus, ouïes basses et hautes sur les flancs).</li>
<li><b>Logement radar</b> à gauche de la caméra, fermé par la trappe rouge (2 vis M2) tant que le radar n'est pas monté.</li>
<li>Pare-chocs aux coins ; charnière à goupille d'indexation (0° / 90° gauche / 90° droite, plan B tête bloquée) : détail dans ghalogram_canne_charniere.html.</li>
</ul></section>
<section class="card"><h2>Pièces imprimées</h2><div class="tbl"><table><tr><th>Pièce</th><th>X × Y × Z (mm)</th><th>Masse</th></tr>%(rows)s</table></div>
<p class="small">Pièces encore simplifiées (forme et volume justes) : vis, crans de charnière et découpe en pièces imprimables seront détaillés dans la CAO finale. Généré par cad/build_A2_retenue.py (CadQuery).</p></section>
</div>
<script>const FULL = %(full)s; const GRIP = %(grip)s; const HEAD = %(headp)s;</script>
<script>%(viewer)s</script>
<script>
GhaloViewer({el:'v-full', parts:FULL, hinge:%(hinge)s, headTarget:[960,0,0], gripTarget:[-80,0,40], aspect:0.5, view:'iso'});
GhaloViewer({el:'v-grip', parts:GRIP, aspect:0.55, view:'grip', hidden:['arm'], cam:{az:3.55, el:0.75, dist:230, tgt:[0,0,90]}});
GhaloViewer({el:'v-head', parts:HEAD, hinge:%(hinge)s, headTarget:%(htgt)s, headDist:330, aspect:0.55, view:'head', explode:0.3});
</script>
</body></html>""" % dict(style=style, mass=st["mass_total"], head=st["head_mass"], mom=f(st["moment_hand"]),
                         cuff=f(st["cuff_force_kgf"]), pr=st["print_mass"], rows=rows, full=json.dumps(full),
                         grip=json.dumps(close), headp=json.dumps(head_parts), viewer=viewer,
                         hinge=json.dumps([PP.PIVOT_X, 0, 0]), htgt=json.dumps(head_tgt))
    out = os.path.join(ROOT, "designs", "ghalogram_canne_A2_retenue.html")
    open(out, "w", encoding="utf-8").write(html)
    print("écrit", out, round(os.path.getsize(out) / 1e6, 2), "Mo")


if __name__ == "__main__":
    main()
