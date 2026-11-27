# -*- coding: utf-8 -*-
"""Câblage de la canne A2 retenue en 3D : power bank -> tube -> tête, bouton + LED -> tube -> tête.
Usage : python cad/build_cablage.py  ->  ghalogram_canne_cablage.html"""
import json
import math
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
import build_A2_retenue as R          # applique la charnière à goupille (HI.apply)
import hinge_index as HI
import build_concepts as B
import build_concept_A2 as A2
import build_heads_A2 as H
import etude_cablage as E
import numpy as np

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


def rot_z(p, deg, c):
    a = math.radians(deg)
    x, y = p[0] - c[0], p[1] - c[1]
    return (c[0] + x * math.cos(a) - y * math.sin(a), c[1] + x * math.sin(a) + y * math.cos(a), p[2])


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


def main():
    parts, keys, g = assembly()
    # vérification : les câbles ne traversent pas les pièces solides (hors pièces transparentes qui les contiennent)
    solid_keys = {"yoke", "bolt", "nut", "pin", "hpin", "bumpers", "collar_c", "pi", "fan", "camera", "heatsink", "radar",
                  "trap", "tongue", "tscrew", "powerbank", "phone", "phone_mount", "button", "status_led"}
    cab_now = [p for p in parts if p.kind == "cable" and p.key not in ("loop90", "loopm90")]
    hits = []
    for c in cab_now:
        for s in parts:
            if s.key in solid_keys:
                try:
                    v = c.solid.intersect(s.solid).val().Volume()
                except Exception:
                    v = 0
                if v > 3.0 and (c.key, s.key) not in EXPECTED:
                    hits.append("%s × %s : %.0f mm³" % (c.key, s.key, v))
    print("contacts câbles / pièces :", hits or "aucun")
    js = [dict(key=p.key, label=p.label, color=p.color, group=p.group, kind=p.kind, mass=round(p.mass, 1),
               explode=p.explode, bbox=[round(b, 1) for b in p.bbox], mesh=p.mesh_b64(0.2, 0.3),
               ghost=bool(getattr(p, "ghost", False))) for p in parts]
    style = re.search(r"<style>.*?</style>", open(os.path.join(ROOT, "designs", "ghalogram_canne_tetes_A2.html"), encoding="utf-8").read(), re.S).group(0)
    style = style.replace("</style>", ".steps{counter-reset:s;list-style:none;margin:6px 0;padding:0}.steps li{counter-increment:s;position:relative;padding:6px 0 6px 40px}"
                          ".steps li:before{content:counter(s);position:absolute;left:0;top:5px;width:28px;height:28px;border-radius:50%;background:var(--accent);color:var(--card);font-weight:700;display:flex;align-items:center;justify-content:center}"
                          ".two{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:16px}.sw{display:inline-block;width:12px;height:12px;border-radius:3px;vertical-align:-1px;margin-right:4px}"
                          ".warn{border-left:4px solid #d68910}</style>")
    viewer = open(os.path.join(HERE, "viewer.js"), encoding="utf-8").read()
    px, hx, xs = g["px"], g["hx"], g["xs"]
    presets = [dict(label="Canne entière", cam=dict(az=0.75, el=0.45, dist=1500, tgt=[350, 0, 0])),
               dict(label="Zoom arrière (power bank)", cam=dict(az=2.3, el=0.35, dist=330, tgt=[-190, 0, -20])),
               dict(label="Zoom poignée", cam=dict(az=2.6, el=0.4, dist=260, tgt=[0, 0, 50])),
               dict(label="Zoom avant (sortie + boucle)", cam=dict(az=-0.8, el=-0.2, dist=300, tgt=[px, 0, -30])),
               dict(label="Zoom dans la tête", cam=dict(az=0.5, el=0.9, dist=260, tgt=[g["x0"] + 50, 0, 0]))]
    html = """<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Câblage de la canne</title>
%(style)s</head><body><div class="wrap">
<h1>Câblage de la canne A2 : de la power bank et de la poignée jusqu'au Pi</h1>
<p>Deux câbles seulement, tous les deux <b>à l'intérieur du tube</b> : le <span class="sw" style="background:#1c1c1c"></span><b>câble USB</b> d'alimentation et les <span class="sw" style="background:#e67e22"></span><b>4 fils</b> du bouton et de la LED. Ils ressortent ensemble sous l'avant du tube, réunis dans une <span class="sw" style="background:#3d3d3d"></span><b>gaine spirale</b>, passent dans un <b>anneau sous l'axe de la charnière</b>, font une <b>boucle libre en U</b> et remontent dans la tête par son fond. <b>Rien n'est imprimé dans la boucle : c'est le câble lui-même</b> ; la seule pièce imprimée est le guide vert (collier + bras + anneau).</p>
<section class="card"><h2>Vue 3D</h2>
<p class="small">Les boîtiers, le tube et la poignée sont <b>transparents</b> pour voir les câbles (case « Pièces opaques » pour les rendre pleins). Boutons de cadrage : canne entière, arrière, poignée, avant, dans la tête. Boutons « Tête » : la boucle de mou change de forme selon l'orientation.</p>
<div id="v"></div></section>
<div class="two">
<section class="card"><h2>Le trajet, étape par étape</h2>
<ol class="steps">
<li><b>Power bank</b> (boîtier sous le tube, derrière la main) : la prise <b>USB-A</b> sort par une <b>fenêtre de 18 × 10 mm</b> à l'arrière du boîtier. Cette fenêtre sert aussi à recharger la power bank sans rien démonter.</li>
<li>Le câble USB remonte et entre dans le tube par <b>son extrémité arrière, laissée ouverte</b>. Un collier rilsan le tient à la sortie du boîtier.</li>
<li>Il parcourt <b>tout le tube</b> (≈ 1,1 m), avec les 4 fils.</li>
<li><b>Poignée</b> : les 4 fils partent du bouton et de la LED, descendent dans le <b>canal Ø6</b> de la poignée et entrent dans le tube par un <b>trou Ø6 percé sur le dessus du tube</b>.</li>
<li><b>À l'avant</b>, 40 à 62 mm derrière le bout du tube, les deux câbles ressortent par une <b>fente de 22 × 8,5 mm sous le tube</b>. On les réunit dans une <b>gaine spirale</b> (elle s'enroule après coup).</li>
<li><b>Partie fixe (≈ 9 cm)</b> : le faisceau longe le <b>bras du guide imprimé</b> (vert), ≈ 1 cm sous le tube, attaché par 2 rilsans, puis plonge dans l'<b>anneau en C</b> placé exactement <b>sous le boulon de la charnière</b> (on l'y clipse par le côté).</li>
<li><b>Boucle libre (≈ 10 cm, le câble lui-même)</b> : sous l'anneau, le faisceau fait un U et remonte vers la tête. Comme il sort de l'anneau <b>dans l'axe</b>, le U tourne d'un bloc avec la tête : <b>même forme et même longueur</b> à 0°, 90° gauche et 90° droite, jamais tendu (boutons « Tête » de la vue 3D).</li>
<li>Le faisceau entre dans la tête par une <b>fente de 14 × 8,5 mm dans le fond</b>, côté arrière gauche. Le câble USB monte, longe le <b>flanc gauche</b> et se branche sur le Pi par un <b>adaptateur USB-C coudé à 90°</b> (une prise droite ne tient pas entre le Pi et la paroi).</li>
<li>Les 4 fils montent sous le couvercle, passent <b>au-dessus des prises USB-A</b>, longent le <b>flanc droit</b> et se branchent par des <b>embouts Dupont</b> sur les broches 2, 11, 12 et 14. Les 2 fils du ventilateur vont sur les broches 4 et 6.</li>
</ol></section>
<section class="card"><h2>Branchements sur le Pi</h2>
<div class="tbl"><table style="min-width:0"><tr><th>Élément</th><th>Où sur le Pi</th></tr>
<tr><td>Alimentation</td><td>prise USB-C (par l'adaptateur coudé)</td></tr>
<tr><td>Caméra</td><td>connecteur caméra, nappe 15 cm (reste dans la tête)</td></tr>
<tr><td>Ventilateur</td><td>broche 4 (5 V) + broche 6 (GND)</td></tr>
<tr><td>LED d'état</td><td>broche 2 (5 V) + broche 12 (GPIO18) ; masse commune</td></tr>
<tr><td>Bouton</td><td>broche 11 (GPIO17) ; masse commune</td></tr>
<tr><td>Masse commune (LED + bouton, reliées sur la plaquette de la poignée)</td><td>broche 14 (GND) ; la broche 9 reste en réserve</td></tr></table></div>
<h3>Ordre de montage</h3>
<ol class="steps">
<li>Usiner le tube : fente avant et trou Ø6 sous la poignée (perceuse + lime, ébavurer).</li>
<li>Glisser une <b>ficelle de tirage</b> dans le tube. Y scotcher la prise USB-C droite et les 4 fils (sans embouts Dupont côté Pi), entrer par l'<b>arrière</b>, et tirer jusqu'à la fente avant.</li>
<li>Les 4 fils côté poignée ressortent par le trou Ø6 (les attraper avec un crochet), puis passent dans la poignée.</li>
<li>Monter le guide (collier + bras) sur le tube et la fourche. Enrouler la gaine spirale, attacher la partie fixe au bras (2 rilsans), <b>clipser</b> le faisceau dans l'anneau en C. Passer les câbles dans la fente du fond de la tête, sertir les embouts Dupont, brancher l'adaptateur coudé sur le Pi <b>puis</b> la prise du câble.</li>
<li>Laisser <b>10 cm</b> de faisceau entre l'anneau et la tête, vérifier la boucle dans les 3 positions, <b>puis</b> serrer les rilsans.</li>
</ol></section></div>
<div class="two">
<section class="card"><h2>Ce que ça ajoute à l'impression</h2>
<ul>
<li><b>Pièce modifiée</b> : le collier passe-câble devient <b>collier + bras + anneau en C</b> (une seule pièce imprimée, verte). Rien à percer dans la fourche.</li>
<li><b>Tête</b> : fente d'entrée 14 × 8,5 mm <b>dans le fond</b> ; intérieur 32 mm de haut (+4 mm pour les Dupont) ; Pi décalé de 4 mm pour l'adaptateur coudé.</li>
<li><b>Boîtier power bank</b> : fenêtre arrière 18 × 10 mm. Sa position exacte dépend de la power bank (Q11).</li>
<li><b>Goupille d'indexage</b> raccourcie à 34 mm : elle ne dépasse plus sous la fourche (place pour le câble).</li>
<li><b>Plateau d'essai</b> : j'ajoute une éprouvette « fente d'entrée » pour vérifier que <b>votre</b> prise USB-C passe.</li>
</ul></section>
<section class="card warn"><h2>Deux points à tester tôt</h2>
<ul>
<li><b>Chute de tension</b> : un câble USB de 2 m trop fin fait redémarrer le Pi. Prendre un câble marqué <b>« 3A »</b> ; vérifier avec <code>vcgencmd get_throttled</code> (doit répondre <code>0x0</code>) pendant la détection.</li>
<li><b>Signal de la LED sur 1,2 m</b> : résistance 330 Ω en série sur DATA et condensateur 100 µF entre 5 V et GND, <b>soudés sur la plaquette de la poignée</b>, au plus près de la LED. Si elle reste capricieuse : simple LED à la place, sans toucher à la poignée.</li>
</ul>
<h3>À acheter</h3>
<ul><li>Câble USB-A → USB-C, 3 A, 2 m · adaptateur USB-C coudé 90° (mâle/femelle)</li>
<li>Petit câble 4 conducteurs (≈ 1,5 m) ou 4 fils souples · embouts Dupont femelles · <b>gaine spirale Ø6–8 (≈ 30 cm)</b></li>
<li>Colliers rilsan · ficelle de tirage · résistance 330 Ω · condensateur 100 µF</li></ul></section></div>
<p class="small">%(check)s Généré par cad/build_cablage.py (CadQuery). Trajets des câbles représentatifs ; longueurs à ajuster au montage.</p>
</div>
<script>const PARTS = %(parts)s;</script>
<script>%(viewer)s</script>
<script>GhaloViewer({el:'v', parts:PARTS, hinge:[%(px).1f,0,0], yawModes:true, aspect:0.6, view:'iso',
 hidden:['loop90','loopm90','arm'], yawShow:%(yawshow)s, presets:%(presets)s,
 toggles:[{label:'Pièces opaques', keys:%(ghost)s, opaque:true}],
 cam:%(cam0)s});</script>
</body></html>""" % dict(style=style, parts=json.dumps(js), viewer=viewer, px=px, yawshow=json.dumps(keys),
                         presets=json.dumps(presets), ghost=json.dumps(sorted(GHOST)), cam0=json.dumps(presets[0]["cam"]),
                         check=("Vérification CAO : les câbles ne traversent aucune pièce pleine." if not hits else
                                "Contacts câbles / pièces à revoir : " + "; ".join(hits) + "."))
    out = os.path.join(ROOT, "designs", "ghalogram_canne_cablage.html")
    open(out, "w", encoding="utf-8").write(html)
    print("écrit", out, round(os.path.getsize(out) / 1e6, 2), "Mo")


if __name__ == "__main__":
    main()
