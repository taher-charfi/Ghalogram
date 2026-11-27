# -*- coding: utf-8 -*-
"""Page autonome de comparaison des têtes A2 (Q6). Lit cad/out/heads_A2.json.
Usage : python cad/build_heads_A2.py && python cad/make_heads_html.py"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
data = json.load(open(os.path.join(ROOT, "cad", "out", "heads_A2.json"), encoding="utf-8"))
V = {v["id"]: v for v in data["variants"]}
viewer = open(os.path.join(HERE, "viewer.js"), encoding="utf-8").read()


def f(x, d=2):
    return ("%.*f" % (d, x)).replace(".", ",")


TXT = {
    "a": dict(title="(a) Compacte ventilée", badge="Recommandé",
              build=["Même boîtier que la tête A2 actuelle : <b>Pi 4 à plat au fond</b> (4 vis M2.5), <b>caméra en façade</b> en portrait (4 vis M2), nappe 15 cm pliée à l'intérieur, câble USB-C qui entre par l'arrière.",
                     "<b>Dissipateur collé sur la puce</b> du Pi.",
                     "<b>Ventilateur 5 V 30 × 30 × 7 vissé sous le couvercle</b> (4 vis M3), juste au-dessus du dissipateur : il aspire l'air par la <b>grille du couvercle</b> et le souffle sur la puce.",
                     "L'air chaud sort par les <b>ouïes basses et hautes</b> des deux flancs.",
                     "Ventilateur branché sur les broches 5 V (broche 4) et GND (broche 6) du Pi : aucun code à écrire.",
                     "Si l'essai thermique passe <b>sans</b> ventilateur : on ne le monte pas, ou on imprime le couvercle plein de (b). Les deux couvercles vont sur le même boîtier."],
              buy="Kit dissipateurs + ventilateur 30 mm (≈ 10–20 DT)",
              risk="Faible : la grille du dessus laisse passer poussière et débris de feuilles (une toile fine collée dessous suffit)."),
    "b": dict(title="(b) Compacte stricte", badge="",
              build=["La tête A2 telle qu'elle est aujourd'hui : même boîtier, Pi 4 à plat, caméra en façade, dissipateur.",
                     "<b>Couvercle plein</b>, seulement des <b>ouïes basses</b> sur les flancs : l'air ne circule que par convection naturelle.",
                     "La plus légère, mais rien n'est prévu si le Pi chauffe."],
              buy="Dissipateur seul (≈ 3–10 DT)",
              risk="Moyen à fort : en détection continue, au soleil, le Pi peut dépasser 80 °C et ralentir. Il faudrait alors redessiner et réimprimer la tête (≈ 1 jour)."),
    "c": dict(title="(c) Évolutive", badge="",
              build=["Boîtier <b>presque 2 fois plus haut</b> (61 mm au lieu de 33) pour centrer la caméra dans la façade.",
                     "<b>Anneau LED Ø50</b> réservé en façade autour de l'objectif, avec 4 trous pour ses fils.",
                     "<b>Ventilateur 40 × 40 × 10</b> réservé sous le couvercle (grille Ø37).",
                     "<b>IMU</b> (MPU-6050, 21 × 16) réservé sur le flanc intérieur.",
                     "Les emplacements violets/jaunes sont <b>vides au départ</b> : leur masse n'est pas comptée."],
              buy="Rien d'obligatoire ; plus tard anneau LED, ventilateur 40 mm, IMU",
              risk="Tête plus grosse et plus lourde en bout de perche, plus de prise aux branches ; aucun de ces emplacements ne sera utilisé avant le 25/11."),
    "ar": dict(title="(d) radar sans LED", badge="Option (d)",
               build=["Tout ce qui fait (a) : ventilateur 30 mm, grille, ouïes hautes et basses.",
                      "Boîtier <b>élargi de 10 mm</b> (77 mm au lieu de 67) pour loger le radar à côté de la caméra sans toucher les pare-chocs.",
                      "<b>Fenêtre 17 × 20 mm</b> en façade, à gauche de la caméra, fermée par une <b>trappe imprimée (2 vis M2)</b>.",
                      "Derrière : emplacement pour le module <b>Acconeer XM125 (18,6 × 15 mm)</b> sur une petite carte. Le module nu se soude en LGA : il faudra une carte porteuse, dont la taille réelle reste à vérifier.",
                      "Aujourd'hui la trappe reste fermée ; elle permet de dire au jury que la tête est prête pour le radar du blueprint."],
               buy="Comme (a)",
               risk="Faible ; réservation approximative tant que le radar (et sa carte) n'est pas en main."),
}
TXT["d"] = dict(title="Tête retenue : (d) radar + bandeau LED", badge="Retenue",
    build=["Boîtier de (a) <b>élargi de 10 mm</b> (77 mm) : Pi 4 à plat au fond, caméra en façade, dissipateur, <b>ventilateur 30 mm sous le couvercle</b>, ouïes basses et hautes.",
           "<b>Logement radar</b> XM125 à gauche de la caméra, fermé par la <b>trappe rouge</b> (2 vis M2) tant que le radar n'est pas monté.",
           "<b>Bandeau LED imprimé avec le couvercle</b> (une seule pièce) : une plaque de 70 × 12 mm dressée au bord avant, tenue par une nervure.",
           "Sur sa face avant : <b>bande WS2812B de 4 LED</b> autocollante (≈ 67 mm), tournée vers l'avant comme la caméra, au-dessus de son champ de vision.",
           "3 fils (5 V, GND, signal GPIO18) descendent dans la tête par un trou Ø4 du couvercle.",
           "Rôle : <b>voyant d'état</b> (vert = compte, flash blanc = arbre suivant, orange = chauffe / batterie, rouge = erreur) et appoint d'éclairage de près."],
    buy="Kit dissipateurs + ventilateur 30 mm (≈ 10–20 DT) ; bande WS2812B 5 V 60 LED/m (4 LED suffisent)",
    risk="Faible ; le bandeau ajoute 13 mm de hauteur et quelques grammes en bout de perche. Radar : réservation approximative tant que sa carte n'est pas en main.")
V["d"]["outer"][2] = round(V["d"]["outer"][2] + 1.2 + 12.0)
ORDER = ["d", "a", "b", "c", "ar"]

rows = ""
for k in ORDER:
    v, t = V[k], TXT[k]
    rows += ("<tr><td><b>%s</b></td><td>%d g</td><td>%d × %d × %d</td><td>%d g</td><td>%s N·m</td><td>%s</td><td>%s</td></tr>"
             % (t["title"], v["head_mass"], *v["outer"], v["total"], f(v["moment"]), t["buy"], t["risk"]))

cards = ""
for k in ORDER:
    v, t = V[k], TXT[k]
    badge = '<span class="badge%s">%s</span>' % (" alt" if t["badge"].startswith("Option") else "", t["badge"]) if t["badge"] else ""
    cards += """
<section class="card" id="opt-%s">
  <h2>%s %s</h2>
  <div class="stats">
    <div class="stat"><b>%d g</b><span>tête complète (Pi, caméra, ventilateur…)</span></div>
    <div class="stat"><b>%d × %d × %d</b><span>dimensions extérieures (mm)</span></div>
    <div class="stat"><b>%d g</b><span>canne complète, téléphone compris</span></div>
    <div class="stat"><b>%s N·m</b><span>effort au poignet</span></div>
  </div>
  <div id="v-%s"></div>
  <h3>Comment elle est construite</h3>
  <ul>%s</ul>
  <p class="small"><b>À acheter en plus :</b> %s · <b>Risque :</b> %s</p>
</section>""" % (k, t["title"], badge, v["head_mass"], *v["outer"], v["total"], f(v["moment"]), k,
                 "".join("<li>%s</li>" % li for li in t["build"]), t["buy"], t["risk"])

parts_js = json.dumps({k: V[k]["parts"] for k in ORDER})
init = "".join("GhaloViewer({el:'v-%s', parts:P['%s'], hinge:%s, headTarget:%s, aspect:0.55, view:'head', headDist:400, explode:0.3});"
               % (k, k, json.dumps(data["hinge"]), json.dumps(data["head_target"])) for k in ORDER)

html = """<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Têtes A2 comparées</title>
<style>
:root{--bg:#f7f7f9;--card:#fff;--ink:#1d2330;--muted:#5b6474;--line:#d9dde5;--accent:#2c6aa0;--soft:#eef3f9;--ok:#1f7a4d;--okbg:#e3f4ea;--alt:#8a5a00;--altbg:#fbefd6}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){--bg:#15181d;--card:#1d2127;--ink:#e6e9ef;--muted:#a3abb8;--line:#343a44;--accent:#7cc0e6;--soft:#232931;--ok:#7fd3a5;--okbg:#1d3328;--alt:#f0c36b;--altbg:#3a2f18}}
:root[data-theme="dark"]{--bg:#15181d;--card:#1d2127;--ink:#e6e9ef;--muted:#a3abb8;--line:#343a44;--accent:#7cc0e6;--soft:#232931;--ok:#7fd3a5;--okbg:#1d3328;--alt:#f0c36b;--altbg:#3a2f18}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 system-ui,Segoe UI,Roboto,Arial,sans-serif}
.wrap{max-width:1180px;margin:0 auto;padding:16px}h1{font-size:26px;margin:16px 0 4px}h2{font-size:21px;margin:0 0 8px}h3{font-size:16px;margin:14px 0 4px}
p{margin:6px 0}.small{font-size:14px;color:var(--muted)}
nav{display:flex;flex-wrap:wrap;gap:6px;margin:10px 0}nav a{padding:5px 12px;border:1px solid var(--line);border-radius:999px;color:var(--ink);text-decoration:none;background:var(--card);font-size:14px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px;margin:18px 0}
.badge{font-size:12px;font-weight:600;padding:2px 8px;border-radius:999px;background:var(--okbg);color:var(--ok);vertical-align:middle;margin-left:6px}
.badge.alt{background:var(--altbg);color:var(--alt)}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px;margin:8px 0 12px}
.stat{background:var(--soft);border-radius:10px;padding:8px 12px}.stat b{display:block;font-size:19px}.stat span{font-size:12px;color:var(--muted)}
.tbl{overflow-x:auto}table{border-collapse:collapse;width:100%%;font-size:14px;margin:8px 0;min-width:720px}th,td{border:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top}th{background:var(--soft)}
ul{margin:6px 0 6px 18px;padding:0}li{margin:3px 0}
.gv-wrap{position:relative;border:1px solid var(--line);border-radius:10px;overflow:hidden;background:var(--card)}
.gv-canvas{display:block;width:100%%;cursor:grab;touch-action:none}
.gv-overlay{position:absolute;left:10px;top:8px;font-size:12px;color:var(--muted);pointer-events:none}
.gv-toolbar{display:flex;flex-wrap:wrap;gap:6px;align-items:center;padding:8px;border-top:1px solid var(--line);font-size:13px}
.gv-toolbar button,.gv-all button{font-size:13px;padding:4px 10px;border:1px solid var(--line);border-radius:6px;background:var(--soft);color:var(--ink);cursor:pointer}
.gv-toolbar label{margin-left:8px}.gv-toolbar input[type=range]{vertical-align:middle;width:130px}
.gv-legend{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:2px 14px;padding:8px 4px;font-size:13px}
.gv-lh{grid-column:1/-1;font-weight:600;color:var(--muted);margin-top:6px;font-size:12px;text-transform:uppercase}
.gv-row{display:flex;align-items:center;gap:6px;cursor:pointer;padding:2px 4px;border-radius:6px}.gv-row:hover{background:var(--soft)}
.gv-sw{width:14px;height:14px;border-radius:3px;flex:none}.gv-name{flex:1}.gv-mass{color:var(--muted)}.gv-all{grid-column:1/-1;display:flex;gap:6px}
</style></head><body><div class="wrap">
<h1>Têtes du concept A2 : la tête retenue et les options comparées (Q6)</h1>
<p>Chaque vue montre la tête réelle modélisée en CAO, montée au bout de la perche. Elle s'ouvre en <b>éclaté partiel</b> pour voir l'intérieur. Mettez le curseur « Éclaté » à 0 pour la voir fermée, décochez une pièce dans la liste pour la cacher, et cochez « Mode marche » pour tourner la tête de 90°.</p>
<p class="small">Glisser : tourner · molette : zoom · clic droit : déplacer. Masses calculées depuis les volumes CAO (PETG). Effort au poignet = canne A2 complète avec cette tête.</p>
<nav><a href="#comparer">Comparer</a><a href="#opt-d">Retenue (d) + LED</a><a href="#opt-a">(a) ventilée</a><a href="#opt-b">(b) stricte</a><a href="#opt-c">(c) évolutive</a><a href="#opt-ar">(d) sans LED</a></nav>
<section class="card" id="comparer"><h2>En un coup d'œil</h2>
<div class="tbl"><table><tr><th>Option</th><th>Tête</th><th>Ext. (mm)</th><th>Canne entière</th><th>Poignet</th><th>À acheter en plus</th><th>Risque</th></tr>%s</table></div>
<p class="small">(a) et (b) ont <b>le même boîtier</b>, seuls le couvercle et les ouïes hautes changent. Choisir (a), c'est garder (b) en réserve : si le ventilateur ne sert pas, on imprime juste le couvercle plein.</p>
</section>
%s
<p class="small">Généré par cad/build_heads_A2.py + cad/make_heads_html.py (CadQuery). Dimensions Pi 4 et caméra v2.1 : plans mécaniques officiels Raspberry Pi. Module radar XM125 18,6 × 15 mm : fiche Acconeer (via DigiKey).</p>
</div>
<script>const P = %s;</script>
<script>%s</script>
<script>%s</script>
</body></html>""" % (rows, cards, parts_js, viewer, init)

out = os.path.join(ROOT, "designs", "ghalogram_canne_tetes_A2.html")
open(out, "w", encoding="utf-8").write(html)
print("écrit", out, round(os.path.getsize(out) / 1e6, 2), "Mo")
