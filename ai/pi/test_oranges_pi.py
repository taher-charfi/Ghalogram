"""
Ghalogram - test du modèle d'oranges sur le Raspberry Pi 4 + Camera Module v2.1

Ce script :
  1. ouvre la caméra du Pi (ou une vidéo, pour tester sans caméra),
  2. détecte les oranges image par image avec le modèle NCNN,
  3. les suit avec ByteTrack pour donner un numéro unique à chaque orange,
  4. affiche chaque seconde : images/s, oranges visibles, oranges comptées, température du CPU,
  5. enregistre une vidéo annotée (boîtes + numéros) et un résumé à la fin.

Utilisation (sur le Pi, dans le dossier qui contient best_ncnn_model/) :
  python test_oranges_pi.py                      # caméra, 30 s
  python test_oranges_pi.py --duree 60           # caméra, 60 s
  python test_oranges_pi.py --sans-suivi         # détection seule (mesure la vitesse pure)
  python test_oranges_pi.py --video essai.mp4    # une vidéo au lieu de la caméra
  python test_oranges_pi.py --afficher           # fenêtre en direct (si un écran est branché)
"""
import argparse
import collections
import time
from pathlib import Path

import cv2
from ultralytics import YOLO

p = argparse.ArgumentParser(description="Test du détecteur d'oranges Ghalogram")
p.add_argument("--modele", default="best_ncnn_model", help="dossier du modèle NCNN")
p.add_argument("--imgsz", type=int, default=416, help="taille d'entrée (la même qu'à l'entraînement)")
p.add_argument("--conf", type=float, default=0.35, help="seuil de confiance (0.35 = meilleur F1)")
p.add_argument("--duree", type=float, default=30, help="durée du test en secondes")
p.add_argument("--video", default=None, help="fichier vidéo à utiliser à la place de la caméra")
p.add_argument("--sans-suivi", action="store_true", help="détection seule, sans ByteTrack")
p.add_argument("--min-images", type=int, default=5, help="une orange doit être vue N fois pour être comptée")
p.add_argument("--afficher", action="store_true", help="afficher la vidéo en direct (écran nécessaire)")
p.add_argument("--sortie", default="essai_oranges.mp4", help="vidéo annotée enregistrée")
args = p.parse_args()


def temperature_cpu():
    try:
        return int(Path("/sys/class/thermal/thermal_zone0/temp").read_text()) / 1000
    except Exception:
        return None


# ---------- Source d'images : caméra du Pi ou vidéo ----------
if args.video:
    cap = cv2.VideoCapture(args.video)
    if not cap.isOpened():
        raise SystemExit(f"Impossible d'ouvrir la vidéo {args.video}")

    def lire_image():
        ok, img = cap.read()
        return img if ok else None

    def fermer_source():
        cap.release()
else:
    from picamera2 import Picamera2  # installé avec Raspberry Pi OS

    cam = Picamera2()
    # 820x616 = champ complet du capteur IMX219 (4:3), réduit : assez pour un modèle en 416.
    # "RGB888" chez picamera2 = pixels dans l'ordre BGR, celui qu'attendent OpenCV et YOLO.
    cam.configure(cam.create_video_configuration(main={"size": (820, 616), "format": "RGB888"}))
    cam.start()
    time.sleep(2)  # laisse l'exposition et la balance des blancs se régler

    def lire_image():
        return cam.capture_array()

    def fermer_source():
        cam.stop()

# ---------- Modèle ----------
print(f"Chargement du modèle {args.modele} ...")
modele = YOLO(args.modele, task="detect")

# ---------- Boucle principale ----------
vus = collections.Counter()      # numéro d'orange -> nombre d'images où elle a été vue
temps_inference = []
ecrivain = None
debut = time.time()
derniere_info = debut
images_seconde = 0
n_images = 0

try:
    while time.time() - debut < args.duree:
        img = lire_image()
        if img is None:
            break

        t0 = time.time()
        if args.sans_suivi:
            r = modele.predict(img, imgsz=args.imgsz, conf=args.conf, verbose=False)[0]
        else:
            r = modele.track(img, imgsz=args.imgsz, conf=args.conf, tracker="bytetrack.yaml",
                             persist=True, verbose=False)[0]
        temps_inference.append(time.time() - t0)
        n_images += 1
        images_seconde += 1

        if r.boxes.id is not None:
            for i in r.boxes.id.int().tolist():
                vus[i] += 1

        annotee = r.plot()
        if ecrivain is None:
            h, w = annotee.shape[:2]
            ecrivain = cv2.VideoWriter(args.sortie, cv2.VideoWriter_fourcc(*"mp4v"), 5, (w, h))
        ecrivain.write(annotee)

        if args.afficher:
            cv2.imshow("Ghalogram - oranges", annotee)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break

        maintenant = time.time()
        if maintenant - derniere_info >= 1:
            comptees = sum(1 for n in vus.values() if n >= args.min_images)
            t = temperature_cpu()
            print(f"{images_seconde:2d} img/s | oranges visibles : {len(r.boxes):2d} | "
                  f"comptées : {comptees:3d}" + (f" | CPU {t:.0f} °C" if t else ""))
            images_seconde = 0
            derniere_info = maintenant
finally:
    fermer_source()
    if ecrivain is not None:
        ecrivain.release()
    if args.afficher:
        cv2.destroyAllWindows()

# ---------- Résumé ----------
duree = time.time() - debut
if n_images == 0:
    raise SystemExit("Aucune image lue : vérifie la caméra (rpicam-hello) ou le fichier vidéo.")
tri = sorted(temps_inference[3:] or temps_inference)       # on ignore les 3 premières (préchauffage)
mediane_ms = tri[len(tri) // 2] * 1000
comptees = sum(1 for n in vus.values() if n >= args.min_images)
print("\n========== RÉSUMÉ ==========")
print(f"Modèle               : {args.modele}  (entrée {args.imgsz} px, conf {args.conf})")
print(f"Mode                 : {'détection seule' if args.sans_suivi else 'détection + ByteTrack'}")
print(f"Images traitées      : {n_images} en {duree:.1f} s  ->  {n_images / duree:.1f} img/s en moyenne")
print(f"Temps par image      : {mediane_ms:.0f} ms (médiane, modèle seul)")
if not args.sans_suivi:
    print(f"Numéros différents   : {len(vus)}")
    print(f"Oranges comptées     : {comptees}  (vues dans au moins {args.min_images} images)")
t = temperature_cpu()
if t:
    print(f"Température CPU fin  : {t:.0f} °C  (au-delà de ~80 °C le Pi 4 ralentit : prévoir un radiateur)")
print(f"Vidéo annotée        : {Path(args.sortie).resolve()}")
