# -*- coding: utf-8 -*-
"""Visserie et boulons de la canne A2 retenue : liste d'achat + vue 3D avec chaque vis à sa place.
Usage : python cad/build_visserie.py  ->  designs/ghalogram_canne_visserie.html
Les vis sont modélisées ici (la CAO des pièces imprimées n'a pas encore tous les trous) : voir 'indicatif' dans la page."""
import functools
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
import printed_parts as PP
import hinge_index as HI
import build_concepts as B
import build_heads_A2 as H
import build_A2_retenue as R

# ------------------------------------------------------------------ primitives de vis
SZ = {"M2": dict(d=2.0, hd=3.8, hh=1.4, af=4.0, m=1.6), "M2.5": dict(d=2.5, hd=4.7, hh=1.7, af=5.0, m=2.0),
      "M3": dict(d=3.0, hd=5.5, hh=3.0, af=5.5, m=2.4), "M4": dict(d=4.0, hd=7.0, hh=4.0, af=7.0, m=3.2),
      "M5": dict(d=5.0, hd=8.5, hh=5.0, af=8.0, m=4.0)}
COL = {"M2": "#e8590c", "M2.5": "#d6336c", "M3": "#1c7ed6", "M4": "#2f9e44", "M5": "#7048e8", "pin": "#e03131", "boss": "#868e96"}


def lighten(h, k=0.45):
    r, g, b = (int(h[i:i + 2], 16) for i in (1, 3, 5))
    return "#%02x%02x%02x" % tuple(int(c + (255 - c) * k) for c in (r, g, b))


def unit(d):
    l = math.sqrt(sum(c * c for c in d))
    return tuple(c / l for c in d)


def orient(s, d):
    """s est construit avec l'axe de la vis vers -Z ; on l'oriente vers d."""
    d = unit(d)
    dot = -d[2]
    if dot > 0.99999:
        return s
    if dot < -0.99999:
        return s.rotate((0, 0, 0), (1, 0, 0), 180)
    return s.rotate((0, 0, 0), (d[1], -d[0], 0.0), math.degrees(math.acos(dot)))


def screw(sz, L, pos, d, hexhead=False):
    """Vis : tête posée en pos, tige de longueur L vers la direction d."""
    s = SZ[sz]
    sh = cq.Workplane("XY").circle(s["d"] / 2).extrude(-L)
    hd = (cq.Workplane("XY").polygon(6, s["af"] / math.cos(math.pi / 6)).extrude(s["hh"]) if hexhead
          else cq.Workplane("XY").circle(s["hd"] / 2).extrude(s["hh"]))
    return orient(sh.union(hd), d).translate(pos)


def nut(sz, pos, d):
    """Écrou : face de contact en pos, s'étend vers d."""
    s = SZ[sz]
    n = cq.Workplane("XY").polygon(6, s["af"] / math.cos(math.pi / 6)).extrude(-s["m"])
    return orient(n, d).translate(pos)


def fuse(lst):
    return functools.reduce(lambda a, b: a.union(b), lst)


# ------------------------------------------------------------------ catalogue des groupes de vis
GROUPS = []      # un dict par ligne du tableau
PARTS = []       # un B.Part par groupe (vis) ou (écrous)
EXPL = {}


def add(key, zone, title, spec, qty, where, size, screws, nuts=None, ex_s=(0, 0, 0), ex_n=(0, 0, 0), cam=None,
        note="", color=None, nuts_label="écrous"):
    col = color or COL[size]
    keys = [key]
    PARTS.append(B.Part(key, "%s — %s" % (title, spec), fuse(screws), col, mass=0, kind="fix", explode=ex_s))
    if nuts:
        PARTS.append(B.Part(key + "_n", "%s : %s" % (title, nuts_label), fuse(nuts), lighten(col), mass=0, kind="fix",
                            explode=ex_n))
        keys.append(key + "_n")
    GROUPS.append(dict(key=key, zone=zone, title=title, spec=spec, qty=qty, where=where, size=size, keys=keys, cam=cam,
                       note=note, nut=bool(nuts)))


def cam(tgt, dist, az, el):
    return dict(tgt=[round(c, 1) for c in tgt], dist=dist, az=az, el=el)


def build_fasteners():
    hx, px = P.HEAD_X, PP.PIVOT_X
    zt = PP.TONGUE_W / 2 + HI.GAP + HI.EAR_T                       # dessus de l'oreille haute (15,5)
    RC = PP.R_COLLAR
    ear_off = RC - 1.0                                            # centre des oreilles de collier
    ear_h = 4.5
    yb = RC + 0.5                                                 # trous des oreilles à y = ± 17,2
    Z_ = "Zone 1 · Charnière", "Zone 2 · Tête", "Zone 3 · Boîtier électronique", "Zone 4 · Poignée, appui-avant-bras et tube"
    z1, z2, z3, z4 = Z_

    # ---------------- Zone 1 : charnière (géométrie exacte reprise de hinge_index.py)
    add("m5", z1, "Boulon de l'axe de charnière", "M5 × 40 + rondelle", 1,
        "Axe vertical en bout de tube : traverse l'oreille haute, la languette et l'oreille basse.", "M5",
        [HI.bolt()], ex_s=(0, 0, 80), cam=cam((px, 0, 0), 150, 0.9, 0.5),
        note="45 mm convient aussi (d'autres pages du projet disent M5 × 45).")
    add("m5n", z1, "Écrou frein (nylstop)", "M5", 1, "Sous l'oreille basse : serré une fois à la clé, supprime le jeu.", "M5",
        [HI.wing_nut()], ex_s=(0, 0, -70), cam=cam((px, 0, -10), 150, 0.9, -0.3))
    add("goupille", z1, "Goupille d'indexation + cordelette", "Ø4 × 34 à 40, à anneau", 1,
        "Trou arrière des oreilles et de la languette : verrouille la tête à 0° ou 90°. Attachée à l'œillet par la cordelette.",
        "pin", [HI.index_pin().union(HI.lanyard())], ex_s=(0, 0, 80), cam=cam((px - 10, 0, 5), 150, 0.9, 0.5),
        note="À défaut : tige Ø4 coupée à longueur + anneau de porte-clés.", color=COL["pin"])
    dx, dy = 0.0, -HI.IDX_R
    add("planb", z1, "Boulon du plan B (tête bloquée)", "M4 × 40 + écrou", 1,
        "2e trou aligné (côté droit à 0°) : gardé dans la poche, posé seulement si la rotation gêne sur le terrain.", "M4",
        [screw("M4", 40, (px + dx, dy, zt), (0, 0, -1), hexhead=True)],
        [nut("M4", (px + dx, dy, -zt), (0, 0, -1))], ex_s=(0, 0, 80), ex_n=(0, 0, -60),
        cam=cam((px, -5, 0), 150, 0.6, 0.35), note="Optionnel (plan B).")
    xs = PP.head_a_x0() - HI.SOCK_D / 2
    yo = HI.SOCK_IN + HI.SOCK_T
    Lt = round(2 * yo + 2.5)
    add("m3t", z1, "Vis de la languette de charnière", "M3 × %d + écrou" % (30 if 26 <= Lt <= 34 else Lt), 1,
        "Traverse les 2 joues à l'arrière de la tête et le bras de la languette (vis horizontale, sens Y).", "M3",
        [screw("M3", 2 * yo + 2.5, (xs, yo, 0), (0, -1, 0))], [nut("M3", (xs, -yo, 0), (0, -1, 0))],
        ex_s=(0, 70, 0), ex_n=(0, -60, 0), cam=cam((xs, 0, 0), 160, 1.3, 0.3))

    # ---------------- Zone 2 : tête
    xf = PP.head_a_front_inner_x()
    xb = xf + P.WALL
    yc, zc = PP.CAM_LENS_OFF_Y, PP.head_a_cam_z()
    u0, v0 = P.CAM_LENS_UV
    pts = [(yc + (u - u0), zc + (v - v0)) for (u, v) in P.CAM_HOLES]
    add("m2cam", z2, "Caméra Pi v2.1 sur la façade", "M2 × 6 + écrou M2", 4,
        "4 trous de la caméra (portrait) : vis posées depuis l'extérieur de la façade, écrous derrière le circuit imprimé.",
        "M2", [screw("M2", 6, (xb, y, z), (-1, 0, 0)) for (y, z) in pts],
        [nut("M2", (xf - P.CAM_T, y, z), (-1, 0, 0)) for (y, z) in pts], ex_s=(70, 0, 0), ex_n=(-50, 0, 0),
        cam=cam((xb, yc, zc), 120, 0.55, 0.25))
    ry, rz = H.RADAR_Y, H.RADAR_Z
    add("m2rad", z2, "Trappe du logement radar", "M2 × 6 (vis à plastique)", 2,
        "2 trous de la trappe rouge (au-dessus et au-dessous de l'ouverture) : vissées dans la paroi imprimée.", "M2",
        [screw("M2", 6, (xb + 2.0, ry, rz + dz), (-1, 0, 0)) for dz in (-13.5, 13.5)], ex_s=(70, 0, 0),
        cam=cam((xb, ry, rz), 120, 0.55, 0.25))
    sx, sy = H.soc_xy()
    z_top = PP.head_a_floor_z() + PP.HEAD_A_INNER[2]
    fp = [(sx + a * 12.0, sy + b * 12.0) for a in (-1, 1) for b in (-1, 1)]
    add("m3fan", z2, "Ventilateur 30 mm sous le couvercle", "M3 × 14 + écrou M3", 4,
        "4 trous du ventilateur (entraxe 24 mm) : vis posées par le dessus du couvercle, écrous sous le ventilateur.", "M3",
        [screw("M3", 14, (x, y, z_top + P.WALL), (0, 0, -1)) for (x, y) in fp],
        [nut("M3", (x, y, z_top - 7.0), (0, 0, -1)) for (x, y) in fp], ex_s=(0, 0, 80), ex_n=(0, 0, -60),
        cam=cam((sx, sy, z_top), 150, 0.7, 0.85))
    tx, ty, tz = PP.head_a_x0() + P.WALL + 89.5, PP.PI_Y_HEAD, PP.head_a_floor_z() + 2.0
    hp = [(tx - a, ty - b) for (a, b) in P.PI_HOLES]
    add("m25pi", z2, "Raspberry Pi 4 sur le fond du boîtier", "M2.5 × 6 (vis à plastique)", 4,
        "4 trous de fixation du Pi : vis dans 4 bossages imprimés de 2 mm sous la carte. INDICATIF : bossages à ajouter à la CAO.",
        "M2.5", [screw("M2.5", 6, (x, y, tz + P.PI_T), (0, 0, -1)) for (x, y) in hp], ex_s=(0, 0, 70),
        cam=cam((tx - 42, ty - 28, tz), 190, 0.8, 1.0), note="Indicatif : la CAO n'a pas encore les bossages.")
    add("boss", z2, "Bossages du Pi (à imprimer avec le boîtier)", "Ø5 × 2 mm", 4,
        "Pièce imprimée, pas à acheter. Montrée pour situer les 4 vis du Pi.", "M2.5",
        [cq.Workplane("XY").circle(2.5).extrude(2.0).translate((x, y, tz - 2.0)) for (x, y) in hp], ex_s=(0, 0, 0),
        cam=cam((tx - 42, ty - 28, tz), 190, 0.8, 1.0), color=COL["boss"])

    # ---------------- Zone 3 : boîtier électronique
    bx = P.BOX_GRIP_X
    ix = P.PB_L + 4
    zi = PP.ebox_interior_top()
    caps = [(bx + a * (ix / 2 - 10), b * yb) for a in (-1, 1) for b in (-1, 1)]
    add("m4box", z3, "Cavaliers de serrage du boîtier sur le tube", "M4 × 30 + écrou M4", 4,
        "2 cavaliers × 2 vis, posées par le haut (tête sur l'oreille du cavalier), écrous à l'intérieur du boîtier, sous sa paroi haute.",
        "M4", [screw("M4", 30, (x, y, 8.0), (0, 0, -1)) for (x, y) in caps],
        [nut("M4", (x, y, zi), (0, 0, -1)) for (x, y) in caps], ex_s=(0, 0, 90), ex_n=(0, 0, -50),
        cam=cam((bx, 0, -5), 250, 0.8, 0.55),
        note="Les écrous ne laissent que ~2 mm de jeu avec la power bank : prévoir une poche d'écrou dans la selle.")
    ox, oy = ix + 2 * P.WALL, P.PB_W + 4 + 2 * P.WALL
    lid_z = -(PP.R_TUBE + 1.0) - 2 * P.WALL - (P.PB_T + 4)       # dessous du couvercle
    cl = [(bx + a * (ox / 2 - 3.0), b * (oy / 2 - 3.0)) for a in (-1, 1) for b in (-1, 1)]
    add("m3lid", z3, "Couvercle du boîtier", "M3 × 10", 4,
        "4 coins, posées par le dessous. INDICATIF : la CAO n'a pas encore les trous ni les bossages d'angle.", "M3",
        [screw("M3", 10, (x, y, lid_z), (0, 0, 1)) for (x, y) in cl], ex_s=(0, 0, -70),
        cam=cam((bx, 0, -30), 260, 0.8, -0.6), note="Indicatif : bossages d'angle à ajouter à la CAO.")

    # ---------------- Zone 4 : colliers et tube
    def collar_bolts(key, title, x, spec_where, dirn, cam_):
        # dirn = -1 : oreilles sous le tube (tête dessous), +1 : oreilles au-dessus (tête dessus)
        zh = dirn * (ear_off + ear_h)           # face extérieure de l'oreille
        zn = dirn * (ear_off - ear_h)           # face intérieure (côté tube)
        d = (0, 0, -dirn)
        add(key, z4, title, "M4 × 16 + écrou M4", 2, spec_where, "M4",
            [screw("M4", 16, (x, s * yb, zh), d) for s in (-1, 1)], [nut("M4", (x, s * yb, zn), d) for s in (-1, 1)],
            ex_s=(0, 0, dirn * 70), ex_n=(0, 0, -dirn * 50), cam=cam_)

    collar_bolts("m4grip", "Collier de la poignée", R.A2.GRIP_X,
                 "2 oreilles sous le tube : tête dessous, écrou entre l'oreille et le tube.", -1,
                 cam((R.A2.GRIP_X, 0, -10), 170, 0.8, -0.35))
    collar_bolts("m4cuff", "Collier de l'appui-avant-bras", P.CUFF_X,
                 "2 oreilles sous le tube : tête dessous, écrou entre l'oreille et le tube.", -1,
                 cam((P.CUFF_X, 0, -10), 190, 0.8, -0.35))
    collar_bolts("m4guide", "Collier passe-câble (fente avant)", HI.slot_center_x(),
                 "2 oreilles au-dessus du tube : tête dessus, écrou sous l'oreille.", 1,
                 cam((HI.slot_center_x(), 0, 12), 170, 0.8, 0.5))
    add("m4plug", z4, "Bouchon de tube (fourche)", "M4 × 30 + écrou M4", 1,
        "Vis verticale qui traverse le tube et le bouchon, à 25 mm du bout. Percer le tube en Ø4,5 (2 parois).", "M4",
        [screw("M4", 30, (hx - 25, 0, PP.R_TUBE), (0, 0, -1))], [nut("M4", (hx - 25, 0, -PP.R_TUBE), (0, 0, -1))],
        ex_s=(0, 0, 90), ex_n=(0, 0, -60), cam=cam((hx - 25, 0, 0), 190, 0.9, 0.4))


def context_parts():
    """Pièces du projet affichées en transparence : le décor des vis."""
    parts = R.assembly()
    keep = {"tube", "grip", "cuff", "ebox", "ebox_lid", "caps", "powerbank", "yoke", "head_a", "head_a_lid", "pi",
            "heatsink", "camera", "fan", "trap", "tongue"}
    out = []
    for p in parts:
        if p.key not in keep:
            continue
        p.explode = (0, 0, 0)
        p.group = "body"
        p.ghost = p.key not in ("pi", "camera", "fan", "heatsink")
        out.append(p)
    guide = B.Part("collar_c", "Collier passe-câble + bras + anneau (1 pièce)", HI.cable_guide(HI.GUIDE_FZ, (0.0, 0.0, -1.0)),
                   "#16a085", mass=0)
    guide.ghost = True
    out.append(guide)
    return out


def main():
    ctx = context_parts()
    build_fasteners()
    allp = ctx + PARTS
    js = []
    for p in allp:
        tol = (0.04, 0.3) if p.kind == "fix" else (0.3, 0.4)
        js.append(dict(key=p.key, label=p.label, color=p.color, group=p.group, kind=p.kind, mass=0,
                       explode=list(p.explode), bbox=[round(b, 1) for b in p.bbox], mesh=p.mesh_b64(*tol),
                       ghost=bool(getattr(p, "ghost", False))))
    style = re.search(r"<style>.*?</style>", open(os.path.join(ROOT, "designs", "ghalogram_canne_tetes_A2.html"), encoding="utf-8").read(),
                      re.S).group(0)
    viewer = open(os.path.join(HERE, "viewer.js"), encoding="utf-8").read()
    ends = "return { redraw: req, setView: v => { views[v] && views[v](); req(); } };"
    assert ends in viewer
    viewer = viewer.replace(ends, """return { redraw: req, setView: v => { views[v] && views[v](); req(); },
      setCam: c => { Object.assign(cam, c); if (c.tgt) cam.tgt = c.tgt.slice(); req(); },
      setExplode: v => { explode = v; root.querySelector('.gv-explode').value = Math.round(v * 100); req(); },
      flash: keys => { items.forEach(it => { if (keys.includes(it.p.key)) { it.visible = true; if (it.cb) it.cb.checked = true;
          it.color = hex(it.p.color).map(c => Math.min(1, c * 1.5 + 0.25)); } }); req();
        setTimeout(() => { items.forEach(it => { it.color = hex(it.p.color); }); req(); }, 2200); } };""")
    a = "const names = { cable:"
    assert a in viewer
    viewer = viewer.replace(a, "const names = { fix: 'Visserie et boulons', cable:")
    b = "for (const k of ['cable', 'print', 'buy', 'future', 'human'])"
    assert b in viewer
    viewer = viewer.replace(b, "for (const k of ['fix', 'cable', 'print', 'buy', 'future', 'human'])")
    # ghost : le visionneuse lit p.ghost
    css = """<style>
.chips{display:flex;flex-wrap:wrap;gap:8px;margin:8px 0}.chip{display:inline-flex;align-items:center;gap:6px;border:1px solid var(--line);border-radius:999px;padding:3px 10px;font-size:13px;background:var(--card)}
.chip i{width:12px;height:12px;border-radius:50%;display:inline-block}
.zonebtn{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0}.zonebtn button,.row-btn button{font-size:13px;padding:4px 10px;border:1px solid var(--line);border-radius:6px;background:var(--soft);color:var(--ink);cursor:pointer}
.zonebtn button:hover,.row-btn button:hover{border-color:var(--accent)}
.row-btn{white-space:nowrap}.row-btn button{margin:1px 0}
td.ck{width:34px;text-align:center}input[type=checkbox]{width:18px;height:18px}
tr.done td{opacity:.55}.sw{display:inline-block;width:12px;height:12px;border-radius:50%;margin-right:6px;vertical-align:-1px}
.warn{border-left:4px solid var(--alt);background:var(--altbg);padding:8px 12px;border-radius:8px;margin:8px 0}
.num{font-variant-numeric:tabular-nums;text-align:right}
</style>"""
    style = style.replace("</style>", css[len("<style>"):])
    # ---- tableaux
    zones = []
    for g in GROUPS:
        if g["zone"] not in zones:
            zones.append(g["zone"])
    rows = []
    for z in zones:
        rows.append('<tr><th colspan="5">%s</th></tr>' % z)
        for i, g in enumerate(GROUPS):
            if g["zone"] != z:
                continue
            qty = "—" if g["key"] == "boss" else "%d" % g["qty"]
            note = ('<br><span class="small">%s</span>' % g["note"]) if g["note"] else ""
            rows.append('<tr><td><span class="sw" style="background:%s"></span><b>%s</b><br><span class="small">%s</span>%s</td>'
                        '<td>%s</td><td class="num">%s</td><td>%s</td><td class="row-btn"><button onclick="go(%d,0)">Voir en place</button><br>'
                        '<button onclick="go(%d,0.7)">Voir sorti</button></td></tr>'
                        % (COL[g["size"]] if g["key"] != "goupille" else COL["pin"], g["title"], g["where"], note, g["spec"], qty,
                           "oui" if g["nut"] else ("—" if g["key"] != "boss" else "imprimé"), i, i))
    zone_rows = "".join(rows)
    bom = [  # (id, désignation, utilisé, à acheter, où)
        ("m2", "Vis M2 × 6 (ou vis à plastique M2 × 6)", 6, 10, "caméra (4) + trappe radar (2)"),
        ("m2n", "Écrou M2", 4, 6, "caméra"),
        ("m25", "Vis M2.5 × 6 (de préférence à plastique)", 4, 8, "Raspberry Pi 4"),
        ("m3a", "Vis M3 × 10", 4, 6, "couvercle du boîtier (indicatif)"),
        ("m3b", "Vis M3 × 14", 4, 6, "ventilateur 30 mm"),
        ("m3c", "Vis M3 × 30", 1, 2, "languette de charnière"),
        ("m3n", "Écrou M3", 5, 8, "ventilateur (4) + languette (1)"),
        ("m4a", "Vis M4 × 16", 6, 10, "colliers poignée (2), appui-avant-bras (2), passe-câble (2)"),
        ("m4b", "Vis M4 × 30", 5, 8, "cavaliers du boîtier (4) + bouchon de tube (1)"),
        ("m4c", "Boulon M4 × 40", 1, 2, "plan B (tête bloquée)"),
        ("m4n", "Écrou M4", 12, 16, "tous les M4"),
        ("m5", "Boulon M5 × 40 (ou 45)", 1, 2, "axe de la charnière"),
        ("m5r", "Rondelle M5", 1, 2, "sous la tête du boulon M5"),
        ("m5n", "Écrou frein (nylstop) M5", 1, 2, "axe de la charnière"),
        ("gp", "Goupille Ø4 × 34-40 à anneau", 1, 2, "indexation 0° / 90° (ou tige Ø4 + anneau porte-clés)"),
        ("cord", "Cordelette 20 cm", 1, 1, "goupille retenue à la fourche"),
    ]
    bom_rows = "".join('<tr id="r_%s"><td class="ck"><input type="checkbox" data-id="%s"></td><td>%s</td><td class="num">%d</td>'
                       '<td class="num"><b>%d</b></td><td>%s</td></tr>' % (i, i, d, u, a, w) for (i, d, u, a, w) in bom)
    chips = "".join('<span class="chip"><i style="background:%s"></i>%s</span>' % (COL[s], s) for s in ("M2", "M2.5", "M3", "M4", "M5")) \
        + '<span class="chip"><i style="background:%s"></i>goupille</span>' % COL["pin"] \
        + '<span class="chip"><i style="background:#e9b6a3"></i>teinte claire = écrous</span>' \
        + '<span class="chip"><i style="background:%s"></i>bossage imprimé</span>' % COL["boss"]
    presets = [dict(label="Canne entière", cam=dict(az=0.6, el=0.42, dist=950, tgt=[420, 0, 0])),
               dict(label="Zone 1 · Charnière", cam=dict(az=0.9, el=0.5, dist=210, tgt=[PP.PIVOT_X, 0, 0])),
               dict(label="Zone 2 · Tête", cam=dict(az=0.65, el=0.45, dist=320, tgt=[990, 0, -2])),
               dict(label="Zone 3 · Boîtier", cam=dict(az=0.8, el=0.55, dist=330, tgt=[P.BOX_GRIP_X, 0, -10])),
               dict(label="Zone 4 · Poignée", cam=dict(az=0.8, el=-0.3, dist=240, tgt=[-60, 0, -10])),
               dict(label="Zone 4 · Tube avant", cam=dict(az=0.9, el=0.35, dist=330, tgt=[860, 0, 0]))]
    total_screws = sum(g["qty"] for g in GROUPS if g["key"] not in ("boss", "m5n", "goupille"))
    html = open(os.path.join(HERE, "visserie_template.html"), encoding="utf-8").read()
    rep = {"@@STYLE@@": style, "@@CHIPS@@": chips, "@@ZONEROWS@@": zone_rows, "@@BOMROWS@@": bom_rows,
           "@@PARTS@@": json.dumps(js), "@@VIEWER@@": viewer, "@@PRESETS@@": json.dumps(presets),
           "@@GROUPS@@": json.dumps([dict(keys=g["keys"], cam=g["cam"], title=g["title"]) for g in GROUPS]),
           "@@NSCREWS@@": str(total_screws), "@@NREF@@": str(len(bom))}
    for k, v in rep.items():
        html = html.replace(k, v)
    out = os.path.join(ROOT, "designs", "ghalogram_canne_visserie.html")
    open(out, "w", encoding="utf-8").write(html)
    print("%d vis/boulons, %d références, écrit %s (%.2f Mo)" % (total_screws, len(bom), out, os.path.getsize(out) / 1e6))
    for g in GROUPS:
        print("  %-8s %-45s %s x%d" % (g["key"], g["title"][:45], g["spec"], g["qty"]))


if __name__ == "__main__":
    main()
