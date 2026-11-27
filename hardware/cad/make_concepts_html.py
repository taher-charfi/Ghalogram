# -*- coding: utf-8 -*-
"""Génère la page HTML autonome du TEMPS 1 : ghalogram_canne_concepts.html
(lecture de cad/out/concepts.json + cad/viewer.js, tout est intégré dans le fichier)."""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, HERE)
import params as P

data = json.load(open(os.path.join(ROOT, "cad", "out", "concepts.json"), encoding="utf-8"))
viewer_js = open(os.path.join(HERE, "viewer.js"), encoding="utf-8").read()
C = {c["id"]: c for c in data["concepts"]}
PR = data["params"]


def fmt(x, d=0):
    s = ("%." + str(d) + "f") % x
    return s.replace(".", ",")


# ------------------------------------------------------------------ SVG vue de côté cotée (générée depuis les bbox réelles)
def side_svg(c):
    parts = c["parts"]
    xs = [p["bbox"][0] for p in parts] + [p["bbox"][1] for p in parts]
    zs = [p["bbox"][4] for p in parts] + [p["bbox"][5] for p in parts]
    x0, x1, z0, z1 = min(xs) - 40, max(xs) + 40, min(zs) - 70, max(zs) + 40
    W = 1100
    s = W / (x1 - x0)
    H = int((z1 - z0) * s) + 90

    def X(x): return (x - x0) * s
    def Z(z): return (z1 - z) * s + 40
    out = ['<svg viewBox="0 0 %d %d" class="side" role="img" aria-label="Vue de côté cotée">' % (W, H)]
    for p in parts:
        b = p["bbox"]
        if p["key"] in ("ribbon_long",):
            continue
        out.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s" fill-opacity="0.85" stroke="var(--line)" stroke-width="0.6" rx="2"><title>%s</title></rect>'
                   % (X(b[0]), Z(b[5]), (b[1] - b[0]) * s, (b[5] - b[4]) * s, p["color"], p["label"]))
    st = c["stats"]
    # centre de gravité
    out.append('<g><circle cx="%.1f" cy="%.1f" r="7" fill="none" stroke="var(--accent2)" stroke-width="2"/><path d="M%.1f %.1f l7 -7 l-7 -7 l-7 7 z" fill="var(--accent2)"/>'
               '<text x="%.1f" y="%.1f" class="lab">CG x = %d mm</text></g>'
               % (X(st["cg_x"]), Z(st["cg_z"]), X(st["cg_x"]), Z(st["cg_z"]) + 7, X(st["cg_x"]) + 10, Z(st["cg_z"]) - 10, st["cg_x"]))
    # main
    out.append('<text x="%.1f" y="%.1f" class="lab" text-anchor="middle">main (x = 0)</text><line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" class="dimline"/>'
               % (X(0), Z(z0) + 42, X(0), Z(-PR["GRIP_H"] - 20), X(0), Z(z0) + 30))

    def dim(xa, xb, z, text, up=True):
        y = Z(z)
        out.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" class="dimline"/>' % (X(xa), y, X(xb), y))
        for xx in (xa, xb):
            out.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" class="dimline"/>' % (X(xx), y - 5, X(xx), y + 5))
        out.append('<text x="%.1f" y="%.1f" class="lab" text-anchor="middle">%s</text>' % ((X(xa) + X(xb)) / 2, y - 4 if up else y + 13, text))

    dim(min(xs), max(xs), z1 + 25, "longueur totale %d mm" % round(max(xs) - min(xs)))
    dim(0, PR["HEAD_X"], z0 + 35, "main → bout du tube %d mm" % PR["HEAD_X"], up=False)
    dim(PR["CUFF_X"], 0, z0 + 35, "appui %d" % -PR["CUFF_X"], up=False)
    dim(0, PR["PHONE_X"], z1 + 10, "téléphone %d" % PR["PHONE_X"])
    hb = [p["bbox"] for p in parts if p["key"] in ("head_a", "head_mini")][0]
    dim(hb[0], hb[1], z0 + 55, "tête %d" % round(hb[1] - hb[0]), up=False)
    out.append('</svg>')
    return "".join(out)


# ------------------------------------------------------------------ SVG portée (hauteurs atteintes)
def reach_svg():
    sc = 95.0   # px par mètre
    gy = 330
    W, H = 760, 350
    poses = [("basse", 0.95, -30, "#3b82c4"), ("horizontale", 0.95, 0, "#2c6aa0"), ("+30°", 0.95, 30, "#5aa6d6"),
             ("bras à l'épaule, 45°", 1.40, 45, "#7cc0e6"), ("bras levé, 60°", 2.05, 60, "#b56cd6")]
    L = (PR["HEAD_X"] + 130) / 1000.0
    o = ['<svg viewBox="0 0 %d %d" class="reach" role="img" aria-label="Hauteurs atteintes par la tête">' % (W, H)]
    o.append('<line x1="0" y1="%d" x2="%d" y2="%d" class="ground"/>' % (gy, W, gy))
    # arbre (couronne 0,6 à 3,0 m) à 1,3 m devant la main
    tx = 120 + 1.25 * sc
    o.append('<rect x="%.0f" y="%.0f" width="14" height="%.0f" fill="#8a5a2b"/>' % (tx - 7, gy - 0.6 * sc, 0.6 * sc))
    o.append('<ellipse cx="%.0f" cy="%.0f" rx="%.0f" ry="%.0f" fill="#3f9b4a" fill-opacity="0.35" stroke="#2e7d32"/>' % (tx + 40, gy - 1.8 * sc, 1.2 * sc, 1.25 * sc))
    for hm in (0.5, 1.0, 1.5, 2.0, 2.5, 3.0):
        y = gy - hm * sc
        o.append('<line x1="%d" y1="%.0f" x2="%d" y2="%.0f" class="tick"/><text x="%d" y="%.0f" class="lab">%s m</text>' % (W - 120, y, W - 60, y, W - 55, y + 4, fmt(hm, 1)))
    # opérateur 1,70 m
    ox = 120
    o.append('<circle cx="%d" cy="%.0f" r="11" class="body"/><line x1="%d" y1="%.0f" x2="%d" y2="%.0f" class="body"/>'
             '<line x1="%d" y1="%.0f" x2="%d" y2="%d" class="body"/><line x1="%d" y1="%.0f" x2="%d" y2="%d" class="body"/>'
             % (ox, gy - 1.58 * sc, ox, gy - 1.47 * sc, ox, gy - 0.85 * sc, ox, gy - 0.85 * sc, ox - 14, gy, ox, gy - 0.85 * sc, ox + 14, gy))
    o.append('<text x="%d" y="%.0f" class="lab" text-anchor="middle">opérateur 1,70 m</text>' % (ox, gy + 16))
    for name, hh, ang, col in poses:
        a = math.radians(ang)
        hx, hy = ox + 0.25 * sc, gy - hh * sc
        ex, ey = hx + L * math.cos(a) * sc, hy - L * math.sin(a) * sc
        o.append('<line x1="%d" y1="%.0f" x2="%.0f" y2="%.0f" stroke="%s" stroke-width="1.2" stroke-dasharray="3 3"/>' % (ox, gy - 1.4 * sc, hx, hy, col))
        o.append('<line x1="%.0f" y1="%.0f" x2="%.0f" y2="%.0f" stroke="%s" stroke-width="3" stroke-linecap="round"/>' % (hx, hy, ex, ey, col))
        o.append('<circle cx="%.0f" cy="%.0f" r="6" fill="%s"/>' % (ex, ey, col))
        o.append('<text x="%.0f" y="%.0f" class="lab" fill="%s">%s : %s m</text>' % (ex + 10, ey + 4, col, name, fmt(hh + L * math.sin(a), 2)))
    o.append('</svg>')
    return "".join(o)


# ------------------------------------------------------------------ données de comparaison / prix (indicatifs, DT)
PRIX = {
    "tube_alu": ("Tube alu rond Ø25 × 1,5 mm, barre de 2 m (1,15 m utile + réserve)", "25–40 DT", "quincailleries de profilés alu (Ben Arous / Mégrine / Sfax), Bricorama, Mr Bricolage"),
    "phone_buy": ("Support téléphone de vélo/moto à pince (guidon 22–32 mm, téléphones 4,7–7\")", "15–35 DT", "Jumia, Tunisianet, boutiques moto"),
    "heatsink": ("Kit dissipateurs alu Raspberry Pi 4 (3 pièces, adhésif thermique)", "5–12 DT", "boutiques électronique / Arduino"),
    "usb": ("Câble USB-A → USB-C 3 A, 20 AWG, 0,5 m (B) ou 1 m (A, C)", "10–20 DT", "téléphonie / électronique"),
    "ribbon1m": ("Nappe caméra 15 broches, 100 cm (concept B)", "15–30 DT local, sinon ≈ 3–8 € + port", "boutiques électronique Tunis ; AliExpress/Amazon (2–4 semaines)"),
    "ribbon30": ("Nappe caméra 15 broches, 30 ou 50 cm (concept C)", "8–20 DT", "idem"),
    "visserie": ("Visserie : M2 × 8 (caméra), M2,5 × 8 + entretoises (Pi), M3 × 10 (couvercles), M4 × 30 (colliers), M5 × 45 + écrou papillon (charnière), inserts laiton M3/M4", "15–25 DT", "quincaillerie, boutiques 3D"),
    "petg": ("Filament PETG 1 kg, couleur claire (blanc / gris clair)", "60–95 DT", "revendeurs 3D tunisiens, Jumia"),
    "velcro": ("Sangle velcro 25 mm × 40 cm (appui-avant-bras) + gaine spiralée 1 m + colliers Rilsan", "8–15 DT", "quincaillerie / mercerie"),
    "pb24": ("Power bank 5 V ⩾ 2,4 A (seulement si la vôtre sort < 2 A)", "30–45 DT", "Tunisianet, Spacenet, Primini"),
    "fan": ("Ventilateur 30 ou 40 mm 5 V (option évolutive / refroidissement)", "6–12 DT", "électronique / informatique"),
    "hdmi_kit": ("Kit CSI → HDMI (2 adaptateurs) + câble HDMI 1 m (solution de secours à B si la nappe 1 m ne passe pas)", "≈ 20 € + port ≈ 80–100 DT", "Arducam / AliExpress, 2–4 semaines"),
}


def prix_rows(keys):
    return "".join("<tr><td>%s</td><td>%s</td><td>%s</td></tr>" % PRIX[k] for k in keys)


def printed_rows(c):
    rows = []
    for label, m, bb in c["stats"]["printed"]:
        ok = max(bb) <= P.PRINT_MAX
        rows.append("<tr><td>%s</td><td>%d × %d × %d</td><td>%s</td><td>≈ %d g</td><td>≈ %s h</td></tr>"
                    % (label, bb[0], bb[1], bb[2], "✔" if ok else "✘ > 180", m, fmt(max(0.5, m * 0.1), 1)))
    return "".join(rows)


def stat_cards(c):
    s = c["stats"]
    return """<div class="stats">
      <div class="stat"><b>%s g</b><span>masse totale (téléphone %d g et perche %d g compris)</span></div>
      <div class="stat"><b>%d mm</b><span>centre de gravité devant la main</span></div>
      <div class="stat"><b>%s N·m</b><span>moment au poignet (avant %s − arrière %s)</span></div>
      <div class="stat"><b>%s kgf</b><span>appui sur l'avant-bras dans le berceau</span></div>
      <div class="stat"><b>%d g</b><span>masse de la tête articulée</span></div>
      <div class="stat"><b>%s mm</b><span>flèche du tube sous la charge de tête</span></div>
      <div class="stat"><b>%d g</b><span>plastique imprimé (%s)</span></div>
    </div>""" % (fmt(s["mass_total"]), P.PHONE_MASS, round(data["concepts"][0]["parts"][0]["mass"]), s["cg_x"], fmt(s["moment_hand"], 2),
                 fmt(s["moment_front"], 2), fmt(s["moment_rear"], 2), fmt(s["cuff_force_kgf"], 1), s["head_mass"],
                 fmt(s["deflection_mm"], 1), s["print_mass"], "tout tient dans 180 mm" if s["fits_bed"] else "ATTENTION plateau")


CONCEPT_TXT = {
    "A": dict(
        sub="Le Pi 4, son dissipateur et la caméra sont dans un même boîtier articulé au bout de la perche ; la nappe de 15 cm fournie suffit. Le power bank est dans un boîtier sous le tube, derrière la main, en contrepoids. Dans le tube passent seulement le câble USB-C (1 m) et les deux fils du bouton.",
        plus=["Aucune pièce spéciale à acheter : la nappe de 15 cm fournie suffit, le câble USB 1 m se trouve partout.",
              "Chaîne caméra → Pi courte et fiable (signal CSI non perturbé).",
              "Le Pi est en plein air au bout de la perche : mieux ventilé que près du corps.",
              "Peu de pièces imprimées : 9 (comme B), contre 12 pour C."],
        minus=["Tête de 133 g à 1 m de la main : moment de 2,6 N·m, fatigue du poignet sur 1–2 h, balayage lent moins précis.",
               "Le Pi (la pièce la plus chère) reçoit les chocs de branches ; microSD et ports accessibles seulement en ouvrant la tête.",
               "Boîtier Pi noir au soleil : risque de bridage thermique à 80 °C ; il faut des fentes et une couleur claire.",
               "La tête reste encombrante (100 × 67 × 32 mm) : moins facile à glisser dans le feuillage."],
        risks=["Chute de la canne : le Pi est le premier à toucher le sol.", "Échauffement en été (test obligatoire avec vcgencmd measure_temp)."],
        buy=["tube_alu", "phone_buy", "heatsink", "usb", "visserie", "petg", "velcro", "pb24"]),
    "B": dict(
        sub="Tête réduite à la caméra seule (18 g, charnière comprise). Le Pi 4, le power bank et le bouton sont regroupés dans un boîtier sous le tube, juste derrière la main : ils servent de contrepoids et restent à l'ombre de l'avant-bras. La nappe caméra d'environ 1 m passe DANS le tube aluminium (protégée et blindée) ; rien ne pend à l'extérieur.",
        plus=["Meilleur équilibre : moment au poignet 1,4 N·m, soit 45 % de moins que A ; balayage rapproché plus précis et moins fatigant.",
              "Tête minuscule : se glisse dans le feuillage, résiste aux chocs, remplaçable pour 5 g de PETG.",
              "Pi, microSD, ports et power bank au même endroit, à portée de main, à l'ombre : recharge et changement de carte sans toucher à la tête.",
              "Un seul câble dans le tube (la nappe), rien à l'extérieur : aucun accrochage dans les branches."],
        minus=["Il faut acheter une nappe de ~1 m (introuvable ? délai d'import 2–4 semaines).",
               "Au-delà de la nappe fournie, Raspberry Pi ne garantit plus le signal CSI : 1 m fonctionne en général avec la caméra v2 (1080p), mais ce n'est pas garanti ; l'intérieur du tube alu joue le rôle de blindage.",
               "Boîtier poignée plus gros (101 × 69 × 59 mm, selles comprises) et impression plus longue."],
        risks=["Nappe 1 m non livrée à temps → basculer sur C (mêmes pièces + 1 boîtier).",
               "Image instable sur 1 m → réduire la résolution/fréquence, ou kit CSI→HDMI (solution éprouvée jusqu'à 3–5 m)."],
        buy=["tube_alu", "phone_buy", "heatsink", "usb", "ribbon1m", "visserie", "petg", "velcro", "pb24"]),
    "C": dict(
        sub="Même tête légère que B, mais le Pi est dans un boîtier à colliers que l'on fixe n'importe où le long de la perche : contre la tête avec la nappe de 15 cm fournie, à mi-perche avec une nappe de 30–50 cm, près de la poignée avec 1 m. Le power bank reste à la poignée. La nappe court sous le tube dans une gaine imprimée.",
        plus=["Zéro dépendance à une pièce introuvable : la canne fonctionne dès aujourd'hui avec la nappe de 15 cm et s'améliore quand une nappe plus longue arrive.",
              "La tête légère articulée est conservée ; le Pi est protégé dans son propre boîtier, accès microSD par le couvercle.",
              "Le plus évolutif : on peut déplacer la masse, ajouter un second boîtier (batterie plus grosse, IMU) sans réimprimer la tête.",
              "Mêmes pièces imprimées que B + un boîtier Pi : B et C se couvrent mutuellement."],
        minus=["Avec la nappe de 15 cm, le Pi est à 75–85 cm de la main : même moment que A (2,5 N·m). L'avantage n'apparaît qu'avec une nappe ⩾ 50 cm.",
               "La nappe passe à l'extérieur du tube sur 10–30 cm : il faut une gaine imprimée (ou gaine spiralée) contre les branches.",
               "Deux boîtiers + plus de colliers : 1 pièce et ~1 h 30 d'impression en plus que B ; câble USB le long du tube."],
        risks=["Nappe exposée pliée à chaque choc → gaine obligatoire.", "Position du boîtier mal choisie → déséquilibre ; corrigible en 2 minutes (colliers)."],
        buy=["tube_alu", "phone_buy", "heatsink", "usb", "ribbon30", "visserie", "petg", "velcro", "pb24"]),
}

# ------------------------------------------------------------------ comparatif des perches
E = P.TUBE_E_MODULUS
def defl(load_g, L, Emod, D, t):
    d = D - 2 * t
    I = math.pi / 64 * (D ** 4 - d ** 4)
    return load_g * 9.81e-3 * L ** 3 / (3 * Emod * I)
def mass_tube(D, t, rho, L=P.TUBE_LEN):
    return math.pi / 4 * (D ** 2 - (D - 2 * t) ** 2) * L * rho
POLES = [
    ("Aluminium rond Ø25 × 1,5 (recommandé)", 25, 1.5, P.TUBE_DENSITY["alu"], E["alu"], "25–40 DT (barre 2 m)", "léger, rigide, ne rouille pas, intérieur Ø22 pour les câbles, se coupe à la scie à métaux ; colliers imprimés standard"),
    ("Aluminium rond Ø22 × 1,5", 22, 1.5, P.TUBE_DENSITY["alu"], E["alu"], "20–35 DT", "encore plus léger, mais intérieur Ø19 (nappe 16 mm juste) et un peu plus souple"),
    ("Acier (« fer ») rond Ø20 × 1,0 — votre idée", 20, 1.0, P.TUBE_DENSITY["acier"], E["acier"], "6–12 DT (barre 1–2 m)", "très bon marché et rigide, mais 3 × plus lourd que l'alu à rigidité égale ; rouille (à peindre) ; intérieur Ø18 : la nappe ne passe plus à plat"),
    ("Acier rond Ø25 × 1,0", 25, 1.0, P.TUBE_DENSITY["acier"], E["acier"], "8–15 DT", "même diamètre que l'alu donc mêmes pièces imprimées, mais +350 g sur la canne"),
    ("PVC pression Ø25 × 1,9", 25, 1.9, P.TUBE_DENSITY["pvc"], E["pvc"], "3–6 DT", "le plus léger et le moins cher, mais 20 × plus souple : la tête oscille à chaque pas, flèche de 2 cm ; cassant au froid, fragile aux UV"),
    ("Perche télescopique alu de peintre (2 brins, 1,1 → 2 m, Ø ≈ 22/25)", 25, 1.2, P.TUBE_DENSITY["alu"], E["alu"], "20–40 DT", "longueur réglable et transport court ; mais filetage d'extrémité, jonction à jeu, câbles internes impossibles à travers la jonction (câbles extérieurs)"),
]
HEAD_LOAD = 135  # g au bout du tube (tête A + charnière) — cas défavorable
pole_rows = ""
for name, D, t, rho, Em, prix, note in POLES:
    pole_rows += "<tr><td>%s</td><td>%d g</td><td>%s mm</td><td>%s</td><td>%s</td></tr>" % (
        name, round(mass_tube(D, t, rho)), fmt(defl(HEAD_LOAD, PR["HEAD_X"], Em, D, t), 1), prix, note)

# ------------------------------------------------------------------ champ de vision
fov_rows = ""
for d in (300, 400, 500, 1500, 2000, 2500):
    w = 2 * d * math.tan(math.radians(P.CAM_HFOV / 2)); h = 2 * d * math.tan(math.radians(P.CAM_VFOV / 2))
    px = w / 3280
    fov_rows += "<tr><td>%s cm</td><td>%s × %s cm</td><td>%s × %s cm</td><td>%s mm/px</td><td>≈ %d px</td></tr>" % (
        fmt(d / 10), fmt(w / 10), fmt(h / 10), fmt(h / 10), fmt(w / 10), fmt(px, 2), round(70 / px))

# ------------------------------------------------------------------ HTML
css = """
:root{--bg:#f7f7f9;--card:#ffffff;--ink:#1d2330;--muted:#5b6474;--line:#d9dde5;--accent:#2c6aa0;--accent2:#c2410c;--ok:#1a7f4b;--warn:#b7791f;--bad:#b42318;--soft:#eef3f9;--head:#eaf1f8}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){--bg:#15181d;--card:#1d2127;--ink:#e6e9ef;--muted:#a3abb8;--line:#343a44;--accent:#7cc0e6;--accent2:#f29c5a;--ok:#4cc38a;--warn:#e2b451;--bad:#f27b74;--soft:#232931;--head:#222a34}}
:root[data-theme="dark"]{--bg:#15181d;--card:#1d2127;--ink:#e6e9ef;--muted:#a3abb8;--line:#343a44;--accent:#7cc0e6;--accent2:#f29c5a;--ok:#4cc38a;--warn:#e2b451;--bad:#f27b74;--soft:#232931;--head:#222a34}
*{box-sizing:border-box}html{scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 system-ui,Segoe UI,Roboto,Helvetica,Arial,sans-serif}
.wrap{max-width:1180px;margin:0 auto;padding:16px}
header{padding:28px 0 8px}header h1{font-size:30px;margin:0 0 6px}header p{margin:4px 0;color:var(--muted)}
nav.toc{display:flex;flex-wrap:wrap;gap:6px;margin:14px 0 24px}nav.toc a{font-size:13px;padding:5px 10px;border:1px solid var(--line);border-radius:999px;color:var(--accent);text-decoration:none;background:var(--card)}
h2{font-size:24px;margin:40px 0 10px;padding-top:10px;border-top:2px solid var(--line)}h3{font-size:19px;margin:22px 0 8px}h4{margin:14px 0 6px;font-size:16px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px 18px;margin:12px 0}
.reco{border-left:5px solid var(--ok)}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:14px}@media(max-width:800px){.grid2{grid-template-columns:1fr}}
table{border-collapse:collapse;width:100%;font-size:14px;margin:8px 0}th,td{border:1px solid var(--line);padding:6px 8px;vertical-align:top;text-align:left}th{background:var(--head)}
td.num,th.num{text-align:right}
.tag{display:inline-block;font-size:12px;padding:1px 8px;border-radius:999px;border:1px solid var(--line);color:var(--muted);margin-left:6px}
.ok{color:var(--ok);font-weight:600}.warn{color:var(--warn);font-weight:600}.bad{color:var(--bad);font-weight:600}
ul{margin:6px 0 6px 18px;padding:0}li{margin:3px 0}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px;margin:10px 0}
.stat{background:var(--soft);border-radius:10px;padding:10px 12px}.stat b{display:block;font-size:20px}.stat span{font-size:12px;color:var(--muted)}
.side{width:100%;height:auto;background:var(--card);border:1px solid var(--line);border-radius:8px}
.side .lab,.reach .lab{font:12px system-ui,sans-serif;fill:var(--ink)}.dimline{stroke:var(--muted);stroke-width:1}
.reach{width:100%;max-width:760px;height:auto;background:var(--card);border:1px solid var(--line);border-radius:8px}.reach .ground{stroke:var(--muted);stroke-width:2}.reach .tick{stroke:var(--line)}.reach .body{stroke:var(--ink);stroke-width:3;fill:none}
.gv-wrap{position:relative;border:1px solid var(--line);border-radius:10px;overflow:hidden;background:var(--card)}
.gv-canvas{display:block;width:100%;cursor:grab;touch-action:none}.gv-canvas:active{cursor:grabbing}
.gv-overlay{position:absolute;left:10px;top:8px;font-size:12px;color:var(--muted);pointer-events:none}
.gv-toolbar{display:flex;flex-wrap:wrap;gap:6px;align-items:center;padding:8px;border-top:1px solid var(--line);font-size:13px}
.gv-toolbar button,.gv-all button{font-size:13px;padding:4px 10px;border:1px solid var(--line);border-radius:6px;background:var(--soft);color:var(--ink);cursor:pointer}
.gv-toolbar label{margin-left:8px}.gv-toolbar input[type=range]{vertical-align:middle;width:130px}
.gv-legend{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:2px 14px;padding:8px 4px;font-size:13px}
.gv-lh{grid-column:1/-1;font-weight:600;color:var(--muted);margin-top:6px;font-size:12px;text-transform:uppercase;letter-spacing:.04em}
.gv-row{display:flex;align-items:center;gap:6px;cursor:pointer;padding:2px 4px;border-radius:6px}.gv-row:hover{background:var(--soft)}
.gv-sw{width:14px;height:14px;border-radius:3px;border:1px solid rgba(0,0,0,.2);flex:none}.gv-name{flex:1}.gv-mass{color:var(--muted);font-variant-numeric:tabular-nums}
.gv-all{grid-column:1/-1;display:flex;gap:6px;margin-top:6px}
.score{font-weight:700}.s5{color:var(--ok)}.s4{color:var(--ok)}.s3{color:var(--warn)}.s2{color:var(--bad)}.s1{color:var(--bad)}
.q{background:var(--soft);border-radius:10px;padding:10px 14px;margin:8px 0}.q b{display:block}
.small{font-size:13px;color:var(--muted)}
.mesure td:first-child{font-weight:600}
footer{margin:40px 0 20px;color:var(--muted);font-size:13px}
"""

def concept_section(cid):
    c = C[cid]; t = CONCEPT_TXT[cid]; s = c["stats"]
    hinge = [PR["HINGE_X"], 0, 0]
    return """
<section id="concept%s">
<h2>%s</h2>
<p>%s</p>
<div id="v%s" class="card" style="padding:8px"></div>
<script>(window.__gv=window.__gv||[]).push(function(){GhaloViewer({el:'v%s', parts:DATA.concepts[%d].parts, hinge:%s, headTarget:[%d,0,0], aspect:0.46});});</script>
<h3>Dimensions principales (vue de côté générée depuis le modèle)</h3>
%s
%s
<div class="grid2">
<div class="card"><h4>Points forts</h4><ul>%s</ul></div>
<div class="card"><h4>Points faibles</h4><ul>%s</ul><h4>Risques</h4><ul>%s</ul></div>
</div>
<h3>Pièces imprimées (PETG, plateau 180 mm)</h3>
<table><tr><th>Pièce</th><th>Encombrement X × Y × Z (mm)</th><th>Plateau</th><th>Masse</th><th>Impression</th></tr>%s</table>
<h3>Pièces à acheter (prix indicatifs, à vérifier)</h3>
<table><tr><th>Article</th><th>Prix</th><th>Où</th></tr>%s</table>
</section>""" % (cid, c["title"], t["sub"], cid, cid, "ABC".index(cid), json.dumps(hinge), PR["HEAD_X"] + 60,
                 side_svg(c), stat_cards(c),
                 "".join("<li>%s</li>" % x for x in t["plus"]), "".join("<li>%s</li>" % x for x in t["minus"]),
                 "".join("<li>%s</li>" % x for x in t["risks"]), printed_rows(c), prix_rows(t["buy"]))


SCORES = [  # critère, A, B, C, commentaire
    ("Poids total", 3, 4, 3, "≈ 1,15–1,20 kg dans les trois cas (téléphone et perche compris) ; B le plus léger."),
    ("Équilibre / fatigue", 2, 5, 2, "Moment au poignet : A 2,6 · B 1,4 · C 2,5 N·m (nappe 15 cm) → 1,5 avec nappe 1 m."),
    ("Ergonomie du balayage", 3, 5, 4, "Tête de 18 g (B, C) contre 133 g (A) au bout d'un bras de levier d'un mètre."),
    ("Robustesse", 3, 4, 3, "A : le Pi encaisse les chocs ; C : nappe à l'extérieur ; B : tout est protégé."),
    ("Impression et montage", 4, 3, 3, "A : 9 pièces ; B : 9 (gros boîtier) ; C : 12 pièces (cavaliers comptés)."),
    ("Coût (hors matériel fourni)", 5, 4, 4, "A ≈ 160–240 DT · B ≈ 180–280 DT · C ≈ 175–260 DT, perche et filament compris."),
    ("Évolutivité (LED, ventilateur, IMU)", 2, 4, 5, "Tête A déjà pleine ; B/C : tête évolutive possible, C ajoute des boîtiers à volonté."),
    ("Risque d'approvisionnement avant le 25/11", 5, 2, 4, "A : rien à importer ; B : nappe 1 m ; C : fonctionne avec la nappe de 15 cm."),
    ("Thermique du Pi au soleil", 3, 4, 3, "B : Pi à l'ombre de l'avant-bras ; A/C : boîtier au soleil, fentes + couleur claire obligatoires."),
]
score_rows = ""
tot = [0, 0, 0]
for crit, a, b, c, com in SCORES:
    tot[0] += a; tot[1] += b; tot[2] += c
    score_rows += '<tr><td>%s</td><td class="score s%d">%d</td><td class="score s%d">%d</td><td class="score s%d">%d</td><td class="small">%s</td></tr>' % (crit, a, a, b, b, c, c, com)
score_rows += '<tr><th>Total / %d</th><th>%d</th><th>%d</th><th>%d</th><th></th></tr>' % (5 * len(SCORES), *tot)

html = """<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Ghalogram — Concepts de canne</title>
<style>@@0@@</style>
</head><body><div class="wrap">
<header>
<h1>Ghalogram — conception 3D de la canne : concepts à valider (temps 1)</h1>
<p>Équipe Orbis · prototype MVP Phase 3 TSYP 14 · matériel réel : Raspberry Pi 4 (8 Go), Camera Module v2.1, power bank 5000 mAh, bouton 12 × 12, téléphone de l'opérateur, perche à acheter · 10 novembre 2026</p>
<p class="small">Page autonome : les modèles 3D sont intégrés (tourner : glisser ; zoom : molette ; déplacer : clic droit). Cliquer une ligne de légende masque ou surligne la pièce. Le curseur « Éclaté » écarte les pièces ; la case « Mode marche » fait pivoter la tête de 90°.</p>
</header>
<nav class="toc">
<a href="#resume">Résumé</a><a href="#entrees">Données d'entrée</a><a href="#usage">Utilisateur réel</a><a href="#conceptA">Concept A</a><a href="#conceptB">Concept B</a><a href="#conceptC">Concept C</a><a href="#tetes">Têtes compacte / évolutive</a><a href="#perche">Perche</a><a href="#extras">Pièces supplémentaires</a><a href="#comparatif">Comparatif et recommandation</a><a href="#mesures">À mesurer</a><a href="#questions">Questions</a><a href="#sources">Sources</a>
</nav>

<section id="resume" class="card reco">
<h3 style="margin-top:0">Résumé et recommandation</h3>
<p><b>Recommandation : construire le concept B (« tête légère », Pi + power bank à la poignée, nappe ≈ 1 m dans le tube alu), en imprimant dès maintenant ses pièces, et garder le concept C comme filet de sécurité</b> : C utilise exactement les mêmes pièces plus un boîtier Pi à colliers, et fonctionne avec la nappe de 15 cm fournie si la nappe longue n'arrive pas à temps. Le concept A (Pi dans la tête) ne demande aucun achat spécial mais double le moment au poignet (2,6 contre 1,4 N·m) et expose le Pi aux chocs ; il n'est à retenir que si vous refusez tout achat de nappe.</p>
<ul>
<li><b>Perche :</b> tube aluminium rond Ø25 × 1,5 mm, 1 150 mm (900 mm devant la main) — 344 g, flèche 0,9 mm sous la tête. Le tube acier (« fer ») Ø20 × 1 pèse 1 000 g pour la même rigidité ; le PVC fléchit 20 mm.</li>
<li><b>Ergonomie :</b> tenue « détecteur de métaux » (appui-avant-bras à 215 mm derrière la main, poignée pistolet, bouton sous le pouce, téléphone à 190 mm devant la main incliné à 40°). La tête atteint 0,4 m à 2,9 m de haut, soit toute la couronne d'un oranger de 3 m.</li>
<li><b>Caméra :</b> en portrait, sur une charnière verticale à écrou papillon : 0° pour le balayage (dans l'axe de la perche), 90° pour la marche (vue latérale du rang). À 30–50 cm, la caméra voit 27–45 cm × 36–60 cm ; une orange fait 300 à 500 pixels.</li>
<li><b>Matériau d'impression :</b> PETG couleur claire (blanc / gris), 3 périmètres, 25 % de remplissage ; ASA si une imprimante fermée est disponible. Pas de PLA (ramollit à 55 °C dans une voiture au soleil).</li>
<li><b>Alimentation :</b> Pi 4 + caméra en enregistrement ≈ 3,5–4,5 W : 5000 mAh (≈ 15 Wh utiles) donnent 3 h environ. La sortie du power bank doit être ⩾ 2 A ; à vérifier (voir questions).</li>
</ul>
</section>

<section id="entrees">
<h2>1. Données d'entrée</h2>
<div class="grid2">
<div class="card"><h4>Cotes officielles utilisées (sources en bas de page)</h4>
<ul>
<li><b>Raspberry Pi 4 B</b> : carte 85 × 56 mm, coins R3, 4 trous Ø2,7 sur 58 × 49 mm à 3,5 mm des bords ; hauteur hors tout ≈ 19 mm (USB 16 mm au-dessus de la carte) ; connecteur caméra (CSI) à x = 45 mm du bord USB-C, entre micro-HDMI 1 et jack ; USB-C à x = 11,2 mm ; header GPIO le long du bord opposé aux ports. Masse 46 g.</li>
<li><b>Camera Module v2.1</b> : PCB 25 × 23,862 mm, coins R2, 4 trous Ø2,2 sur 21 × 12,5 mm (à 2 mm des bords), centre optique à 9,46 mm du bord du connecteur et au milieu des 25 mm ; objectif carré 8,5 mm ; épaisseur totale ≈ 9 mm ; masse 3 g ; capteur IMX219 3280 × 2464 ; champ 62,2° × 48,8° ; focale 3,04 mm ; mise au point ≈ 10 cm → ∞ ; nappe 15 broches pas 1 mm, 16 mm de large, 15 cm fournie.</li>
<li><b>Bouton 12 × 12</b> (fiches TC-1212 / Omron B3F-4xxx / C&K PTS125) : corps 12 × 12 mm, 4 pattes sur 12,5 × 5,0 mm, hauteur corps + plongeur 7,3 mm (variante courante : 4,3 à 12 mm existent), course ≈ 0,3 mm, force 160–260 gf ; capuchon carré ≈ 12,2 mm de côté. <span class="warn">Hauteur totale avec capuchon à mesurer (hypothèse 12,8 mm).</span></li>
</ul></div>
<div class="card"><h4>Paramètres par défaut (fichier <code>cad/params.py</code>, à corriger après mesure)</h4>
<table class="mesure">
<tr><th>Paramètre</th><th>Valeur par défaut</th></tr>
<tr><td>Power bank L × l × ép.</td><td>92 × 60 × 15 mm, 115 g, prises sur le petit côté</td></tr>
<tr><td>Téléphone L × l × ép.</td><td>160 × 75 × 8,5 mm, 190 g (support réglable 65–85 mm)</td></tr>
<tr><td>Bouton : hauteur totale avec capuchon</td><td>12,8 mm</td></tr>
<tr><td>Tube</td><td>alu Ø25 × 1,5, L = 1 150 mm (260 mm derrière la main)</td></tr>
<tr><td>Avant-bras : rayon du berceau</td><td>46 mm (tour d'avant-bras ≈ 27 cm)</td></tr>
<tr><td>Jeux d'impression</td><td>0,3 mm logements · 0,2 mm colliers/tube · parois 2,4 mm</td></tr>
</table></div>
</div>
<p class="small">Esprit du Blueprint (Fig. 1 et Fig. 4 de <i>Ghalogram.pdf</i>) conservé : tenue type détecteur de métaux, appui-avant-bras, poignée avec bouton, calculateur et batterie en contrepoids, téléphone sur support, perche légère d'environ 1 m, tête de mesure articulée. Supprimés pour le MVP : caméra de profondeur, radar, ventilateur, anneau LED, Pi 5.</p>
</section>

<section id="usage">
<h2>2. L'utilisateur réel : portée, champ de vision, orientation, câbles, chaleur</h2>
<div class="grid2">
<div class="card"><h4>Hauteurs atteintes (opérateur 1,70 m, 900 mm de tube devant la main)</h4>
@@1@@
<p class="small">Bas de couronne (0,5 m) : perche inclinée vers le bas. Milieu (1–1,8 m) : bras le long du corps, perche de −10° à +30°. Haut (2–3 m) : bras levé. Un tube plus long gagne en portée haute mais tout le moment augmente ; 900 mm est le compromis retenu (réglable dans <code>params.py</code>).</p></div>
<div class="card"><h4>Champ de vision de la caméra v2.1 (62,2° × 48,8°)</h4>
<table><tr><th>Distance</th><th>Paysage (l × h)</th><th>Portrait (l × h)</th><th>Finesse</th><th>Orange Ø7 cm</th></tr>@@2@@</table>
<p class="small">Au balayage rapproché (30–50 cm) la caméra voit une « fenêtre » de 36–60 cm sur 27–45 cm, qu'elle soit en portrait ou en paysage. Pendant la marche, à 2–2,5 m du feuillage, le <b>portrait</b> couvre 2,4–3,0 m de hauteur : toute la couronne en une passe. D'où le choix de monter la caméra en portrait. La netteté à 30 cm est à vérifier (mise au point réglable à la main avec l'outil fourni avec la caméra).</p></div>
</div>
<div class="grid2">
<div class="card"><h4>Orientation : marche et balayage</h4>
<p>Tenue comme un détecteur, la perche pointe devant l'opérateur. <b>Marche</b> : la caméra doit regarder de côté (vers le rang) ; <b>balayage</b> : l'opérateur se tourne vers l'arbre et la caméra doit regarder dans l'axe de la perche. Le poignet, bloqué par l'appui-avant-bras, ne peut pas pivoter de 90°. La tête est donc montée sur une <b>charnière à axe vertical</b> (boulon M5 + écrou papillon, faces crantées tous les 15°) : 0° = balayage, 90° = marche, positions intermédiaires possibles. Cochez « Mode marche » dans les vues 3D pour le voir. Solution de repli sans charnière : caméra fixe à 90° et balayage « le long du rang ».</p></div>
<div class="card"><h4>Câbles, chaleur, poussière, démontage</h4>
<ul>
<li><b>Câbles :</b> tout passe DANS le tube (Ø22 intérieur) : nappe (16 mm à plat), câble USB-C, 2 fils du bouton. Entrée par l'extrémité arrière du tube (dans le boîtier poignée) ou par une lumière limée de 18 × 8 mm ; sortie par le bouchon fendu de la charnière. Rien ne pend : aucun accrochage.</li>
<li><b>Chaleur :</b> Pi 4 en enregistrement ≈ 4 W. Boîtier fermé au soleil → SoC 75–85 °C, bridage à 80 °C. Parades : couleur claire, fentes d'aération en dessous (ombre), dissipateur alu, et de préférence le Pi à l'ombre de l'avant-bras (B). Emplacement réservé pour un ventilateur 30 mm.</li>
<li><b>Poussière / chocs :</b> boîtiers fermés, fentes vers le bas, façade caméra remplaçable (2 g), lentille en retrait de 3 mm.</li>
<li><b>Montage / démontage :</b> colliers fendus à 2 vis M4 : tête, poignée, support téléphone et appui se montent sur le tube en 5 minutes. Transport : tête et support téléphone démontés, tube de 1,15 m (option : tube en deux parties de 60 cm avec manchon, voir questions).</li>
<li><b>Recharge :</b> prises du power bank face à une ouverture du boîtier : on branche le chargeur sans rien ouvrir. MicroSD : accessible en ôtant un couvercle (4 vis M3).</li>
</ul></div>
</div>
</section>

@@3@@
@@4@@
@@5@@

<section id="tetes">
<h2>Tête de mesure : compacte ou évolutive ?</h2>
<p>Les deux têtes se montent sur la même charnière et acceptent la même caméra. La version évolutive réserve, vides au départ, un anneau LED Ø50 mm (12 LED WS2812 autour de l'objectif), un ventilateur 40 × 40 × 10 mm et une IMU 21 × 16 mm (MPU-6050), avec leurs passages de fils.</p>
<div id="vH" class="card" style="padding:8px"></div>
<script>(window.__gv=window.__gv||[]).push(function(){GhaloViewer({el:'vH', parts:DATA.heads, aspect:0.5, view:'iso', isoDist:1.3});});</script>
<table><tr><th>Critère</th><th>Tête compacte</th><th>Tête évolutive</th></tr>
<tr><td>Extérieur (sans languette)</td><td>16 × 32 × 32 mm</td><td>28 × 88 × 108 mm</td></tr>
<tr><td>Masse imprimée + caméra</td><td>≈ 20 g</td><td>≈ 75 g (≈ 135 g une fois LED + ventilateur + IMU montés)</td></tr>
<tr><td>Moment au poignet (concept B)</td><td>1,4 N·m</td><td>1,9 N·m (2,5 équipée)</td></tr>
<tr><td>Pénétration dans le feuillage</td><td class="ok">excellente</td><td class="warn">tête de la taille d'une main</td></tr>
<tr><td>Impression</td><td>≈ 2 h</td><td>≈ 7 h, supports pour la grille</td></tr>
<tr><td>Ajout ultérieur LED / ventilateur / IMU</td><td>réimprimer une tête (2 h, 20 g)</td><td>sans réimpression ; fils déjà prévus (+5 fils dans le tube)</td></tr>
<tr><td>Avis</td><td class="ok">recommandée pour le MVP : le code source paramétrique permet de régénérer la tête évolutive plus tard</td><td>à choisir seulement si la LED ou l'IMU sont prévues avant la démo du 25/11</td></tr>
</table>
</section>

<section id="perche">
<h2>Perche : quel tube acheter ?</h2>
<p>Comparaison pour 1 150 mm de tube, charge défavorable de 135 g au bout de 900 mm (tête A + charnière). La flèche compte pour la précision du balayage et les vibrations à chaque pas.</p>
<table><tr><th>Tube</th><th>Masse (1,15 m)</th><th>Flèche</th><th>Prix indicatif</th><th>Remarques</th></tr>@@6@@</table>
<div class="card reco"><b>Recommandation : aluminium rond Ø25 × 1,5 mm</b> (alliage 6060/6063, le tube « de menuiserie alu » courant). Acheter une barre de 2 m : 1,15 m pour la canne, le reste pour un manchon de jonction ou une seconde canne. Couper à la scie à métaux, ébavurer, percer Ø4,2 mm aux points de fixation (tête, poignée). Si vous tenez au fer : Ø25 × 1 mm pour garder les mêmes pièces imprimées, +350 g et peinture antirouille.</div>
</section>

<section id="extras">
<h2>Pièces supplémentaires proposées</h2>
<table><tr><th>Pièce</th><th>Pourquoi</th><th>Prix</th><th>Imprimable ?</th><th>Statut</th></tr>
<tr><td>Nappe caméra 100 cm (et 30 ou 50 cm)</td><td>Concept B : Pi à la poignée. La 30–50 cm sert au concept C et de secours.</td><td>15–30 DT (ou 3–8 € import)</td><td>non</td><td class="warn">essentielle pour B, à commander tout de suite</td></tr>
<tr><td>Câble USB-A → USB-C 3 A court (0,5 m) ou 1 m, 20 AWG</td><td>Chute de tension sur 1 m de câble fin → sous-tension du Pi (éclair sur l'écran, redémarrages).</td><td>10–20 DT</td><td>non</td><td class="ok">essentielle</td></tr>
<tr><td>Dissipateurs alu (kit 3 pièces)</td><td>Pi 4 dans un boîtier fermé au soleil : gagne 5–10 °C, retarde le bridage.</td><td>5–12 DT</td><td>non</td><td class="ok">très utile</td></tr>
<tr><td>Ventilateur 30 mm 5 V (slot réservé)</td><td>Seulement si le Pi dépasse 75 °C en test ; consomme 0,5 W.</td><td>6–12 DT</td><td>non</td><td>option</td></tr>
<tr><td>Charnière à écrou papillon (M5 × 45 + écrou papillon + 2 rondelles)</td><td>Orientation 0°/90° de la tête (marche / balayage) sans outil.</td><td>2–3 DT</td><td>corps imprimé, boulon acheté</td><td class="ok">essentielle</td></tr>
<tr><td>Support téléphone de vélo/moto (pince 22–32 mm)</td><td>Se monte directement sur le tube Ø25, rotule, réglable 4,7–7". Plus rapide que d'imprimer et de régler des griffes.</td><td>15–35 DT</td><td>oui (version imprimée modélisée, 63 g)</td><td class="ok">recommandé d'acheter</td></tr>
<tr><td>Sangle velcro 25 mm</td><td>Retient l'avant-bras dans le berceau : la canne ne tombe pas quand on lâche la poignée pour toucher le téléphone.</td><td>3–5 DT</td><td>non</td><td class="ok">essentielle</td></tr>
<tr><td>Gaine spiralée / passe-fils imprimés</td><td>Portion de câble hors du tube (concept C, entrée du boîtier).</td><td>3–6 DT</td><td>oui</td><td>selon concept</td></tr>
<tr><td>Inserts laiton M3/M4 à chaud (ou écrous noyés)</td><td>Couvercles et colliers démontés souvent : le filet dans le PETG s'use.</td><td>0,3 DT pièce</td><td>écrous noyés en remplacement</td><td>utile</td></tr>
<tr><td>Mousse EVA 5 mm</td><td>Cale le power bank et le téléphone, amortit les chocs.</td><td>2–4 DT</td><td>non</td><td>utile</td></tr>
<tr><td>Interrupteur à glissière (option)</td><td>Couper l'alimentation du Pi sans débrancher ; sinon arrêt propre par appui long sur le bouton.</td><td>2 DT</td><td>non</td><td>option</td></tr>
<tr><td>Kit CSI → HDMI (secours de B)</td><td>Si la nappe de 1 m donne une image instable : éprouvé jusqu'à 3–5 m.</td><td>80–100 DT, 2–4 semaines</td><td>non</td><td>secours</td></tr>
</table>
</section>

<section id="comparatif">
<h2>Tableau comparatif et recommandation</h2>
<table><tr><th>Critère (5 = meilleur)</th><th>A — tête active</th><th>B — tête légère</th><th>C — Pi coulissant</th><th>Commentaire</th></tr>@@7@@</table>
<div class="card reco">
<h4 style="margin-top:0">Recommandation argumentée</h4>
<ol>
<li><b>Imprimer dès validation les pièces du concept B</b> (appui, poignée, boîtier poignée « Pi + power bank » et ses cavaliers, support téléphone si imprimé, bouchon-charnière, tête compacte et sa façade) : ≈ 430 g de PETG, ≈ 40 h d'impression. Ces pièces servent aussi au concept C.</li>
<li><b>Commander aujourd'hui une nappe 100 cm et une 50 cm</b> (deux fournisseurs si possible). Dès réception, tester la caméra sur 1 m à plat sur la table (<code>rpicam-hello</code> 10 minutes, 1080p) avant de monter.</li>
<li><b>Si la nappe 1 m fonctionne → B.</b> Si seule la 50 cm arrive → C avec le boîtier Pi à mi-perche (1 pièce de plus, 1 h 30). Si rien n'arrive avant le 18/11 → C avec la nappe de 15 cm, boîtier Pi collé à la tête : la canne est plus lourde du nez mais complète et démontrable.</li>
<li><b>Ne pas construire A</b> : il n'apporte que l'absence d'achat de nappe, que C couvre déjà, et il place la pièce la plus chère dans la zone qui prend les coups.</li>
</ol>
<p>Pourquoi B d'abord : c'est le seul concept dont le moment au poignet (1,4 N·m) est comparable à un détecteur de métaux de loisir (1–1,5 N·m) : une mesure d'une heure reste confortable, et le balayage à 30–50 cm se fait avec une tête de 18 g, donc précis. Le Pi, la carte microSD, le power bank et le bouton sont réunis sous l'avant-bras, à l'ombre : recharge, dépannage et arrêt propre se font sans toucher à la tête.</p>
</div>
</section>

<section id="mesures">
<h2>À mesurer au pied à coulisse (à me renvoyer)</h2>
<table class="mesure"><tr><th>Objet</th><th>Cote</th><th>Valeur supposée</th><th>Mesurée</th></tr>
<tr><td>Power bank</td><td>longueur × largeur × épaisseur ; côté des prises ; position de la prise USB-A (sortie) et USB-C/micro-USB (entrée) sur ce côté ; emplacement du bouton et des LED</td><td>92 × 60 × 15, prises sur le petit côté</td><td>…</td></tr>
<tr><td>Power bank</td><td>inscription de la sortie (« Output 5V ⎓ … A »), masse</td><td>2,1 A ? 115 g</td><td>…</td></tr>
<tr><td>Bouton</td><td>hauteur totale corps + capuchon ; côté du capuchon ; hauteur du corps seul ; écartement des pattes</td><td>12,8 ; 12,2 ; 7,3 ; 12,5 × 5,0</td><td>…</td></tr>
<tr><td>Téléphone (de l'opérateur de la démo)</td><td>longueur × largeur × épaisseur (avec coque), masse</td><td>160 × 75 × 8,5, 190 g</td><td>…</td></tr>
<tr><td>Tube acheté</td><td>diamètre extérieur réel, épaisseur, rectitude (rouler sur une table)</td><td>25,0 × 1,5</td><td>…</td></tr>
<tr><td>Nappe caméra</td><td>longueur réelle, largeur (16 mm ?) ; nappe longue : longueur et sens des contacts aux deux bouts</td><td>150 × 16</td><td>…</td></tr>
<tr><td>Opérateur</td><td>tour d'avant-bras à 5 cm sous le coude ; distance poignet → coude ; main dominante</td><td>27 cm ; 26 cm ; droite</td><td>…</td></tr>
<tr><td>Imprimante</td><td>modèle, volume réel, buse, matériaux disponibles (PETG ? PLA ? ASA ?), caisson fermé ?</td><td>180³, 0,4 mm, PETG</td><td>…</td></tr>
<tr><td>Dissipateur</td><td>hauteur du dissipateur acheté</td><td>12 mm</td><td>…</td></tr>
<tr><td>Camera v2.1</td><td>épaisseur totale PCB + objectif (contrôle : ≈ 9 mm)</td><td>9</td><td>…</td></tr>
</table>
</section>

<section id="questions">
<h2>Questions pour trancher (réponses courtes suffisent)</h2>
<div class="q"><b>Q1. Concept à finaliser ?</b> (a) B, avec C en secours — recommandé · (b) C directement · (c) A · (d) autre combinaison : précisez.</div>
<div class="q"><b>Q2. Perche ?</b> (a) alu Ø25 × 1,5 — recommandé · (b) acier Ø25 × 1 (mêmes pièces, +350 g) · (c) perche télescopique alu de peintre (câbles à l'extérieur) · (d) vous avez déjà un tube : donnez Ø ext. et épaisseur.</div>
<div class="q"><b>Q3. Longueur devant la main ?</b> (a) 900 mm — recommandé · (b) 800 mm (plus maniable, portée haute 2,8 m) · (c) 1 000 mm (portée 3,0 m, +15 % de moment).</div>
<div class="q"><b>Q4. Tube démontable pour le transport ?</b> (a) non, un seul tube de 1,15 m — recommandé pour la fiabilité · (b) oui, deux tronçons + manchon alu avec goupille (nappe à déconnecter à chaque fois).</div>
<div class="q"><b>Q5. Support téléphone ?</b> (a) acheter un support vélo à pince — recommandé · (b) l'imprimer (griffes réglables 65–85 mm, modélisé) · (c) les deux (imprimé en secours).</div>
<div class="q"><b>Q6. Tête ?</b> (a) compacte — recommandé · (b) évolutive (LED / ventilateur / IMU réservés).</div>
<div class="q"><b>Q7. Charnière de tête ?</b> (a) oui, écrou papillon 0°/90° crantée — recommandé · (b) non, caméra fixe à 90° (balayage le long du rang) · (c) fixe à 45° (compromis).</div>
<div class="q"><b>Q8. Main dominante de l'opérateur ?</b> (a) droite (bouton à gauche du collier, sous le pouce) — hypothèse actuelle · (b) gauche · (c) bouton au centre, utilisable des deux mains.</div>
<div class="q"><b>Q9. Matériau disponible ?</b> (a) PETG — recommandé · (b) PLA seulement (acceptable pour la démo de novembre, à éviter l'été) · (c) ASA / ABS (imprimante fermée).</div>
<div class="q"><b>Q10. Nappe longue :</b> pouvez-vous commander cette semaine une nappe 100 cm + une 50 cm (local ou import) ? (a) oui · (b) non → je finalise C avec la nappe de 15 cm.</div>
<div class="q"><b>Q11. Sortie du power bank :</b> que dit l'étiquette ? (a) ⩾ 2,4 A · (b) 2,0–2,1 A · (c) 1 A ou inconnu → prévoir un power bank 2,4 A (30–45 DT).</div>
<div class="q"><b>Q12. Second bouton (arrêt / annuler) ou LED témoin sur la poignée ?</b> (a) un seul bouton (appui long = arrêt) — recommandé · (b) deux boutons · (c) bouton + LED.</div>
</section>

<section id="sources">
<h2>Sources</h2>
<ul class="small">
<li>Raspberry Pi 4 Model B, plan mécanique officiel : datasheets.raspberrypi.com/rpi4/raspberry-pi-4-mechanical-drawing.pdf (85 × 56, trous Ø2,7 sur 58 × 49, positions des connecteurs).</li>
<li>Camera Module v2.1, plan mécanique officiel RPI-CAM-V2_1 : datasheets.raspberrypi.com/camera/camera-module-2-mechanical-drawing.pdf (25 × 23,862, trous Ø2,2 sur 21 × 12,5, centre optique à 9,462 du bord).</li>
<li>Spécifications caméra (IMX219, 62,2° × 48,8°, 3,04 mm, focus 10 cm → ∞, 3 g) : raspberrypi.com/documentation/accessories/camera.html</li>
<li>Alimentation Pi 4 : bloc officiel 5,1 V / 3 A ; minimum 5 V / 2 A sans périphériques (raspberrypi.com, guides d'achat) ; mesures de consommation Pi 4B (idle ≈ 0,6 A, vidéo caméra ≈ 0,7–0,9 A) : raspi.tv/2019/how-much-power-does-the-pi4b-use-power-measurements</li>
<li>Longueur de nappe CSI : Raspberry Pi ne garantit pas au-delà de la nappe fournie (MagPi, « THine cable extension kit ») ; retours terrain 50 cm–1 m sur forums Raspberry Pi / element14 ; kit CSI→HDMI Arducam donné pour 3–5 m (arducam.com).</li>
<li>Boutons 12 × 12 : fiches Omron B3F-4xxx, C&K PTS125, TC-1212 (empreinte 12,5 × 5,0 mm, hauteurs 4,3–12 mm).</li>
<li>Matériaux d'impression en extérieur (PLA ≈ 55 °C, PETG HDT 62–70 °C / Tg ≈ 80 °C, ASA HDT ≈ 92 °C, UV) : guides Sovol, JLC3DP, Qidi, 3DJake.</li>
<li>Prix tunisiens relevés le 10/11/2026 : power banks 5000 mAh 12–39 DT (Spacenet, Tunisianet, Primini) ; autres prix : estimations à vérifier en magasin.</li>
<li>Blueprint Phase 2.1 <i>Ghalogram.pdf</i>, Fig. 1 (canne) et Fig. 4 (vue éclatée de la tête).</li>
</ul>
</section>
<footer>Généré par <code>cad/build_concepts.py</code> + <code>cad/make_concepts_html.py</code> (CadQuery 2.8, modèles paramétriques dans <code>cad/params.py</code>). Les masses des pièces imprimées sont calculées depuis les volumes CAO (PETG 1,27 g/cm³, coefficient de remplissage), celles des composants achetés depuis les fiches ou des valeurs typiques marquées « à mesurer ».</footer>
</div>
<script>const DATA = @@8@@;</script>
<script>@@9@@</script>
<script>(window.__gv||[]).forEach(function(f){try{f();}catch(e){console.error(e);}});</script>
</body></html>
"""
ARGS = [css, reach_svg(), fov_rows, concept_section("A"), concept_section("B"), concept_section("C"), pole_rows, score_rows,
        json.dumps(data, ensure_ascii=False), viewer_js]
for i, a in enumerate(ARGS):
    html = html.replace("@@%d@@" % i, a)

out = os.path.join(ROOT, "designs", "ghalogram_canne_concepts.html")
open(out, "w", encoding="utf-8").write(html)
print("écrit", out, round(os.path.getsize(out) / 1e6, 2), "Mo")
