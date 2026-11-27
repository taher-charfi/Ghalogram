# -*- coding: utf-8 -*-
"""Canne A2 RETENUE (décisions du 2026-11-17) :
  Q4 a (tube unique) · Q5 c (support vélo acheté + imprimé en secours) · Q6 d (tête ventilée 30 mm, élargie, logement radar + trappe)
  · voyant d'état = 1 LED WS2812B sur la poignée, devant le bouton (pas de bandeau LED sur la tête).
Used by build_cablage.py / build_impression.py (no output of its own)."""
import os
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
