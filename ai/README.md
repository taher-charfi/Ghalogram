# Orange detection model

YOLO11n, one class (`orange`), trained at 416 px on the "Oranges in the field" dataset (photos of orange trees in 9 light conditions, with every fruit labelled).

| Folder | Content |
|---|---|
| `training/` | `entrainement_oranges_yolo11n.ipynb` (training notebook); training outputs: `results.csv` / `results.png`, precision/recall/F1 curves, confusion matrix, sample batches; `notes_test_par_condition.csv` (results per light condition) |
| `weights/` | `best.pt` (PyTorch, Ultralytics) · `best.onnx` (server, ONNX Runtime; copied to `software/backend/models/oranges-yolo11n.onnx`) · `best_ncnn_model/` (Raspberry Pi, NCNN) |
| `laptop/` | `essayer_modele.py`: run the model on photos, a video or the webcam; `resultats/`: examples |
| `pi/` | `test_oranges_pi.py`: the model on the Raspberry Pi with its camera (or a video): detection + ByteTrack tracking, speed and count |

## Measured results

| Test | Result |
|---|---|
| Per condition (25 photos each) | afternoon sun 0.67 · afternoon cloud/rain 0.76–0.84 · morning, evening, night, indoor 0.89–0.98 |
| Raspberry Pi 4 (4 GB), NCNN, 416 px | **≈ 315 ms per image, 3 images/s**, CPU 57 °C |
| Laptop CPU | ≈ 30–40 ms per image |

Known weaknesses: fruit in strong afternoon sun is missed more often; round orange objects can be taken for an orange.

## Run

```bash
python laptop/essayer_modele.py --source photo_or_folder.jpg              # laptop (pip install ultralytics)
python pi/test_oranges_pi.py --duree 30 --afficher                        # on the Pi, in the folder that holds best_ncnn_model/
```
On the Pi: Raspberry Pi OS 64-bit, a Python environment created with `--system-site-packages` (for picamera2), then `pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu` and `pip install ultralytics ncnn`.

Licence: weights derived from Ultralytics YOLO11 (AGPL-3.0).
