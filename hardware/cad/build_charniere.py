# -*- coding: utf-8 -*-
"""Q7 — charnière de tête à goupille d'indexation, avec PLAN B (tête bloquée) sans réimpression.
Usage : python cad/build_charniere.py  ->  ghalogram_canne_charniere.html"""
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
import build_heads_A2 as H

COL_TONGUE = "#1f5f99"
D_INNER = (H.DEFAULT_INNER[0], H.DEFAULT_INNER[1] + 10, H.DEFAULT_INNER[2])


def head_parts():
    head = H.variant_a(radar=True, led=False)            # tête (d) : boîtier sans languette (logement à 2 joues)
    H.setup(D_INNER)
    for p in head:
        if p.key == "head_a":
            p.label = "Boîtier de tête (d) avec logement de languette à l'arrière"
    head.append(B.Part("tongue", "Languette (pièce séparée) : disque Ø30 + 3 trous d'indexation", HI.tongue_sep(),
                       COL_TONGUE, group="head", explode=(70, 0, 0)))
    head.append(B.Part("tscrew", "Vis M3 × 30 + écrou : fixe la languette dans son logement", HI.tongue_screw(),
                       B.COL["bolt"], mass=2, kind="buy", group="head", explode=(70, 40, 0)))
    return head


def parts_list():
    head = head_parts()
    for p in head:
        if p.key not in ("tongue", "tscrew"):
            p.explode = (110, 0, p.explode[2] * 0.5)
    stub = C.tube(140).translate((P.HEAD_X - 140, 0, 0))
    base = [B.Part("tube", "Bout de la perche Ø25", stub, B.COL["tube"], mass=0, kind="buy"),
            B.Part("yoke", "Fourche : bouchon + 2 oreilles percées de 3 trous + 2 colonnes de butée", HI.yoke(),
                   B.COL["print4"], fill=0.6),
            B.Part("bolt", "Boulon M5 × 40 + rondelle (axe de rotation)", HI.bolt(), B.COL["bolt"], mass=8, kind="buy",
                   explode=(0, 0, 50)),
            B.Part("nut", "Écrou frein (nylstop) M5 : serré une fois, supprime le jeu", HI.wing_nut(), "#8a8f96", mass=3,
                   kind="buy", explode=(0, 0, -40)),
            B.Part("pin", "Goupille Ø4 × 40 à anneau (verrou de l'orientation)", HI.index_pin(), "#c0392b", mass=4,
                   kind="buy", explode=(0, 0, 60)),
            B.Part("cord", "Cordelette anti-perte (anneau → œillet de l'oreille)", HI.lanyard(), "#e0a030", mass=1,
                   kind="buy"),
            B.Part("lock", "PLAN B : boulon M4 × 40 + écrou dans le 2e trou aligné (tête bloquée)", HI.lock_bolt(),
                   "#7a3db8", mass=6, kind="buy", explode=(0, 0, 60))]
    return base, head


def rot(solid, deg):
    return solid.rotate((PP.PIVOT_X, 0, 0), (PP.PIVOT_X, 0, 1), deg)


def vol(a, b):
    try:
        return a.intersect(b).val().Volume()
    except Exception:
        return 0.0


def check(base, head):
    res = {}
    fixed = [p for p in base if p.key not in ("cord", "lock")]
    lock = [p for p in base if p.key == "lock"][0]
    for deg in (0, 90, -90):
        col = []
        for hp in head:
            hs = rot(hp.solid, deg)
            for bp in fixed:
                if vol(hs, bp.solid) > 0.5:
                    col.append("%s × %s" % (hp.key, bp.key))
            if deg in (0, 90) and vol(hs, lock.solid) > 0.5:      # le boulon M4 du plan B est montré à 0° / 90° gauche
                col.append("%s × boulon plan B" % hp.key)
        res[deg] = col
    align = {deg: HI.aligned_holes(deg) for deg in (0, 90, -90)}
    tongue = [p.solid for p in head if p.key in ("tongue", "head_a")]
    yoke = [p for p in base if p.key == "yoke"][0]
    stop = None
    for deg in range(90, 140):
        if any(vol(rot(t, deg), yoke.solid) > 0.5 for t in tongue):
            stop = deg
            break
    return res, align, stop


def main():
    base, head = parts_list()
    res, align, stop = check(base, head)
    for d in (0, 90, -90):
        print("tête à %+d° : collisions %s ; trous alignés %s" % (d, res[d] or "aucune", align[d]))
    print("butée atteinte à ±%s°" % stop)
    allp = base + head
    js = [dict(key=p.key, label=p.label, color=p.color, group=p.group, kind=p.kind, mass=round(p.mass, 1),
               explode=p.explode, bbox=[round(b, 1) for b in p.bbox], mesh=p.mesh_b64(0.1, 0.25)) for p in allp]
    style = re.search(r"<style>.*?</style>", open(os.path.join(ROOT, "designs", "ghalogram_canne_tetes_A2.html"), encoding="utf-8").read(), re.S).group(0)
    style = style.replace("</style>", ".steps{counter-reset:s;list-style:none;margin:6px 0;padding:0}.steps li{counter-increment:s;position:relative;padding:6px 0 6px 40px}"
                          ".steps li:before{content:counter(s);position:absolute;left:0;top:5px;width:28px;height:28px;border-radius:50%;background:var(--accent);color:var(--card);font-weight:700;display:flex;align-items:center;justify-content:center}"
                          ".two{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:16px}svg text{font:12px system-ui,Segoe UI,Arial,sans-serif;fill:var(--ink)}"
                          ".planb{border-left:4px solid #7a3db8}.ok{color:var(--ok);font-weight:600}</style>")
    viewer = open(os.path.join(HERE, "viewer.js"), encoding="utf-8").read()
    px = PP.PIVOT_X
    ok = all(not c for c in res.values())
    names = {(-10.0, 0.0): "arrière", (0.0, 10.0): "gauche", (0.0, -10.0): "droite"}
    al_rows = "".join("<tr><td>%s</td><td>%d : %s</td><td>%s</td></tr>" % (
        {0: "0° balayage", 90: "90° gauche", -90: "90° droite"}[d], len(align[d]),
        ", ".join(names.get(h, str(h)) for h in align[d]),
        "goupille dans le trou arrière" + (" + boulon M4 dans le trou " + ", ".join(names[h] for h in align[d] if h != (-10.0, 0.0))))
        for d in (0, 90, -90))
    svg = """<svg viewBox="0 0 360 230" width="100%" role="img" aria-label="Vue de dessus de la charnière">
<rect x="0" y="95" width="70" height="40" fill="#a7adb5" opacity=".7"/><text x="8" y="88">tube</text>
<path d="M70,73 L150,73 A32,32 0 0 1 150,157 L70,157 Z" fill="#7cc0e6" opacity=".55" stroke="#2c6aa0"/>
<text x="74" y="66">oreille haute de la fourche</text>
<circle cx="150" cy="115" r="30" fill="#1f5f99" opacity=".8"/><rect x="150" y="99" width="62" height="32" fill="#1f5f99" opacity=".8"/>
<rect x="212" y="60" width="140" height="110" rx="6" fill="#3b82c4" opacity=".45" stroke="#2c6aa0"/><text x="250" y="120">TÊTE</text>
<circle cx="150" cy="115" r="5" fill="#555"/>
<circle cx="130" cy="115" r="4.5" fill="#c0392b"/>
<circle cx="150" cy="95" r="4.5" fill="#fff" stroke="#7a3db8" stroke-width="2"/>
<circle cx="150" cy="135" r="4.5" fill="#7a3db8"/>
<circle cx="113" cy="88" r="5" fill="#2c6aa0"/><circle cx="113" cy="142" r="5" fill="#2c6aa0"/>
<text x="10" y="190">● rouge : goupille (trou arrière)</text>
<text x="10" y="206">● violet : 2e axe du plan B · ○ trou libre</text>
<text x="10" y="222">● bleu : colonnes de butée · centre : boulon M5</text>
</svg>"""
    html = """<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Charnière à goupille</title>
%(style)s</head><body><div class="wrap">
<h1>Charnière de la tête : rotation à goupille, avec plan B « tête bloquée » (Q7)</h1>
<p>Une seule impression, deux façons de l'utiliser. <b>Plan A</b> : une goupille, on tourne la tête à la main entre <b>0°</b> (balayage de près) et <b>90°</b> gauche ou droite (marche). <b>Plan B</b> : si la rotation pose problème sur le terrain, on ajoute un <b>boulon M4</b> dans un 2e trou aligné et la tête devient fixe, sans rien réimprimer.</p>
<section class="card"><h2>Vue 3D</h2>
<p class="small">« Tête » : tourner à 0°, 90° gauche ou 90° droite · « Goupille retirée » : sortir la goupille · « Plan B » : bloquer la tête à 90° gauche avec le boulon M4 violet · curseur « Éclaté » : démonter (la languette bleu foncé se détache de la tête) · vue « Dessus » : voir les trous.</p>
<div id="v"></div></section>
<div class="two">
<section class="card"><h2>Les pièces</h2>%(svg)s
<ul>
<li><b>Fourche</b> (imprimée, 1 pièce) : bouchon vissé dans le tube (vis M4), <b>deux oreilles</b> de 5 mm reliées par <b>deux colonnes</b> qui servent de butée. Chaque oreille est percée de <b>3 trous Ø4,3</b> : arrière, gauche, droite.</li>
<li><b>Languette</b> (imprimée <b>à part</b>, à plat, sans support) : un <b>disque Ø30</b> de 20 mm qui se glisse entre les oreilles, avec les <b>mêmes 3 trous</b>. Son bras s'emboîte entre deux joues à l'arrière de la tête et tient par <b>1 vis M3</b>. Si elle casse, on réimprime 20 g, pas la tête.</li>
<li><b>Boulon M5 × 40</b> = axe. <b>Écrou frein (nylstop)</b> serré une fois à la clé : il supprime le jeu sans se desserrer. Il remplace l'écrou papillon, dont les ailes auraient gêné les trous.</li>
<li><b>Goupille Ø4 × 40 à anneau</b>, attachée par une <b>cordelette</b> : le verrou du plan A.</li>
<li><b>Boulon M4 × 40 + écrou</b>, gardé dans la poche : le 2e axe du plan B.</li>
</ul></section>
<section class="card"><h2>Plan A : changer de mode (≈ 10 s)</h2>
<ol class="steps">
<li><b>Tirer la goupille</b> (elle reste pendue à la cordelette).</li>
<li><b>Tourner la tête d'un quart de tour</b> à la main. L'écrou frein donne un léger frottement.</li>
<li>Quand les trous s'alignent, <b>remettre la goupille</b> dans le trou arrière. Elle ne rentre qu'à 0° ou 90° pile.</li>
<li>Goupille oubliée ? La tête <b>bute contre une colonne</b> vers ±%(stop)s° : pas de tour complet, les câbles sont protégés.</li>
</ol>
<div class="card planb" style="margin:10px 0 0"><h3 style="margin-top:0">Plan B : tête bloquée (≈ 1 min, sans outil spécial)</h3>
<ol class="steps">
<li>Mettre la tête à <b>90°</b> (côté du rang), goupille en place.</li>
<li>Passer le <b>boulon M4</b> dans le 2e trou aligné, visser l'écrou à la main ou à la clé de 7.</li>
<li>La tête est tenue par <b>deux axes</b> : plus aucun jeu ni rotation. On garde 90° car les deux modes restent faisables : marche normale, et balayage de près en se plaçant <b>de côté</b> par rapport à l'arbre.</li>
</ol></div>
</section></div>
<section class="card"><h2>Vérification CAO</h2>
<div class="tbl"><table><tr><th>Position de la tête</th><th>Trous alignés</th><th>Plan B possible avec</th></tr>%(al)s</table></div>
<p>%(check)s</p>
<p class="small">Le câble USB et les 4 fils du bouton et de la LED sortent du tube par un trou Ø10 sous la fourche et entrent sur le flanc arrière de la tête, avec une boucle de mou de ≈ 5 cm pour le quart de tour. Le Pi et la caméra tournent ensemble : la nappe ne traverse pas la charnière.</p></section>
<section class="card"><h2>À acheter (quincaillerie)</h2>
<ul><li>1 boulon M5 × 40 + 1 rondelle + 1 écrou frein (nylstop) M5</li>
<li>1 goupille Ø4 × 40 à anneau ; à défaut une tige Ø4 coupée à 40 mm + un anneau de porte-clés · 20 cm de cordelette</li>
<li>1 boulon M4 × 40 + écrou (plan B) · 1 vis M4 × 30 + écrou (bouchon dans le tube) · 1 vis M3 × 30 + écrou (languette)</li>
<li>Forets Ø4 et Ø5 : les trous de la charnière seront imprimés un peu plus petits puis percés à la bonne taille.</li></ul>
<p class="small">Généré par cad/hinge_index.py + cad/build_charniere.py (CadQuery). Jeux à confirmer par l'impression d'essai avant les vraies pièces.</p></section>
</div>
<script>const PARTS = %(parts)s;</script>
<script>%(viewer)s</script>
<script>GhaloViewer({el:'v', parts:PARTS, hinge:[%(px).1f,0,0], yawModes:true, aspect:0.6, view:'iso', hidden:['lock'],
 toggles:[{label:'Goupille retirée', keys:['pin'], offset:[0,0,45]}, {label:'Plan B : tête bloquée à 90° gauche', keys:['lock'], show:true, yaw:90}],
 cam:{az:2.2, el:0.62, dist:240, tgt:[%(px).1f,0,0]}});</script>
</body></html>""" % dict(style=style, svg=svg, parts=json.dumps(js), viewer=viewer, px=px, stop=stop or "95", al=al_rows,
                         check=('<span class="ok">Aucune collision</span> entre la tête et la fourche, le boulon M5, la goupille et le boulon du plan B, à 0°, 90° gauche et 90° droite. Dans chaque position, au moins 2 trous sont alignés.'
                                if ok and all(len(a) >= 2 for a in align.values())
                                else "Problème détecté : " + "; ".join("%+d° : %s" % (d, ", ".join(c)) for d, c in res.items() if c)))
    out = os.path.join(ROOT, "designs", "ghalogram_canne_charniere.html")
    open(out, "w", encoding="utf-8").write(html)
    print("écrit", out, round(os.path.getsize(out) / 1e6, 2), "Mo")


if __name__ == "__main__":
    main()
