# -*- coding: utf-8 -*-
"""ÉTUDE DU CÂBLAGE (calculs) :
  1. Ports du Pi réellement utilisés : adaptateur USB-C coudé, connecteurs Dupont sur les broches, ventilateur, nappe -> jeux mesurés.
  2. Boucle de câble à travers la charnière : simulation de -90° à +90°, longueur, rayon de courbure, distance aux pièces.
Usage : python cad/etude_cablage.py  ->  cad/out/etude_cablage.json + ghalogram_canne_etude_cablage.html"""
import json
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, HERE)
import cadquery as cq
import numpy as np
import params as P
import components as C
import printed_parts as PP
import hinge_index as HI
HI.apply()
import build_concepts as B
import build_heads_A2 as H

R_BUNDLE = 3.5          # faisceau USB + 4 fils sous gaine Ø7
R_USB, R_WIRE = 2.2, 1.5
MIN_GAP = 3.0           # jeu visé entre le faisceau et toute pièce (mm)
MIN_BEND = 16.0         # rayon de courbure minimal visé : 4 × Ø du câble USB (4 mm), usage quasi statique


# ============================================================== géométrie de la tête (d)
def head_parts():
    head = H.variant_a(radar=True, led=False)
    inner = PP.HEAD_A_INNER
    head.append(B.Part("tongue", "Languette", HI.tongue_sep(), "#1f5f99", group="head"))
    head.append(B.Part("tscrew", "Vis M3 languette", HI.tongue_screw(), B.COL["bolt"], mass=2, kind="buy", group="head"))
    return head, inner


def pi_g(xl, yl, zl):
    """Repère local du Pi (coin USB-C, X le long des 85 mm) -> global (Pi tourné de 180° dans la tête)."""
    x0, zf = PP.head_a_x0(), PP.head_a_floor_z()
    return (x0 + P.WALL + 89.5 - xl, PP.PI_Y_HEAD - yl, zf + 2.0 + zl)


def gbox(xl0, xl1, yl0, yl1, zl0, zl1):
    a, b = pi_g(xl0, yl0, zl0), pi_g(xl1, yl1, zl1)
    lo = [min(a[i], b[i]) for i in range(3)]
    hi = [max(a[i], b[i]) for i in range(3)]
    return cq.Workplane("XY").box(hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2], centered=False).translate(tuple(lo))


T_BOARD = P.PI_T
PINS = {2: "5 V LED", 4: "5 V ventilateur", 6: "GND ventilateur", 9: "GND bouton", 11: "GPIO17 bouton", 12: "GPIO18 LED", 14: "GND LED"}


def pin_xy(n):
    k = (n - 1) // 2
    return 8.37 + 2.54 * k, (53.77 if n % 2 == 0 else 51.23)


def port_parts():
    parts = []
    # adaptateur USB-C coudé : corps devant la prise (vers la paroi), sortie femelle vers l'arrière de la tête
    xc, z0, z1 = P.PI_USBC_X, T_BOARD - 1.0, T_BOARD + 6.5
    body = gbox(xc - 6.0, xc + 6.0, -2.1, -2.1 - 8.2, z0, z1)
    branch = gbox(xc + 6.0, xc + 18.0, -3.3, -10.3, z0, z1)
    parts.append(B.Part("adapter", "Adaptateur USB-C coudé 90° (12 × 9 mm devant la prise)", body.union(branch), "#555b66",
                        mass=3, kind="buy", group="head"))
    plug = gbox(xc + 18.0, xc + 38.0, -3.55, -10.05, T_BOARD - 0.5, T_BOARD + 6.0)
    parts.append(B.Part("plug_c", "Prise USB-C droite du câble (20 mm)", plug, "#1c1c1c", mass=0, kind="cable", group="head"))
    dup = None
    for n in PINS:
        x, y = pin_xy(n)
        d = gbox(x - 1.25, x + 1.25, y - 1.25, y + 1.25, T_BOARD + 8.5, T_BOARD + 8.5 + 14.0)
        dup = d if dup is None else dup.union(d)
    parts.append(B.Part("dupont", "7 connecteurs Dupont femelles (14 mm) sur les broches 2, 4, 6, 9, 11, 12, 14", dup, "#2b2b2b",
                        mass=2, kind="buy", group="head"))
    return parts, plug


def measure_ports(head, ports):
    """Jeux mesurés (distance minimale entre solides)."""
    by = {p.key: p for p in head + ports}
    ix, iy, iz = PP.HEAD_A_INNER
    zf = PP.head_a_floor_z()
    walls = by["head_a"].solid
    lid = by["head_a_lid"].solid
    res = []

    def dist(a, b):
        return a.val().distance(b.val())

    res.append(("Adaptateur USB-C ↔ paroi de la tête", dist(by["adapter"].solid, walls), 1.0))
    res.append(("Prise USB-C du câble ↔ paroi", dist(by["plug_c"].solid, walls), 1.0))
    res.append(("Adaptateur ↔ prises micro-HDMI / composants du Pi",
                dist(by["adapter"].solid, by["pi"].solid.cut(gbox(P.PI_USBC_X - 4.6, P.PI_USBC_X + 4.6, -2.6, 6.3, 0, 5)))
                , 0.5))
    res.append(("Connecteurs Dupont ↔ ventilateur", dist(by["dupont"].solid, by["fan"].solid), 1.5))
    res.append(("Haut des Dupont (+ 4 mm de fil plié) ↔ couvercle",
                (zf + iz) - (pi_g(0, 0, T_BOARD + 8.5 + 14.0)[2] + 4.0), 1.0))
    res.append(("Connecteurs Dupont ↔ paroi", dist(by["dupont"].solid, walls), 1.0))
    res.append(("Dissipateur ↔ ventilateur", dist(by["heatsink"].solid, by["fan"].solid), 1.0))
    res.append(("Nappe caméra ↔ adaptateur USB-C", dist(by["ribbon"].solid, by["adapter"].solid), 1.0))
    return [(a, round(b, 1), m, b >= m) for a, b, m in res]


# ============================================================== boucle à travers la charnière
def bezier(p0, p1, p2, p3, n=60):
    t = np.linspace(0, 1, n)[:, None]
    pts = (1 - t) ** 3 * p0 + 3 * (1 - t) ** 2 * t * p1 + 3 * (1 - t) * t ** 2 * p2 + t ** 3 * p3
    d1 = 3 * (1 - t) ** 2 * (p1 - p0) + 6 * (1 - t) * t * (p2 - p1) + 3 * t ** 2 * (p3 - p2)
    d2 = 6 * (1 - t) * (p2 - 2 * p1 + p0) + 6 * t * (p3 - 2 * p2 + p1)
    return pts, d1, d2


def curve(F, u, D, v, L):
    """Bézier F->D (tangentes u en F, v en D) dont la longueur vaut L (recherche de la longueur des poignées)."""
    F, u, D, v = map(np.array, (F, u, D, v))

    def length(h):
        pts, _, _ = bezier(F, F + h * u, D - h * v, D)
        return float(np.sum(np.linalg.norm(np.diff(pts, axis=0), axis=1)))
    lo, hi = 0.5, 400.0
    if length(hi) < L:
        h = hi
    else:
        for _ in range(50):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if length(mid) < L else (lo, mid)
        h = (lo + hi) / 2
    pts, d1, d2 = bezier(F, F + h * u, D - h * v, D)
    cr = np.linalg.norm(np.cross(d1, d2), axis=1)
    rad = np.where(cr > 1e-9, np.linalg.norm(d1, axis=1) ** 3 / np.maximum(cr, 1e-9), 1e9)
    return pts, float(rad[2:-2].min()), length(h)



# ---------------------------------------------------------------- trajets construits (droites + arcs : rayons EXACTS)
def arc2(c, r, a0, a1, n=14):
    t = np.linspace(math.radians(a0), math.radians(a1), n)
    return [(c[0] + r * math.cos(x), c[1] + r * math.sin(x)) for x in t]


def u_path(F, D, R):
    """Boucle en U dans le plan vertical (axe, point d'entrée) : descend de l'anneau, arc R, fond plat, arc R, remonte dans le fond de la tête."""
    d = np.array([D[0] - F[0], D[1] - F[1]])
    w = float(np.linalg.norm(d))
    e = d / w
    zb = F[2] - 4.0                          # 4 mm sous l'anneau, puis courbe
    pts2 = [(0.0, F[2]), (0.0, zb)]
    pts2 += arc2((R, zb), R, 180, 270)[1:]
    pts2 += arc2((w - R, zb), R, 270, 360)
    pts2 += [(w, D[2])]
    pts = np.array([(F[0] + e[0] * a, F[1] + e[1] * a, z) for a, z in pts2])
    return pts, w


def fixed_path(S, F, R1=14.0, R2=14.0):
    """Sortie du tube (vers le bas) -> arc R1 -> horizontale le long du bras -> coude R2 -> descend dans l'anneau."""
    zt = F[2] + R2                            # altitude de la partie horizontale
    zs = zt + R1
    pts2 = [(S[0], S[2])]
    if S[2] > zs:
        pts2.append((S[0], zs))
    pts2 += arc2((S[0] + R1, zs), R1, 180, 270)[1:]
    pts2 += arc2((F[0] - R2, zt - R2), R2, 90, 0)
    pts2 += [(F[0], F[2])]
    return np.array([(x, 0.0, z) for x, z in pts2]), zt


def plen(pts):
    return float(np.sum(np.linalg.norm(np.diff(pts, axis=0), axis=1)))


def tube_compound(pts, r, skip0=0.0, skip1=0.0):
    seg = np.cumsum(np.r_[0, np.linalg.norm(np.diff(pts, axis=0), axis=1)])
    tot = seg[-1]
    sols = []
    for i in range(len(pts) - 1):
        if seg[i] < skip0 or seg[i + 1] > tot - skip1:
            continue
        a, b = cq.Vector(*pts[i]), cq.Vector(*pts[i + 1])
        d = b - a
        if d.Length > 1e-6:
            sols.append(cq.Solid.makeCylinder(r, d.Length, a, d.normalized()))
    return cq.Compound.makeCompound(sols)


def rotz(p, deg, c):
    a = math.radians(deg)
    x, y = p[0] - c[0], p[1] - c[1]
    return (c[0] + x * math.cos(a) - y * math.sin(a), c[1] + x * math.sin(a) + y * math.cos(a), p[2])


def entry(deg):
    """Point d'entrée dans la tête (face extérieure de la fente) et direction d'entrée, tête tournée de deg."""
    px = PP.PIVOT_X
    ex, ey = HI.entry_xy()
    D0 = (ex, ey, PP.head_a_floor_z() - P.WALL)
    D = rotz(D0, deg, (px, 0))
    v = (0.0, 0.0, 1.0)
    return D, v


def study(fixed_shape, rot_parts, F, u, L, angles, brk=None):
    out = []
    px = PP.PIVOT_X
    for deg in angles:
        D, v = entry(deg)
        pts, rmin, ln = curve(F, u, D, v, L)
        cab = tube_compound(pts, R_BUNDLE, skip0=HI.RING_L / 2 + 1.0, skip1=4.0)
        rot = cq.Compound.makeCompound([p.solid.rotate((px, 0, 0), (px, 0, 1), deg).val() for p in rot_parts])
        gap = min(cab.distance(fixed_shape), cab.distance(rot))
        if brk is not None:
            gap = min(gap, tube_compound(pts, R_BUNDLE, skip0=HI.RING_L / 2 + 8.0, skip1=4.0).distance(brk.val()))
        chord = float(np.linalg.norm(np.array(D) - np.array(F)))
        out.append(dict(deg=deg, gap=round(gap, 1), rmin=round(rmin, 1), chord=round(chord, 1), slack=round(L - chord, 1),
                        low=round(float(pts[:, 2].min()), 1), pts=pts))
    return out


def main():
    head, inner = head_parts()
    ports, plug = port_parts()
    pm = measure_ports(head, ports)
    for a, b, m, ok in pm:
        print("  %-55s %5.1f mm (mini %.1f) %s" % (a, b, m, "OK" if ok else "À REVOIR"))
    px, hx = PP.PIVOT_X, P.HEAD_X
    fixed_parts = [HI.yoke(), HI.bolt(), HI.wing_nut(), HI.index_pin(), HI.lock_bolt(),
                   C.tube(200).translate((hx - 200, 0, 0)).cut(HI.tube_machining()), HI.cable_collar()]
    rot_keys = ("head_a", "head_a_lid", "bumpers", "tongue", "tscrew", "trap")
    rot_parts = [p for p in head if p.key in rot_keys]
    # --- configuration ACTUELLE (sans guide) : longueur entre la sortie du tube et l'entrée de la tête
    S = (HI.slot_center_x(), 0.0, -PP.R_TUBE - 2.0)
    old = []
    for deg in range(-90, 91, 15):
        D, _ = entry(deg)
        old.append(dict(deg=deg, chord=round(float(np.linalg.norm(np.array(D) - np.array(S))), 1)))
    print("sans guide : distance sortie -> entrée de %.0f à %.0f mm" % (min(o["chord"] for o in old), max(o["chord"] for o in old)))
    # --- câble qui sort DANS L'AXE de rotation : anneau vertical sous le pivot, tangente verticale
    fixed = cq.Compound.makeCompound([s_.val() for s_ in fixed_parts if s_ is not fixed_parts[-1]])
    R_U = 16.0
    zf_ring = -26.0 - 14.0 - HI.RING_L / 2 - 0.5
    F = (px, 0.0, zf_ring)
    u = (0.0, 0.0, -1.0)
    uname = "vertical, dans l'axe de rotation"
    phi = uname
    fz = zf_ring
    brk = HI.cable_guide(fz, u)
    pts_fixed, zt = fixed_path(S, (px, 0.0, fz + HI.RING_L / 2 + 0.5))
    gfix = tube_compound(pts_fixed, R_BUNDLE, skip0=9.0, skip1=1.0).distance(fixed)   # 9 premiers mm = passage dans la fente (bords arrondis par le collier)
    rfix = 14.0
    print("segment fixe : horizontale à z=%.1f, jeu %.1f mm, rayons 14 mm, longueur %.0f mm" % (zt, gfix, plen(pts_fixed)))
    fine = []
    for deg in range(-90, 91, 10):
        D, _ = entry(deg)
        pts, w = u_path(F, D, R_U)
        cab = tube_compound(pts, R_BUNDLE, skip0=HI.RING_L / 2 + 1.0, skip1=3.0)
        rot = cq.Compound.makeCompound([p.solid.rotate((px, 0, 0), (px, 0, 1), deg).val() for p in rot_parts])
        gap = min(cab.distance(fixed), cab.distance(rot), tube_compound(pts, R_BUNDLE, skip0=HI.RING_L / 2 + 6.0, skip1=3.0).distance(brk.val()))
        chord = float(np.linalg.norm(np.array(D) - np.array(F)))
        fine.append(dict(deg=deg, gap=round(gap, 1), rmin=R_U, chord=round(chord, 1), slack=round(plen(pts) - chord, 1),
                         low=round(float(pts[:, 2].min()) - R_BUNDLE, 1), pts=pts, L=round(plen(pts), 1)))
        print("  %+4d° : jeu %.1f mm, rayon %.0f mm, distance anneau-entrée %.1f, longueur %.1f, point bas z=%.0f"
              % (deg, gap, R_U, chord, plen(pts), pts[:, 2].min() - R_BUNDLE))
    L = fine[0]["L"]
    data = dict(ports=pm, old=old, fine=[{k: v for k, v in r.items() if k != "pts"} for r in fine],
                F=F, u=u, L=L, phi=phi, fz=fz, gfix=round(gfix, 1), rfix=round(rfix, 1), inner=inner)
    json.dump(data, open(os.path.join(ROOT, "cad", "out", "etude_cablage.json"), "w", encoding="utf-8"))
    make_page(data, head, ports, brk, fine, pts_fixed, fixed_parts)


def make_page(d, head, ports, brk, fine, pts_fixed, fixed_parts):
    px, hx = PP.PIVOT_X, P.HEAD_X
    parts = [B.Part("tube", "Bout du tube (fente sous l'avant)", fixed_parts[5], B.COL["tube"], mass=0, kind="buy"),
             B.Part("yoke", "Fourche (inchangée)", HI.yoke(), B.COL["print4"]),
             B.Part("bolt", "Boulon M5 + écrou frein", HI.bolt().union(HI.wing_nut()), B.COL["bolt"], mass=0, kind="buy"),
             B.Part("pin", "Goupille", HI.index_pin(), "#c0392b", mass=0, kind="buy"),
             B.Part("bracket", "NOUVEAU : collier passe-câble + bras + anneau sous l'axe (1 seule pièce imprimée)", brk, "#16a085")]
    for p in head:
        if p.key in ("head_a", "head_a_lid"):
            p.ghost = True
        parts.append(p)
    parts += ports
    parts.append(B.Part("fixed_seg", "Faisceau Ø7 : sortie du tube → anneau du guide (fixe)",
                        cq.Workplane("XY").add(tube_compound(pts_fixed, R_BUNDLE)), "#1c1c1c", mass=0, kind="cable"))
    keys = {}
    for r in fine:
        if r["deg"] in (-90, -60, -30, 0, 30, 60, 90):
            k = "loop%+d" % r["deg"]
            keys[str(r["deg"])] = [k]
            parts.append(B.Part(k, "Boucle libre (L = %.0f mm), tête à %+d°" % (d["L"], r["deg"]),
                                cq.Workplane("XY").add(tube_compound(r["pts"], R_BUNDLE)), "#1c1c1c", mass=0, kind="cable"))
    yaw_show = {k: v for k, v in keys.items() if k in ("0", "90", "-90")}
    hidden = [v[0] for k, v in keys.items() if k != "0"]
    js = [dict(key=p.key, label=p.label, color=p.color, group=p.group, kind=p.kind, mass=round(p.mass, 1),
               explode=p.explode, bbox=[round(b, 1) for b in p.bbox], mesh=p.mesh_b64(0.15, 0.3),
               ghost=bool(getattr(p, "ghost", False))) for p in parts]
    # ---- graphique SVG : jeu, rayon, longueur vs angle
    fine_d = d["fine"]
    W, Hh, ml, mb = 640, 260, 46, 34

    def xs(a):
        return ml + (a + 90) / 180 * (W - ml - 12)

    def ys(v, vmax):
        return Hh - mb - v / vmax * (Hh - mb - 12)
    vmax = max(max(r["rmin"] for r in fine_d), max(o["chord"] for o in d["old"]), 120)
    vmax = min(vmax, 160)
    grid = "".join('<line x1="%d" x2="%d" y1="%.0f" y2="%.0f" class="gr"/><text x="%d" y="%.0f" class="ax" text-anchor="end">%d</text>'
                   % (ml, W - 12, ys(v, vmax), ys(v, vmax), ml - 6, ys(v, vmax) + 4, v) for v in range(0, int(vmax) + 1, 20))
    gridx = "".join('<text x="%.0f" y="%d" class="ax" text-anchor="middle">%+d°</text>' % (xs(a), Hh - 12, a) for a in range(-90, 91, 30))

    def line(vals, key, cls):
        return '<polyline class="%s" points="%s"/>' % (cls, " ".join("%.1f,%.1f" % (xs(r["deg"]), ys(min(r[key], vmax), vmax)) for r in vals))
    thr = '<line x1="%d" x2="%d" y1="%.0f" y2="%.0f" class="thr"/>' % (ml, W - 12, ys(MIN_BEND, vmax), ys(MIN_BEND, vmax))
    svg = ('<svg viewBox="0 0 %d %d" width="100%%" role="img" aria-label="Évolution avec l\'angle de la tête">%s%s%s%s%s%s%s</svg>'
           % (W, Hh, grid, gridx, thr, line(d["old"], "chord", "s1"), line(fine_d, "chord", "s2"), line(fine_d, "rmin", "s3"),
              line(fine_d, "gap", "s4")))
    rows = "".join("<tr><td>%+d°</td><td>%.0f</td><td>%.0f</td><td class=\"%s\">%.1f</td><td class=\"%s\">%.0f</td><td>%.0f</td></tr>"
                   % (r["deg"], r["chord"], r["slack"], "ok" if r["gap"] >= MIN_GAP else "ko", r["gap"],
                      "ok" if r["rmin"] >= MIN_BEND else "ko", r["rmin"], r["low"]) for r in fine_d)
    prow = "".join("<tr><td>%s</td><td class=\"%s\">%.1f mm</td><td>%.1f mm</td></tr>" % (a, "ok" if ok else "ko", b, m)
                   for a, b, m, ok in d["ports"])
    pin_rows = "".join("<tr><td>%d</td><td>%s</td></tr>" % (n, t) for n, t in sorted(PINS.items()))
    gmin = min(r["gap"] for r in fine_d)
    rmin = min(r["rmin"] for r in fine_d)
    oldr = (min(o["chord"] for o in d["old"]), max(o["chord"] for o in d["old"]))
    newr = (min(r["chord"] for r in fine_d), max(r["chord"] for r in fine_d))
    style = re.search(r"<style>.*?</style>", open(os.path.join(ROOT, "designs", "ghalogram_canne_tetes_A2.html"), encoding="utf-8").read(), re.S).group(0)
    style = style.replace("</style>", ".two{display:grid;grid-template-columns:repeat(auto-fit,minmax(330px,1fr));gap:16px}"
                          "td.ok{color:var(--ok);font-weight:600}td.ko{color:#c0392b;font-weight:700}"
                          ".gr{stroke:var(--line);stroke-width:1}.ax{font-size:11px;fill:var(--muted)}"
                          ".s1,.s2,.s3,.s4{fill:none;stroke-width:2.5}.s1{stroke:#c0392b;stroke-dasharray:6 4}.s2{stroke:#2c6aa0}.s3{stroke:#16a085}.s4{stroke:#d68910}"
                          ".thr{stroke:#16a085;stroke-dasharray:2 4;stroke-width:1.5}.lg span{display:inline-block;margin-right:14px;font-size:13px}"
                          ".lg i{display:inline-block;width:18px;height:3px;vertical-align:middle;margin-right:5px}</style>")
    viewer = open(os.path.join(HERE, "viewer.js"), encoding="utf-8").read()
    html = """<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Étude du câblage</title>
%(style)s</head><body><div class="wrap">
<h1>Étude du câblage : ports du Pi et passage de la charnière</h1>
<p>Deux questions, vérifiées par calcul sur le modèle CAO : <b>1.</b> les prises et connecteurs tiennent-ils dans la tête, avec du jeu ? <b>2.</b> quand la tête tourne de −90° à +90°, le câble reste-t-il <b>détendu</b>, <b>écarté des pièces</b> et <b>sans pli serré</b> ?</p>

<section class="card"><h2>1. Les ports du Pi dans la tête</h2>
<div class="two"><div>
<p>Seuls <b>3 connecteurs</b> du Pi sont utilisés : la <b>prise USB-C</b> (alimentation), le <b>connecteur caméra</b> (nappe 15 cm) et <b>7 broches</b> du connecteur 40 broches. Les prises USB-A, Ethernet, micro-HDMI et audio restent libres.</p>
<div class="tbl"><table style="min-width:0"><tr><th>Broche</th><th>Rôle</th></tr>%(pins)s</table></div>
<h3>Ce que le calcul a fait changer</h3>
<ul>
<li><b>Pi décalé de 4 mm</b> vers le côté opposé à la prise USB-C : il reste ainsi la place pour l'<b>adaptateur coudé</b> (une prise droite + son câble ferait ≈ 30 mm, il n'y a que 12 mm).</li>
<li><b>Tête plus haute de 4 mm</b> (intérieur 32 mm au lieu de 28) : les connecteurs Dupont font 14 mm au-dessus des broches, plus le fil qui se plie ; sans cela ils touchaient le couvercle.</li>
<li><b>Entrée des câbles par le fond</b> de la tête (fente 14 × 8,5 côté arrière, entre le Pi et la paroi) au lieu du flanc : c'est ce qui permet la boucle en U sous l'axe.</li>
<li>Carte microSD : inaccessible tête fermée (elle est sous le Pi, contre la caméra). On la prépare avant le montage ; ensuite les mises à jour se font par Wi-Fi (SSH).</li>
</ul></div><div>
<h3>Jeux mesurés</h3>
<div class="tbl"><table style="min-width:0"><tr><th>Entre…</th><th>Jeu mesuré</th><th>Minimum visé</th></tr>%(prow)s</table></div>
</div></div></section>

<section class="card"><h2>2. Le passage de la charnière</h2>
<div class="two"><div>
<h3>Le problème de la version précédente</h3>
<p>Le câble partait de la fente du tube, <b>loin de l'axe</b> de rotation. Quand la tête tourne, la distance entre ses deux points d'attache variait de <b>%(o0).0f à %(o1).0f mm</b> (courbe rouge) : beaucoup de mou d'un côté, câble tiré de l'autre.</p>
<h3>La solution : faire passer le câble PAR l'axe de rotation</h3>
<p>Le collier passe-câble est prolongé par un <b>bras</b> qui porte un <b>anneau placé exactement sous l'axe de rotation</b>, vertical (pièce verte, une seule pièce imprimée, rien à percer dans la fourche). Le faisceau descend dans l'anneau, fait un <b>U</b> et remonte dans la tête par une <b>fente dans le fond</b>, côté arrière.</p>
<p>Comme le câble sort de l'anneau <b>dans l'axe</b>, la boucle en U <b>tourne d'un seul bloc avec la tête</b> : à 0°, 90° gauche et 90° droite elle a <b>exactement la même forme</b>, la même longueur (%(L).0f mm) et la même distance anneau → entrée (%(n0).0f mm). Le câble se tord seulement un peu sur lui-même (¼ de tour réparti sur ≈ 10 cm). Il n'est <b>jamais tendu</b> et ne se plie jamais plus serré.</p>
<ul>
<li>Coudes : <b>16 mm</b> de rayon dans la boucle qui bouge, <b>14 mm</b> dans la partie fixe (attachée au bras par 2 rilsans).</li>
<li>Faisceau = câble USB + 4 fils dans une <b>gaine Ø7</b> : ils bougent ensemble, rien ne s'écarte ni ne s'accroche.</li>
<li>La goupille d'indexage est raccourcie à 34 mm pour ne plus dépasser sous la fourche (place pour le câble).</li>
<li><b>Ce que ça coûte :</b> la boucle descend à ≈ %(drop).0f mm sous le fond de la tête. Si ça accroche les branches, une gaine tressée la rend lisse et rigide.</li>
</ul></div><div>
<h3>Résultat de la simulation (tous les 10°)</h3>
%(svg)s
<p class="lg"><span><i style="background:#c0392b"></i>distance des attaches, ancienne version</span><span><i style="background:#2c6aa0"></i>idem, câble par l'axe</span><span><i style="background:#16a085"></i>rayon de courbure mini</span><span><i style="background:#d68910"></i>jeu mini avec les pièces</span></p>
<p><b>Pire cas sur toute la rotation :</b> jeu %(gmin).1f mm (visé ≥ %(mg).0f) · rayon de courbure %(rmin).0f mm (visé ≥ %(mb).0f). Partie fixe (tube → anneau) : jeu %(gfix).1f mm, rayon %(rfix).0f mm.</p>
</div></div>
<details><summary>Tableau complet</summary><div class="tbl"><table><tr><th>Angle</th><th>Distance des attaches (mm)</th><th>Mou (mm)</th><th>Jeu mini (mm)</th><th>Rayon mini (mm)</th><th>Point bas z (mm)</th></tr>%(rows)s</table></div></details>
</section>

<section class="card"><h2>Vue 3D</h2>
<p class="small">« Tête » : 0°, 90° gauche, 90° droite (la boucle simulée correspondante s'affiche) · d'autres angles (±30°, ±60°) sont dans la liste, cases à cocher · le boîtier et le couvercle de la tête sont transparents pour voir l'adaptateur USB-C et les connecteurs Dupont.</p>
<div id="v"></div></section>
<p class="small">Hypothèses : faisceau Ø7 (gaine), rayon de courbure visé ≥ 16 mm (4 fois le Ø d'un câble USB de 4 mm ; la rotation est manuelle et rare, donc usage quasi statique), jeu visé ≥ 3 mm. Trajets construits avec des droites et des arcs de cercle : les rayons sont exacts. La vraie boucle est souple et se placera à peu près ainsi ; la longueur à laisser au montage est celle indiquée. Généré par cad/etude_cablage.py (CadQuery, distances exactes entre solides).</p>
</div>
<script>const PARTS = %(parts)s;</script>
<script>%(viewer)s</script>
<script>GhaloViewer({el:'v', parts:PARTS, hinge:[%(px).1f,0,0], yawModes:true, aspect:0.6, view:'iso', hidden:%(hidden)s, yawShow:%(ys)s,
 presets:[{label:'Charnière', cam:{az:-0.8, el:-0.2, dist:260, tgt:[%(px).1f,0,-15]}}, {label:'Dans la tête', cam:{az:0.4, el:1.1, dist:230, tgt:[%(hx2).1f,0,0]}}],
 cam:{az:-0.8, el:-0.2, dist:260, tgt:[%(px).1f,0,-15]}});</script>
</body></html>""" % dict(style=style, pins=pin_rows, prow=prow, o0=oldr[0], o1=oldr[1], n0=newr[0], n1=newr[1], L=d["L"],
                         sl=d["L"] - newr[0], drop=-21.4 - min(r["low"] for r in fine_d), phi=d["phi"], fzd=-d["fz"], svg=svg, gmin=gmin, mg=MIN_GAP, rmin=rmin, mb=MIN_BEND,
                         gfix=d["gfix"], rfix=d["rfix"], rows=rows, parts=json.dumps(js), viewer=viewer, px=px,
                         hidden=json.dumps(hidden), ys=json.dumps(yaw_show), hx2=PP.head_a_x0() + 50)
    out = os.path.join(ROOT, "designs", "ghalogram_canne_etude_cablage.html")
    open(out, "w", encoding="utf-8").write(html)
    print("écrit", out, round(os.path.getsize(out) / 1e6, 2), "Mo")


if __name__ == "__main__":
    main()
