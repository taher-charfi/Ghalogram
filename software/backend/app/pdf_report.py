"""The sealed report as a PDF for people: readable, printable, shareable by WhatsApp or e-mail.

The exact signed report (`ghalogram-<id>.json`, the same document the verification page checks) is
attached inside the PDF, so the PDF itself can be verified on /v. Same visual design as the web pages:
green first, orange second, rounded cards, Poppins.
"""
from __future__ import annotations

import io
import json
import math
from datetime import datetime
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from reportlab.graphics import renderPDF
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib.colors import Color, HexColor, white
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

ASSETS = Path(__file__).resolve().parent / "pdf_assets"
FOREST, GREEN, LEAF, LIME = HexColor("#0B4527"), HexColor("#14713D"), HexColor("#3D9A3F"), HexColor("#8CC63F")
LIME_SOFT, BG, SURFACE2 = HexColor("#E6F3D6"), HexColor("#F2F6F0"), HexColor("#EDF3EA")
ORANGE, ORANGE_DEEP, ORANGE_SOFT = HexColor("#F28C28"), HexColor("#DD6A0E"), HexColor("#FFEEDC")
INK, INK2, INK3, LINE = HexColor("#10231A"), HexColor("#4F6157"), HexColor("#8C9A91"), HexColor("#E2EAE0")
BAD, WARN = HexColor("#D64545"), HexColor("#C98A0C")
W, H = A4
M = 36  # page margin

_fonts = False


def _register_fonts():
    global _fonts
    if _fonts:
        return
    for name, file in (("Pop", "Poppins-Regular.ttf"), ("PopM", "Poppins-Medium.ttf"), ("PopB", "Poppins-SemiBold.ttf")):
        pdfmetrics.registerFont(TTFont(name, str(ASSETS / file)))
    _fonts = True


MONTHS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
CHECKS = {"stops": "Arrêts aléatoires mesurés", "coverage": "Couverture des mesures de près", "blur": "Images floues",
          "trees": "Arbres mesurés", "zones": "Zones couvertes", "range": "Demi-largeur de la fourchette",
          "draws": "Tirages vérifiés"}
ZONES = {"Vigorous block": "Bloc vigoureux", "Standard block": "Bloc standard", "Young trees (2019)": "Jeunes arbres (2019)"}


def fnum(x: float, d: int = 0) -> str:
    s = f"{x:,.{d}f}".replace(",", " ").replace(".", ",")
    return s


def ft(kg: float) -> str:
    return fnum(kg / 1000, 1)


def fdate(iso: str | None) -> str:
    if not iso:
        return "—"
    d = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


class _Pdf:
    def __init__(self, doc: dict):
        self.doc = doc
        self.buf = io.BytesIO()
        self.c = Canvas(self.buf, pagesize=A4, pageCompression=1)
        self.c.setTitle(f"Rapport Ghalogram {doc.get('report_id', '')}")
        self.c.setAuthor("Ghalogram")
        self.c.setSubject(f"Récolte estimée — {doc['orchard'].get('name', '')}")
        self.page = 1

    # ---------------------------------------------------------------- drawing helpers
    def text(self, x, y, s, size=10, font="Pop", color=INK, align="left"):
        c = self.c
        c.setFont(font, size)
        c.setFillColor(color)
        {"left": c.drawString, "right": c.drawRightString, "center": c.drawCentredString}[align](x, y, s)

    def wrap(self, x, y, s, width, size=9, font="Pop", color=INK2, leading=None) -> float:
        leading = leading or size * 1.45
        words, line = s.split(), ""
        for w in words:
            t = f"{line} {w}".strip()
            if pdfmetrics.stringWidth(t, font, size) > width and line:
                self.text(x, y, line, size, font, color)
                y -= leading
                line = w
            else:
                line = t
        if line:
            self.text(x, y, line, size, font, color)
            y -= leading
        return y

    def card(self, x, y, w, h, fill=white, r=16, stroke=None):
        c = self.c
        c.setFillColor(Color(0.06, 0.14, 0.1, alpha=0.06))
        c.roundRect(x, y - 3, w, h, r, stroke=0, fill=1)        # soft shadow
        c.setFillColor(fill)
        if stroke:
            c.setStrokeColor(stroke)
            c.setLineWidth(1.2)
        c.roundRect(x, y, w, h, r, stroke=1 if stroke else 0, fill=1)

    def pill(self, x, y, s, fg, bg, size=8.5, font="PopB") -> float:
        w = pdfmetrics.stringWidth(s, font, size) + 16
        self.c.setFillColor(bg)
        self.c.roundRect(x, y - 4, w, size + 9, (size + 9) / 2, stroke=0, fill=1)
        self.text(x + 8, y + 0.5, s, size, font, fg)
        return w

    def dots(self, x, y, w, h, color, alpha=0.18):
        """Aerial-orchard dot pattern, fading to the left (same motif as the app)."""
        c = self.c
        c.saveState()
        p = c.beginPath()
        p.rect(x, y, w, h)
        c.clipPath(p, stroke=0, fill=0)
        gap = 14
        for r in range(int(h / gap) + 2):
            for i in range(int(w / gap) + 2):
                px = x + i * gap + (gap / 2 if r % 2 else 0)
                fade = max(0.0, (px - x) / w - 0.35) / 0.65
                if fade <= 0:
                    continue
                c.setFillColor(Color(color.red, color.green, color.blue, alpha=alpha * fade))
                c.circle(px, y + r * gap, 2.7, stroke=0, fill=1)
        c.restoreState()

    def range_bar(self, x, y, w, kg, lo, hi):
        c = self.c
        a, b = lo - (hi - lo) * 0.8, hi + (hi - lo) * 0.8
        X = lambda v: x + (min(max(v, a), b) - a) / (b - a) * w  # noqa: E731
        c.setFillColor(SURFACE2)
        c.roundRect(x, y, w, 9, 4.5, stroke=0, fill=1)
        c.setFillColor(ORANGE)
        c.roundRect(X(lo), y, X(hi) - X(lo), 9, 4.5, stroke=0, fill=1)
        c.setFillColor(white)
        c.setStrokeColor(GREEN)
        c.setLineWidth(3.5)
        c.circle(X(kg), y + 4.5, 8, stroke=1, fill=1)
        self.text(X(lo), y - 14, f"{ft(lo)} t", 8, "PopM", INK3, "center")
        self.text(X(hi), y - 14, f"{ft(hi)} t", 8, "PopM", INK3, "center")

    def footer(self, total):
        d = self.doc
        self.c.setStrokeColor(LINE)
        self.c.setLineWidth(0.8)
        self.c.line(M, 34, W - M, 34)
        self.text(M, 22, f"Ghalogram · {d.get('report_id', '')} · rapport scellé et vérifiable · le fichier signé est joint à ce PDF",
                  7.5, "Pop", INK3)
        self.text(W - M, 22, f"{self.page} / {total}", 7.5, "PopM", INK3, "right")

    # ---------------------------------------------------------------- pages
    def header(self, seal: dict):
        c, d = self.c, self.doc
        hh = 150
        c.setFillColor(FOREST)
        c.rect(0, H - hh, W, hh, stroke=0, fill=1)
        c.setFillColor(GREEN)
        c.circle(W - 40, H - 20, 170, stroke=0, fill=1)
        self.dots(0, H - hh, W, hh, LIME, 0.22)
        c.setFillColor(white)
        c.circle(M + 22, H - 46, 22, stroke=0, fill=1)
        c.drawImage(ImageReader(str(ASSETS / "logo_mark.png")), M + 6, H - 62, 32, 32, mask="auto")
        self.text(M + 54, H - 42, "Ghalogram", 17, "PopB", white)
        self.text(M + 54, H - 57, "Rapport de récolte scellé", 9, "Pop", Color(1, 1, 1, alpha=0.75))
        self.pill(W - M - 140, H - 46, f"Scellé · {seal.get('verify_code', '')}", FOREST, LIME_SOFT, 8.5)
        o = d["orchard"]
        self.text(M, H - 100, o.get("name", ""), 21, "PopB", white)
        sub = " · ".join(x for x in [o.get("variety"), f"{o.get('trees_declared')} arbres",
                                      f"{fnum(o['area_ha'], 2)} ha" if o.get("area_ha") else None,
                                      f"mesuré le {fdate(d['measured'].get('started_at'))}"] if x)
        self.text(M, H - 118, sub, 9.5, "Pop", LIME)
        self.text(M, H - 134, f"{d.get('report_id', '')} · opérateur {d.get('operator', '—')}", 8, "Pop", Color(1, 1, 1, alpha=0.6))

    def page1(self, seal: dict):
        d, c = self.doc, self.c
        e, v = d["estimate"], d["value"]
        self.header(seal)
        y = H - 170

        # estimate card + price card
        cw = (W - 2 * M - 14) * 0.58
        ch = 168
        self.card(M, y - ch, cw, ch)
        self.text(M + 18, y - 26, "FRUITS SUR LES ARBRES", 8, "PopB", GREEN)
        g = d["quality"]["grade"]
        gfg, gbg = {"A": (GREEN, LIME_SOFT), "B": (WARN, HexColor("#FFF4D6"))}.get(g, (BAD, HexColor("#FDE6E4")))
        self.pill(M + cw - 86, y - 27, f"Qualité {g}", gfg, gbg)
        self.text(M + 18, y - 82, ft(e["kg"]), 50, "PopB", FOREST)
        tw = pdfmetrics.stringWidth(ft(e["kg"]), "PopB", 50)
        self.text(M + 24 + tw, y - 82, "tonnes", 16, "PopM", INK3)
        self.text(M + 18, y - 104, f"Le plus probablement entre {ft(e['kg_low'])} et {ft(e['kg_high'])} t · confiance 90 %",
                  9, "Pop", INK2)
        self.range_bar(M + 22, y - 134, cw - 44, e["kg"], e["kg_low"], e["kg_high"])

        px = M + cw + 14
        pw = W - M - px
        c.setFillColor(Color(0.06, 0.14, 0.1, alpha=0.08))
        c.roundRect(px, y - ch - 3, pw, ch, 16, stroke=0, fill=1)
        c.setFillColor(FOREST)
        c.roundRect(px, y - ch, pw, ch, 16, stroke=0, fill=1)
        c.saveState()
        p = c.beginPath()
        p.roundRect(px, y - ch, pw, ch, 16)
        c.clipPath(p, stroke=0, fill=0)
        self.dots(px, y - ch, pw, ch, LIME, 0.2)
        c.restoreState()
        self.text(px + 16, y - 26, "PRIX JUSTE SUR PIED", 8, "PopB", LIME)
        self.text(px + 16, y - 58, f"{fnum(v['on_tree_low_dt'])} –", 19, "PopB", white)
        self.text(px + 16, y - 82, f"{fnum(v['on_tree_high_dt'])} DT", 19, "PopB", white)
        pr = v["price_ref"]
        self.wrap(px + 16, y - 104, "Kilos mesurés × prix actuel sur pied pour cette variété : une base commune pour négocier.",
                  pw - 32, 7.8, "Pop", Color(1, 1, 1, alpha=0.8))
        self.text(px + 16, y - 150, f"{fnum(pr['on_tree_low'], 2)}–{fnum(pr['on_tree_high'], 2)} DT/kg sur pied · gros {fnum(pr['wholesale_dt_kg'], 2)}",
                  7.8, "PopM", LIME)
        y -= ch + 18

        # KPIs
        kpis = [(fnum(e["fruit_count"]), "fruits sur les arbres"), (f"{fnum(e['mean_fruit_g'])} g", "poids moyen d'un fruit"),
                (f"{fnum(e['kg_per_tree'], 1)} kg", "par arbre"), (str(len(d.get("stops", []))), "arrêts tirés au hasard")]
        kw = (W - 2 * M - 3 * 10) / 4
        for i, (val, lab) in enumerate(kpis):
            x = M + i * (kw + 10)
            self.card(x, y - 62, kw, 62, r=14)
            c.setFillColor(LIME)
            c.roundRect(x + 14, y - 14, 18, 3, 1.5, stroke=0, fill=1)
            self.text(x + 14, y - 30, val, 15, "PopB", FOREST)
            self.text(x + 14, y - 47, lab, 7.8, "Pop", INK3)
        y -= 62 + 18

        # sell or pick
        ps = v["pick_and_sell"]
        self.text(M, y - 4, "Vendre sur pied, ou récolter et vendre ?", 13, "PopB", INK)
        y -= 16
        bw = (W - 2 * M - 14) / 2
        bh = 112
        self.card(M, y - bh, bw, bh, fill=HexColor("#F7FBF4"), stroke=GREEN)
        self.text(M + 16, y - 24, "Vendre sur pied", 11, "PopB", INK)
        self.pill(M + bw - 98, y - 25, "Moins de risque", GREEN, LIME_SOFT, 7.5)
        self.text(M + 16, y - 52, f"{fnum(v['on_tree_low_dt'])} – {fnum(v['on_tree_high_dt'])} DT", 16, "PopB", FOREST)
        self.wrap(M + 16, y - 72, "Payé par l'acheteur, qui récolte lui-même. Pas de main-d'œuvre ni de transport à organiser.",
                  bw - 32, 8, "Pop", INK2)
        x2 = M + bw + 14
        self.card(x2, y - bh, bw, bh)
        self.text(x2 + 16, y - 24, "Récolter puis vendre", 11, "PopB", INK)
        self.pill(x2 + bw - 92, y - 25, "Plus de travail", ORANGE_DEEP, ORANGE_SOFT, 7.5)
        rows = [("Vente au marché de gros", ps["gross_dt"], False), ("Cueillette", -ps["picking_dt"], True),
                ("Transport", -ps["transport_dt"], True), ("Frais de marché", -ps["fees_dt"], True)]
        yy = y - 44
        for lab, amt, neg in rows:
            self.text(x2 + 16, yy, lab, 8, "Pop", INK2)
            self.text(x2 + bw - 16, yy, f"{'−' if neg else ''}{fnum(abs(amt))} DT", 8, "PopM", BAD if neg else INK, "right")
            yy -= 13
        c.setStrokeColor(LINE)
        c.line(x2 + 16, yy + 6, x2 + bw - 16, yy + 6)
        self.text(x2 + 16, yy - 7, f"Net · {ps['workers_days']} jours de cueilleur", 8.5, "PopB", INK)
        self.text(x2 + bw - 16, yy - 7, f"{fnum(ps['net_dt'])} DT", 9.5, "PopB", GREEN, "right")
        y -= bh + 20

        # fruit state
        fs = d["fruit_state"]
        self.text(M, y - 4, "État des fruits", 13, "PopB", INK)
        y -= 16
        sh = 162
        self.card(M, y - sh, W - 2 * M, sh)
        self.text(M + 16, y - 24, "CALIBRES", 8, "PopB", GREEN)
        yy = y - 44
        for g in fs["size_grades"]:
            lab = f"{g['grade']}  {g['min_mm']}–{g['max_mm']} mm" if g.get("max_mm") else f"{g['grade']}  ≥ {g['min_mm']} mm"
            self.text(M + 16, yy, lab, 8, "PopM", INK2)
            bx, bw2 = M + 100, (W - 2 * M) / 2 - 140
            c.setFillColor(SURFACE2)
            c.roundRect(bx, yy - 1, bw2, 7, 3.5, stroke=0, fill=1)
            c.setFillColor(LEAF)
            if g["share"] > 0:
                c.roundRect(bx, yy - 1, max(7, bw2 * g["share"]), 7, 3.5, stroke=0, fill=1)
            self.text(bx + bw2 + 30, yy, f"{fnum(100 * g['share'])} %", 8, "PopM", INK, "right")
            yy -= 18
        rx = M + (W - 2 * M) / 2 + 10
        self.text(rx, y - 24, "MATURITÉ", 8, "PopB", GREEN)
        rip = fs.get("ripeness", {})
        parts = [("Mûrs", rip.get("ripe", 0), ORANGE), ("Tournants", rip.get("turning", 0), HexColor("#F5C451")),
                 ("Verts", rip.get("green", 0), LEAF)]
        tot = sum(p[1] for p in parts) or 1
        bx, bw3 = rx, W - M - 16 - rx
        xx = bx
        for _, val, col in parts:
            ww = bw3 * val / tot
            c.setFillColor(col)
            c.rect(xx, y - 52, ww, 12, stroke=0, fill=1)
            xx += ww
        yy = y - 72
        for lab, val, col in parts:
            c.setFillColor(col)
            c.circle(rx + 4, yy + 3, 3.5, stroke=0, fill=1)
            self.text(rx + 14, yy, f"{lab} {fnum(100 * val / tot)} %", 8, "Pop", INK2)
            yy -= 14
        dmg = fs.get("damage", {})
        if dmg:
            self.text(rx, yy - 6, "DÉGÂTS VISIBLES", 8, "PopB", GREEN)
            names = {"scar": "cicatrices", "rot": "pourriture", "pest": "ravageurs", "sunburn": "coups de soleil"}
            self.wrap(rx, yy - 21, " · ".join(f"{names.get(k, k)} {fnum(100 * val, 1)} %" for k, val in dmg.items()),
                      W - M - 16 - rx, 7.8, "Pop", INK2)

    def page2(self, seal: dict, photos: list[tuple[dict, bytes]]):
        c, d = self.c, self.doc
        y = H - M
        # quality checks
        self.text(M, y - 10, "Contrôles de qualité", 13, "PopB", INK)
        y -= 26
        checks = d["quality"]["checks"]
        rows = (len(checks) + 1) // 2
        ch = rows * 24 + 22
        self.card(M, y - ch, W - 2 * M, ch)
        colw = (W - 2 * M - 32) / 2
        for i, k in enumerate(checks):
            x = M + 16 + (i % 2) * (colw + 0)
            yy = y - 24 - (i // 2) * 24
            c.setFillColor(GREEN if k["ok"] else BAD)
            c.circle(x + 7, yy + 3, 7, stroke=0, fill=1)
            if k["ok"]:
                c.setStrokeColor(white)
                c.setLineWidth(1.6)
                c.setLineCap(1)
                p = c.beginPath()
                p.moveTo(x + 3.6, yy + 3)
                p.lineTo(x + 6.2, yy + 0.6)
                p.lineTo(x + 10.6, yy + 5.6)
                c.drawPath(p, stroke=1, fill=0)
            else:
                self.text(x + 7, yy, "!", 8, "PopB", white, "center")
            self.text(x + 20, yy, CHECKS.get(k["id"], k["label"]), 8.5, "PopM", INK)
            sval = str(k["value"]).replace(".", ",") if isinstance(k["value"], (int, float)) else str(k["value"])
            val = f"{sval}{(' ' + k['unit']) if k.get('unit') else ''}"
            self.text(x + colw - 14, yy, val, 8.5, "PopB", INK, "right")
        y -= ch + 22

        # photos
        if photos:
            self.text(M, y - 4, "Photos des arbres", 13, "PopB", INK)
            trees = sum(1 for p in d.get("photos", []) if p["kind"] == "tree")
            self.text(W - M, y - 4, f"{trees} arbres photographiés · {len(d['photos']) - trees} photos de près", 8, "Pop", INK3, "right")
            y -= 16
            cols, gap = 4, 10
            tw = (W - 2 * M - (cols - 1) * gap) / cols
            th = tw * 0.75
            for i, (p, img) in enumerate(photos[:8]):
                x = M + (i % cols) * (tw + gap)
                yy = y - (i // cols) * (th + gap) - th
                c.saveState()
                path = c.beginPath()
                path.roundRect(x, yy, tw, th, 10)
                c.clipPath(path, stroke=0, fill=0)
                ir = ImageReader(io.BytesIO(img))
                iw, ih = ir.getSize()
                s = max(tw / iw, th / ih)
                c.drawImage(ir, x + (tw - iw * s) / 2, yy + (th - ih * s) / 2, iw * s, ih * s)
                c.restoreState()
                lab = f"Arbre {p['tree_id']} · {fnum(p['count'])} fruits" if p["kind"] == "tree" else f"De près · {fnum(p['count'])} fruits"
                self.pill(x + 6, yy + 8, lab, white, GREEN if p["kind"] == "tree" else ORANGE_DEEP, 6.8)
            y -= math.ceil(min(len(photos), 8) / cols) * (th + gap) + 14

        # seal
        sh = 168
        self.text(M, y - 4, "Sceau et vérification", 13, "PopB", INK)
        y -= 16
        self.card(M, y - sh, W - 2 * M, sh)
        qr = QrCodeWidget(seal.get("verify_url", ""))
        b = qr.getBounds()
        size = 120
        dr = Drawing(size, size, transform=[size / (b[2] - b[0]), 0, 0, size / (b[3] - b[1]), 0, 0])
        dr.add(qr)
        renderPDF.draw(dr, c, M + 18, y - sh + 24)
        x = M + 160
        self.text(x, y - 28, "CODE DE VÉRIFICATION", 8, "PopB", GREEN)
        self.text(x, y - 58, seal.get("verify_code", ""), 24, "PopB", FOREST)
        yy = self.wrap(x, y - 78, f"Scannez le QR code ou saisissez ce code sur {seal.get('verify_url', '').split('/v/')[0]}/v : "
                       "le site confirme que ce rapport a bien été émis par Ghalogram et n'a pas été modifié.", W - M - 18 - x, 8, "Pop", INK2)
        c.setFillColor(SURFACE2)
        c.roundRect(x, yy - 30, W - M - 18 - x, 34, 8, stroke=0, fill=1)
        sha = seal.get("sha256", "")
        self.text(x + 8, yy - 10, f"SHA-256 {sha[:32]}", 7, "Pop", INK2)
        self.text(x + 8, yy - 21, f"{sha[32:]} · Ed25519 · {seal.get('key_id', '')}", 7, "Pop", INK2)
        y -= sh + 16
        self.wrap(M, y, "Le fichier signé du rapport est joint à ce PDF (pièce jointe « ghalogram-…json ») : déposez ce PDF sur la page "
                  "de vérification pour contrôler qu'aucun chiffre n'a été modifié. Prix de référence indicatifs : "
                  f"{d['value']['price_ref'].get('source', '')}.", W - 2 * M, 7.5, "Pop", INK3)

    def render(self, seal: dict, photos: list[tuple[dict, bytes]]) -> bytes:
        self.c.setFillColor(BG)
        self.c.rect(0, 0, W, H, stroke=0, fill=1)
        self.page1(seal)
        self.footer(2)
        self.c.showPage()
        self.page = 2
        self.c.setFillColor(BG)
        self.c.rect(0, 0, W, H, stroke=0, fill=1)
        self.page2(seal, photos)
        self.footer(2)
        self.c.save()
        return self.buf.getvalue()


def build_report_pdf(document: dict, photos: list[tuple[dict, bytes]]) -> bytes:
    """`document` is the report as served publicly (sealed body + `seal`); `photos` are (photo ref, JPEG) pairs."""
    _register_fonts()
    seal = document.get("seal", {})
    pdf = _Pdf(document).render(seal, photos)
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(pdf)))
    writer.add_attachment(f"ghalogram-{document.get('report_id', 'report')}.json",
                          json.dumps(document, ensure_ascii=False, indent=1).encode("utf-8"))
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def attached_report(pdf: bytes) -> dict | None:
    """The signed report attached to a Ghalogram PDF, or None."""
    try:
        reader = PdfReader(io.BytesIO(pdf))
        for name, contents in reader.attachments.items():
            if name.startswith("ghalogram-") and name.endswith(".json"):
                return json.loads(contents[0].decode("utf-8"))
    except Exception:  # noqa: BLE001 - any unreadable PDF is simply "no report inside"
        return None
    return None
