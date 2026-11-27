# -*- coding: utf-8 -*-
"""
Ghalogram — canne MVP (Phase 3 TSYP 14, équipe Orbis)
FICHIER UNIQUE DE PARAMÈTRES. Toutes les cotes sont en millimètres, masses en grammes.

Repère global :  X = vers l'avant (axe de la perche, vers la tête)
                 Y = vers la gauche de l'opérateur
                 Z = vers le haut
Origine : axe de la perche, au droit de la poignée (main de l'opérateur).

Les valeurs marquées [MESURER] sont des hypothèses réalistes à remplacer
par des mesures au pied à coulisse (voir liste « À mesurer » dans la page HTML).
Les valeurs marquées [OFFICIEL] viennent des plans mécaniques officiels :
  - Raspberry Pi 4 Model B : datasheets.raspberrypi.com/rpi4/raspberry-pi-4-mechanical-drawing.pdf
  - Camera Module v2.1     : datasheets.raspberrypi.com/camera/camera-module-2-mechanical-drawing.pdf
  - Spécifications caméra  : raspberrypi.com/documentation/accessories/camera.html
"""

# ------------------------------------------------------------------ Perche
TUBE_OD = 25.0          # [CHOIX] diamètre extérieur du tube alu rond (recommandé 25 x 1,5)
TUBE_WALL = 1.5         # [CHOIX] épaisseur de paroi
TUBE_LEN = 1150.0       # [CHOIX] longueur totale du tube (poignée -> tête = TUBE_LEN - TUBE_REAR)
TUBE_REAR = 260.0       # longueur de tube derrière la main (jusqu'à l'appui-avant-bras)
TUBE_MATERIAL = "alu"   # "alu" | "acier" | "pvc"  (densités ci-dessous)
TUBE_DENSITY = {"alu": 2.70e-3, "acier": 7.85e-3, "pvc": 1.40e-3}   # g/mm3
TUBE_E_MODULUS = {"alu": 69000.0, "acier": 200000.0, "pvc": 3000.0}  # N/mm2

# ------------------------------------------------------------------ Raspberry Pi 4 B  [OFFICIEL]
PI_L, PI_W, PI_T = 85.0, 56.0, 1.4
PI_CORNER_R = 3.0
PI_HOLE_D = 2.7                       # trous de fixation (vis M2.5)
PI_HOLES = [(3.5, 3.5), (61.5, 3.5), (3.5, 52.5), (61.5, 52.5)]   # (x, y) depuis le coin USB-C / bord ports
PI_H_TOTAL = 16.0 + PI_T + 2.0        # hauteur hors tout (USB 16 mm au-dessus de la carte, ~2 mm dessous)
PI_MASS = 46.0
PI_CSI_X = 45.0                       # centre du connecteur caméra (CSI) le long de X  [OFFICIEL, Z=5.5]
PI_CSI_Y0, PI_CSI_Y1 = 1.0, 23.5      # emprise du connecteur CSI le long de Y
PI_USBC_X = 11.2                      # centre de la prise USB-C (alimentation)
PI_GPIO_X0, PI_GPIO_X1 = 7.1, 57.9    # emprise du header 40 broches (le long du bord y = 56)
PI_HEATSINK_H = 12.0                  # [CHOIX] hauteur du dissipateur alu sur le SoC
PI_HEATSINK_MASS = 10.0

# ------------------------------------------------------------------ Camera Module v2.1  [OFFICIEL]
CAM_W, CAM_H, CAM_T = 23.862, 25.0, 1.0     # largeur (sens nappe), hauteur, épaisseur PCB
CAM_HOLE_D = 2.2
CAM_HOLES = [(2.0, 2.0), (14.5, 2.0), (2.0, 23.0), (14.5, 23.0)]   # (u, v) ; u sens nappe, v hauteur
CAM_LENS_UV = (14.4, 12.5)                  # centre optique (23.862 - 9.462 ; 25/2)
CAM_LENS_SQ = 8.5                           # boîtier objectif carré 8,5 mm
CAM_LENS_H = 4.5                            # hauteur objectif au-dessus du PCB (total ~9 mm avec connecteur)
CAM_CONN_W, CAM_CONN_L, CAM_CONN_H = 5.5, 20.8, 2.7   # connecteur nappe (face arrière, bord u = 23.862)
CAM_MASS = 3.0
CAM_HFOV, CAM_VFOV = 62.2, 48.8             # degrés  [OFFICIEL]
CAM_FOCUS_MIN = 100.0                       # mise au point ~10 cm -> infini (doc officielle)
CAM_RIBBON_W = 16.0                         # largeur nappe 15 broches pas 1 mm
CAM_RIBBON_LEN_STD = 150.0                  # nappe fournie
CAM_RIBBON_MIN_BEND_R = 5.0                 # [CHOIX] rayon mini de pliage que l'on s'impose

# ------------------------------------------------------------------ Power bank 5000 mAh  [MESURER]
PB_L, PB_W, PB_T = 91.0, 64.0, 14.0             # MESURÉ par l utilisateur le 2026-11-17 (9,1 × 6,4 × 1,4 cm)
PB_MASS = 115.0
PB_USB_SIDE = "L"                           # face où sortent les prises (petit côté)
PB_WH_USABLE = 15.0                         # Wh réellement utilisables (5000 mAh x 3,7 V x ~0,8)

# ------------------------------------------------------------------ Bouton tactile 12 x 12  [MESURER la hauteur]
BTN_BODY = 12.0
BTN_BODY_H = 7.3                            # hauteur corps + plongeur (variante la plus courante)
BTN_CAP = 12.2                              # capuchon carré
BTN_CAP_H = 5.5                             # hauteur du capuchon [MESURER]
BTN_PIN_PITCH = (12.5, 5.0)                 # écartement des pattes (entre rangées, sur une rangée)
BTN_TRAVEL = 0.3
BTN_MASS = 1.0
PERF_BOARD = (20.0, 15.0, 1.6)              # morceau de plaque à trous support du bouton

# ------------------------------------------------------------------ Téléphone  [MESURER]
PHONE_L, PHONE_W, PHONE_T = 160.0, 75.0, 8.5
PHONE_MASS = 190.0
PHONE_W_MIN, PHONE_W_MAX = 65.0, 85.0        # plage du support réglable

# ------------------------------------------------------------------ Ergonomie / position des modules (le long de X)
GRIP_X = 0.0                                 # main
GRIP_H = 110.0                               # hauteur de la poignée sous le tube
GRIP_D, GRIP_W = 38.0, 32.0                  # section de la poignée
GRIP_RAKE_DEG = 12.0                         # inclinaison de la poignée vers l'arrière
CUFF_X = -215.0                              # centre de l'appui-avant-bras
CUFF_LEN, CUFF_R = 85.0, 46.0                # longueur, rayon intérieur du berceau
PHONE_X = 190.0                              # centre du support téléphone
PHONE_TILT_DEG = 35.0                        # inclinaison de l'écran vers l'opérateur
HEAD_X = TUBE_LEN - TUBE_REAR                # extrémité avant du tube
BOX_GRIP_X = -120.0                          # centre du boîtier électronique sous le tube (contrepoids)

# ------------------------------------------------------------------ Impression 3D
WALL = 2.4                                   # épaisseur de paroi nominale (3 périmètres 0,8)
CLEAR_FIT = 0.3                              # jeu sur les logements (composants)
CLEAR_TUBE = 0.2                             # jeu collier/tube
PRINT_MAX = 180.0                            # côté max du plateau
PETG_DENSITY = 1.27e-3                       # g/mm3
PRINT_FILL_FACTOR = 0.85                     # masse réelle / volume plein du modèle (coques + remplissage)
HEAD_YAW_DEG = 90.0                          # rotation de la tête : 0 = balayage (axe perche), 90 = marche (vue latérale)
