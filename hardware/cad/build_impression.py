# -*- coding: utf-8 -*-
"""PIÈCES À IMPRIMER (référence avant le vrai travail) :
  - chaque pièce imprimée, seule, orientée pour l'impression -> impression/stl/NN_nom.stl
  - fiche par pièce (dimensions, matière, réglages, supports, mesures dont elle dépend)
  - à la fin : la canne complète assemblée
Usage : python cad/build_impression.py  ->  ghalogram_canne_pieces_impression.html"""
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
    "phone_mount": ("Support téléphone (secours)", "À imprimer seulement si le support vélo acheté ne convient pas.", "PLA (ou PETG)", "30 %", 3,
                    ["largeur et épaisseur du téléphone avec coque", "Ø extérieur du tube"]),
}
ORDER = ["yoke", "tongue", "collar_c", "head_a", "head_a_lid", "trap", "bumpers", "grip", "cuff", "ebox", "ebox_lid", "caps", "phone_mount"]
COLORS = {"yoke": "#2c6aa0", "tongue": "#1f5f99", "collar_c": "#16a085", "head_a": "#5d8aa8", "head_a_lid": "#7fa7c4", "trap": "#8e7cc3",
          "bumpers": "#e07b39", "grip": "#c0392b", "cuff": "#7d6608", "ebox": "#566573", "ebox_lid": "#7f8c8d", "caps": "#a04000",
          "phone_mount": "#34495e"}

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


def mesh_part(key, label, shape, color):
    return B.Part(key, label, cq.Workplane("XY").add(shape), color, mass=0)


def main():
    os.makedirs(OUT_STL, exist_ok=True)
    for f in os.listdir(OUT_STL):
        if f.endswith(".stl"):
            os.remove(os.path.join(OUT_STL, f))
    parts, keys, g = BC.assembly()
    by = {p.key: p for p in parts}
    cards = []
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
            m = mesh_part("p%d" % n, name, shp, COLORS.get(key, "#888"))
            cards.append(dict(n=n, key=key, name=name, role=role, qty=qty, mat=mat, infill=infill, walls=walls, deps=deps, file=fname,
                              dims=[round(d, 1) for d in dims], vol=round(vol / 1000, 1), mass=round(mass, 1), fits=fits,
                              contact=round(contact / 100, 1), sup=sup, over=round(over / 100, 1),
                              mesh=m.mesh_b64(0.12, 0.25), bbox=[round(b, 1) for b in m.bbox], color=m.color))
            print("%02d %-28s x%d  %5.0f × %5.0f × %5.0f mm  %6.1f g plein  à plat %.0f cm²  surplomb %.0f cm²  %s"
                  % (n, name, qty, dims[0], dims[1], dims[2], mass, contact / 100, over / 100, "OK" if fits else "TROP GRAND"))
    print("total plein ≈ %.0f g" % total_g)
    make_page(cards, parts, g, total_g)


def make_page(cards, parts, g, total_g):
    buy = [p for p in parts if p.kind == "buy"]
    fixes = {"pin": "Boulon M5 × 45 + écrou frein nylstop (axe de la charnière)",
             "hpin": "Goupille Ø4 × 34 à anneau + cordelette (indexage 0° / ±90°)"}
    buy_rows = "".join("<tr><td>%s</td></tr>" % fixes.get(p.key, p.label) for p in buy)
    buy_rows += "<tr><td>Boulon M4 de blocage (plan B : tête fixée à 90°) + écrou</td></tr>"
    buy_rows += "<tr><td>Câble USB-A → USB-C 3 A 2 m · adaptateur USB-C coudé 90° · câble 4 conducteurs ≈ 1,5 m · embouts Dupont femelles · gaine spirale Ø6–8 · rilsans · résistance 330 Ω · condensateur 100 µF</td></tr>"
    full = []
    for p in parts:
        if p.key in ("loop90", "loopm90"):
            continue
        full.append(dict(key=p.key, label=p.label, color=p.color, group=p.group, kind=p.kind, mass=round(p.mass, 1),
                         explode=p.explode, bbox=[round(b, 1) for b in p.bbox], mesh=p.mesh_b64(0.25, 0.35), ghost=False))
    rows = "".join(
        "<tr><td>%d</td><td><a href=\"#c%d\">%s</a></td><td>%d</td><td>%s</td><td>%.0f × %.0f × %.0f</td><td>%.0f g</td><td>%s</td></tr>"
        % (c["n"], c["n"], c["name"], c["qty"], c["mat"].split(" ")[0], *c["dims"], c["mass"] * c["qty"],
           "<span class=\"ok\">prête</span>" if not c["deps"] else "<span class=\"wait\">valeur supposée</span>") for c in cards)
    card_html = ""
    for c in cards:
        deps = ("<p class=\"dep ok\">Ne dépend d'aucune mesure en attente : <b>prête à imprimer</b>.</p>" if not c["deps"] else
                "<p class=\"dep wait\">Dimension supposée, à confirmer avant d'imprimer : <b>%s</b>.</p>" % ", ".join(c["deps"]))
        card_html += """<section class="card part" id="c%(n)d"><h2><span class="num">%(n)d</span>%(name)s%(qty)s</h2>
<div class="pc"><div class="pv" data-i="%(i)d"></div><div>
<p>%(role)s</p>
<table class="kv"><tr><th>Fichier</th><td><code>impression/stl/%(file)s</code></td></tr>
<tr><th>Taille (comme posée sur le plateau)</th><td>%(d0).0f × %(d1).0f × %(d2).0f mm %(fit)s</td></tr>
<tr><th>Matière</th><td>%(mat)s</td></tr>
<tr><th>Réglages conseillés</th><td>buse 0,4 · couche 0,2 mm · <b>%(walls)d parois</b> · remplissage <b>%(infill)s</b></td></tr>
<tr><th>Supports</th><td>%(sup)s</td></tr>
<tr><th>Matière (pièce pleine)</th><td>≈ %(mass).0f g par pièce ; ideaMaker donnera le poids réel avec le remplissage</td></tr></table>
%(deps)s</div></div></section>""" % dict(n=c["n"], name=c["name"], qty=(" <small>× %d</small>" % c["qty"]) if c["qty"] > 1 else "", i=c["n"] - 1,
                                         role=c["role"], file=c["file"], d0=c["dims"][0], d1=c["dims"][1], d2=c["dims"][2],
                                         fit="· tient sur le plateau" if c["fits"] else "· <b>TROP GRAND</b>", mat=c["mat"],
                                         walls=c["walls"], infill=c["infill"], sup=c["sup"], mass=c["mass"], deps=deps)
    pjs = [dict(key="x", label=c["name"], color=c["color"], group="body", kind="print", mass=0, explode=[0, 0, 0], bbox=c["bbox"],
                mesh=c["mesh"], ghost=False) for c in cards]
    style = re.search(r"<style>.*?</style>", open(os.path.join(ROOT, "designs", "ghalogram_canne_tetes_A2.html"), encoding="utf-8").read(), re.S).group(0)
    style = style.replace("</style>", """.pc{display:grid;grid-template-columns:minmax(280px,1.1fr) 1fr;gap:16px;align-items:start}
@media (max-width:760px){.pc{grid-template-columns:1fr}}
.num{display:inline-flex;width:30px;height:30px;border-radius:50%;background:var(--accent);color:var(--card);align-items:center;justify-content:center;font-size:15px;margin-right:10px;vertical-align:2px}
table.kv{min-width:0;width:100%}table.kv th{text-align:left;width:38%;font-weight:600;color:var(--muted)}
.dep{padding:8px 10px;border-radius:8px;margin-top:10px}.dep.ok{background:rgba(22,160,133,.12)}.dep.wait{background:rgba(214,137,16,.15)}
span.ok{color:#16a085;font-weight:600}span.wait{color:#b9770e;font-weight:600}
.pv{min-height:200px}.pv .gv-legend{display:none}</style>""")
    viewer = open(os.path.join(HERE, "viewer.js"), encoding="utf-8").read()
    html = """<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Pièces à imprimer</title>
%(style)s</head><body><div class="wrap">
<h1>Ghalogram, canne A2 : les pièces à imprimer</h1>
<p>Document de référence avant le vrai travail. Chaque pièce est montrée <b>seule, posée comme elle sera imprimée</b> (face la plus large sur le plateau), avec son fichier STL dans <code>impression/stl/</code>. La canne complète est à la fin.</p>
<section class="card"><h2>Résumé</h2>
<p><b>%(np)d fichiers STL</b>, %(nq)d pièces au total, ≈ <b>%(tg).0f g</b> si tout était plein (la vraie consommation sera plus faible avec le remplissage). Imprimante : <b>Raise3D Pro2</b>, plateau 305 × 305 mm ; toutes les pièces y tiennent (marge 280 mm).</p>
<div class="tbl"><table><tr><th>#</th><th>Pièce</th><th>Nb</th><th>Matière</th><th>Taille (mm)</th><th>Matière pleine</th><th>État</th></tr>%(rows)s</table></div>
<h3>Ordre d'impression conseillé</h3>
<p>D'abord les <b>petites pièces critiques</b> (fourche, languette, guide-câble) : si l'une rate, on le voit vite et elle coûte peu. Ensuite la tête, puis la poignée et le reste.</p>
<h3>Comme on ne fait pas d'essai avant</h3>
<ul>
<li>Les <b>trous des vis et de l'axe</b> sont dessinés à la cote de passage : s'ils sortent un peu petits, on les <b>repasse au foret</b> (Ø3,2 pour M3, Ø4,2 pour la goupille, Ø5,2 pour M5). C'est plus sûr qu'un trou trop grand.</li>
<li>Demander au technicien la <b>compensation de trous</b> de ideaMaker si elle est réglée sur votre machine, et de ne <b>pas mettre de bordure (brim) dans les trous</b>.</li>
<li>Les pièces marquées <span class="wait">valeur supposée</span> sont dessinées avec les valeurs par défaut (tube Ø25 × 1,5, téléphone 160 × 75 × 8,5 ; la power bank est mesurée : 91 × 64 × 14). <b>Donnez-moi les vraies mesures avant de les envoyer</b> : je régénère les STL en 1 minute.</li>
</ul></section>
%(cards)s
<section class="card"><h2>La canne complète (référence)</h2>
<p class="small">Toutes les pièces assemblées, avec les composants achetés et le câblage. Boutons « Tête » : 0°, 90° gauche, 90° droite.</p>
<div id="full"></div></section>
<section class="card"><h2>À acheter (rappel)</h2><div class="tbl"><table style="min-width:0">%(buy)s</table></div></section>
<p class="small">Généré par cad/build_impression.py (CadQuery) à partir du même modèle que les pages précédentes (A2 retenue, charnière à goupille, câblage par l'axe). Orientation choisie automatiquement : la plus grande face plane sur le plateau, le moins de surplombs.</p>
</div>
<script>const PIECES = %(pieces)s; const FULL = %(full)s;</script>
<script>%(viewer)s</script>
<script>
const io = new IntersectionObserver(es => es.forEach(e => {
  if (!e.isIntersecting || e.target.dataset.done) return;
  e.target.dataset.done = 1; io.unobserve(e.target);
  const i = +e.target.dataset.i;
  GhaloViewer({el: e.target, parts: [PIECES[i]], aspect: 0.75, view: 'iso', simple: true, isoDist: 1.6});
}), {rootMargin: '200px'});
document.querySelectorAll('.pv').forEach(el => io.observe(el));
GhaloViewer({el:'full', parts:FULL, hinge:[%(px).1f,0,0], yawModes:true, aspect:0.55, view:'iso', hidden:['arm']});
</script>
</body></html>""" % dict(style=style, np=len(cards), nq=sum(c["qty"] for c in cards), tg=total_g, rows=rows, cards=card_html,
                         buy=buy_rows, pieces=json.dumps(pjs), full=json.dumps(full), viewer=viewer, px=g["px"])
    out = os.path.join(ROOT, "designs", "ghalogram_canne_pieces_impression.html")
    open(out, "w", encoding="utf-8").write(html)
    print("écrit", out, round(os.path.getsize(out) / 1e6, 2), "Mo")


if __name__ == "__main__":
    main()
