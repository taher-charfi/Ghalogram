"""
Ghalogram - essayer le modèle d'oranges sur le PC portable.

Une seule commande, 4 façons de l'utiliser (--source) :
  une photo      : python essayer_modele.py --source photo.jpg
  un dossier     : python essayer_modele.py --source "chemin/vers/dossier"
  une vidéo      : python essayer_modele.py --source essai.mp4      (avec suivi + comptage)
  la webcam      : python essayer_modele.py --source 0              (avec suivi + comptage, touche q pour quitter)

Résultat : images/vidéo annotées (boîtes autour des oranges) dans le dossier resultats/,
et le nombre d'oranges affiché dans le terminal.

Options utiles :
  --conf 0.36        seuil de confiance (plus bas = trouve plus d'oranges mais plus d'erreurs)
  --modele ../weights/best_ncnn_model   tester le modèle NCNN, celui qui ira sur le Pi
"""
import argparse
import collections
import time
from pathlib import Path

import cv2
from ultralytics import YOLO

ICI = Path(__file__).resolve().parent
IMAGES = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}

p = argparse.ArgumentParser(description="Essayer le détecteur d'oranges Ghalogram")
p.add_argument("--source", required=True, help="photo, dossier, vidéo, ou 0 pour la webcam")
p.add_argument("--modele", default=str(ICI.parent / "weights" / "best.pt"))
p.add_argument("--imgsz", type=int, default=416, help="même taille qu'à l'entraînement")
p.add_argument("--conf", type=float, default=0.36, help="0.36 = meilleur F1 sur le test")
p.add_argument("--min-images", type=int, default=5, help="vidéo : une orange doit être vue N fois pour compter")
p.add_argument("--max", type=int, default=50, help="dossier : nombre max d'images traitées")
args = p.parse_args()

sortie = ICI / "resultats"
sortie.mkdir(exist_ok=True)
modele = YOLO(args.modele, task="detect")
src = args.source


def photos(chemin):
    r = modele.predict(chemin, imgsz=args.imgsz, conf=args.conf, verbose=False)[0]
    nom = sortie / (Path(chemin).stem + "_detecte.jpg")
    cv2.imwrite(str(nom), r.plot())
    print(f"{Path(chemin).name:45s} {len(r.boxes):3d} oranges  ->  {nom.name}")
    return len(r.boxes)


if src.isdigit() or Path(src).suffix.lower() not in IMAGES and Path(src).is_file():
    # ---------- Vidéo ou webcam : détection + ByteTrack + comptage ----------
    webcam = src.isdigit()
    cap = cv2.VideoCapture(int(src) if webcam else src)
    if not cap.isOpened():
        raise SystemExit(f"Impossible d'ouvrir {src}")
    vus = collections.Counter()
    ecrivain, n, debut = None, 0, time.time()
    nom = sortie / ("webcam_detecte.mp4" if webcam else Path(src).stem + "_detecte.mp4")
    while True:
        ok, img = cap.read()
        if not ok:
            break
        r = modele.track(img, imgsz=args.imgsz, conf=args.conf, tracker="bytetrack.yaml",
                         persist=True, verbose=False)[0]
        if r.boxes.id is not None:
            for i in r.boxes.id.int().tolist():
                vus[i] += 1
        comptees = sum(1 for v in vus.values() if v >= args.min_images)
        img_ann = r.plot()
        cv2.putText(img_ann, f"visibles: {len(r.boxes)}  comptees: {comptees}", (10, 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 255, 255), 2)
        if ecrivain is None:
            h, w = img_ann.shape[:2]
            ecrivain = cv2.VideoWriter(str(nom), cv2.VideoWriter_fourcc(*"mp4v"), 15, (w, h))
        ecrivain.write(img_ann)
        cv2.imshow("Ghalogram - q pour quitter", img_ann)
        n += 1
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break
    cap.release()
    if ecrivain:
        ecrivain.release()
    cv2.destroyAllWindows()
    duree = time.time() - debut
    print(f"\nImages traitées : {n} en {duree:.1f} s ({n / max(duree, 1e-6):.1f} img/s)")
    print(f"Oranges comptées : {sum(1 for v in vus.values() if v >= args.min_images)} "
          f"(vues dans au moins {args.min_images} images)")
    print(f"Vidéo annotée : {nom}")

elif Path(src).is_dir():
    # ---------- Dossier de photos ----------
    fichiers = sorted(f for f in Path(src).rglob("*") if f.suffix.lower() in IMAGES)[: args.max]
    if not fichiers:
        raise SystemExit("Aucune image trouvée dans ce dossier.")
    total = sum(photos(str(f)) for f in fichiers)
    print(f"\n{len(fichiers)} images, {total} oranges détectées. Résultats dans {sortie}")

elif Path(src).is_file():
    # ---------- Une seule photo ----------
    photos(src)
    print(f"Résultat dans {sortie}")
else:
    raise SystemExit(f"Introuvable : {src}")
