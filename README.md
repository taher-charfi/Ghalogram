# Ghalogram

**Team Orbis · IEEE SUP'COM SB · TSYP 14 · AOTN challenge · Phase 3 (prototype)**

> *Know what your harvest weighs before you sell it on the tree.*

In Tunisia's citrus orchards most of the crop is sold **on the tree** ("vente sur pied"), months before the
harvest, on a price agreed by eye. The grower does not know how many kilograms hang on the trees, the buyer does not
either, and neither can prove a figure to the other. Ghalogram gives them a **measured, sealed and verifiable
estimate**: an operator walks the orchard with a camera **wand**, a phone app guides the walk, and a server turns the
counts into a report with **the kilograms on the trees, an honest 90 % range, a fair on-tree price and the state of
the fruit**. Anyone holding the report can check that it was not changed. Cooperatives add up their members' reports
into a volume they can safely promise to buyers.

> **Try it in 5 minutes** — double-click **`start_demo.bat`** (Windows) or run
> **`./start_demo.sh`** (macOS / Linux), then open http://localhost:8000. Step-by-step tour, demo accounts, the field
> app and the wand without hardware: **[GETTING_STARTED.md](GETTING_STARTED.md)**.

<p align="center">
  <img src="hardware/photos/canne_assemblee/01_canne_vue_ensemble.jpeg" height="300" alt="The wand">
  &nbsp;
  <img src="docs/readme/essai-comptage.jpg" height="300" alt="Live count in the orchard">
</p>
<p align="center"><sub>The wand we built, and the phone app counting oranges live in a real orchard (26 November 2026)</sub></p>

## Contents

1. [How it works, end to end](#1-how-it-works-end-to-end)
2. [The wand (hardware)](#2-the-wand-hardware)
3. [The field app](#3-the-field-app)
4. [The web site](#4-the-web-site)
5. [The orange detection model](#5-the-orange-detection-model)
6. [From counts to a sealed report](#6-from-counts-to-a-sealed-report)
7. [Field trial, 26 November 2026](#7-field-trial-26-november-2026)
8. [What is real, what is simulated, what comes next](#8-what-is-real-what-is-simulated-what-comes-next)
9. [Repository, running and tests](#9-repository-running-and-tests)

---

## 1. How it works, end to end

| Step | Who | Where | What happens |
|---|---|---|---|
| 1. Request | grower | web `/demande` | places the orchard on a satellite map (tap, coordinates or Google **Plus Code**), says why he wants the measure, sees the **price**, picks a day; phone confirmed by a code; gets a private tracking link |
| 2. Planning | Ghalogram team | web `/bo` | schedules the visit, assigns an operator, prepares the messages to the grower |
| 3. Orchard plan | server + operator | app | outline, row direction and **tree grid read on the satellite image**, zones by vigour; the operator checks it on site |
| 4. Route | app | app | **row sections drawn at random** (4 per zone + 2 reserves used only if the trees are very uneven); the draw is recorded so the server can redo it |
| 5. Walk | operator + wand | orchard | walks each section filming one side; **presses the button at each trunk**; the wand counts the oranges **tree by tree** |
| 6. Close sweeps | wand | orchard | on trees **drawn at random**, the wand asks to sweep one part of the tree from close (alley/row side × high/middle/low); this corrects for fruit hidden in the canopy |
| 7. Upload | app | → server | the full message log of the visit is uploaded |
| 8. Seal | server | server | checks every message against the contract, **re-runs every random draw**, estimates, prices, grades, **signs the report (Ed25519)** |
| 9. Report | grower, buyer | web `/r/…` + PDF | kilograms with a 90 % range, fair price, sell-or-pick advice, fruit state, map, photos, QR code |
| 10. Verify | anyone | web `/v` | types the code or drops the PDF: the signature tells whether one figure was changed |
| 11. Cooperative | coop manager | web `/c` | volume of its member orchards and the volume it can promise with 90 % confidence |

---

## 2. The wand (hardware)

<p align="center">
  <img src="hardware/photos/canne_assemblee/04_boitier_ouvert_raspberry_pi.jpeg" height="320" alt="Head box open">
  &nbsp;
  <img src="hardware/photos/canne_assemblee/02_poignee_bouton.jpeg" height="320" alt="Handle with the button">
</p>
<p align="center"><sub>Head box open (Raspberry Pi 4, camera ribbon, fan in the lid) · the handle and its push button.
More photos: <a href="hardware/photos/canne_assemblee/">hardware/photos/canne_assemblee/</a></sub></p>

**What it is.** A pole carried on the forearm. The **head** at the front holds a **Raspberry Pi 4** and a **Camera
Module v2.1**; it turns on an indexed hinge (0°, 90° left, 90° right) to film the trees beside the operator. The
**handle** has the push button; a power bank sits under the tube; the phone is clipped in front of the hand. All
plastic parts are 3D-printed from our own CAD, written as Python code.

**What the wand program does** ([`software/wand_pi/`](software/wand_pi/), starts by itself at power-on, no screen):

- **Bluetooth Low Energy** link to the phone (name `GH-W-0001`), JSON messages defined by our
  [data contract](software/contract/data-contract.md).
- **Vision**: camera 640×480 → our **YOLO11n** model (NCNN, ~3 images/s on the Pi 4) → **ByteTrack** tracking: each
  orange gets a number and is counted once.
- **Tree-by-tree counting**: each orange goes to the trunk press nearest in time; per tree it also records the level
  of the fruit, the side, the size and the image quality.
- **Random stops and close sweeps** with a verifiable draw (`sha256-v1`, identical on the wand, the phone and the
  server); a coverage meter shows which part of the tree is left to sweep.
- **Warnings**: tree missed (GPS distance), walking too fast, blurred or dark image, overheating.
- **Live camera view** sent to the app (a box around each orange), and a lab mode to test the model on its own.
- **IMU (MPU-6050) and 60 GHz radar (Acconeer XM125)** from our Phase 2.1 design: drivers, orientation filter and
  "hidden fruit behind the leaves" fusion are **written and tested in simulation** (`imu.py`, `radar.py`,
  `fusion.py`, 13 tests); the sensors are not mounted on this prototype yet.

<p align="center">
  <img src="hardware/impression/apercu_pieces.png" width="100%" alt="Some of the printed parts, from their STL files">
</p>
<p align="center"><sub>A few of the 3D-printed parts, rendered from their STL files: head box, handle, forearm rest,
tube plug with the hinge fork, phone ball joint</sub></p>

**Make one**: [hardware/README.md](hardware/README.md) lists the **14 STL files** (18 printed pieces) with the role,
size and print settings of each, what to buy, the screws, and the assembly in 9 steps. The CAD code in
[`hardware/cad/`](hardware/cad/) regenerates every STL.

---

## 3. The field app

Flutter app for Android ([`software/field_app/`](software/field_app/)), used by the operator. We tested it as an APK
built from this code on the operator's phone, in the lab and in a real orchard.

**During the real visit (26 November 2026):**

<p align="center">
  <img src="docs/readme/essai-balayage-96.jpg" width="300" alt="Close sweep at a random stop">
</p>
<p align="center"><sub>A close sweep at a stop drawn at random: the part of the tree to sweep, the coverage (96 %)
and the fruit found</sub></p>

The live camera view of the wand while walking is the second picture at the top of this page. Other screens (visits,
preparation, sealed result) are in [docs/report/img/](docs/report/img/).

Without the wand, the same app measures in **photo mode**: one photo per tree, counted on the server by the same
model ([screen](docs/report/img/field-photo-analysed.jpg)).

---

## 4. The web site

Served by the same server ([`software/web/`](software/web/)), in French and Arabic, light and dark.

<p align="center">
  <img src="docs/readme/site-accueil.jpg" width="760" alt="Home page">
</p>
<p align="center">
  <img src="docs/report/img/report-hero.jpg" width="375" alt="Sealed report">
  &nbsp;
  <img src="docs/report/img/verify.jpg" width="375" alt="Verification">
</p>
<p align="center"><sub>Home page · a sealed report (kilograms, 90 % range, fair price) · checking a report on <code>/v</code></sub></p>

Pages: `/` home, `/demande` grower request on a satellite map, `/suivi` tracking, `/r/…` sealed report and its PDF,
`/v` verification, `/c` cooperative, `/bo` back-office, `/docs` API. More screens: [docs/report/img/](docs/report/img/) and
[docs/demande-et-verger/](docs/demande-et-verger/).

---

## 5. The orange detection model

**YOLO11n**, one class (`orange`), trained at **416 px** for 100 epochs on the public **"Oranges in the field"**
dataset (orange trees photographed in 9 light conditions, every fruit labelled). Notebook, curves and weights in
[`ai/`](ai/).

| Measure | Result |
|---|---|
| Validation (best epoch 72) | precision **0.843** · recall **0.719** · **mAP50 0.785** · mAP50-95 0.430 |
| Test set, 758 images | precision 0.832 · recall 0.709 · **mAP50 0.775** |
| Raspberry Pi 4, NCNN, 416 px | **≈ 315 ms per image, ~3 images/s**, CPU at 57 °C |
| Laptop CPU | 30-40 ms per image |

**Per light condition** (test set, mAP50):

| Morning cloud | Afternoon rain | Evening cloud | Evening sun | Morning sun | Afternoon cloud | Night | Indoor | **Afternoon sun** |
|---|---|---|---|---|---|---|---|---|
| 0.903 | 0.886 | 0.884 | 0.874 | 0.791 | 0.788 | 0.744 | 0.718 | **0.671** |

<p align="center">
  <img src="ai/training/results.png" height="280" alt="Training curves">
  &nbsp;
  <img src="ai/training/val_batch0_pred.jpg" height="280" alt="Predictions on validation images">
</p>
<p align="center"><sub>Training curves (losses, precision, recall, mAP) · predictions on validation images.
Other figures (PR curve, confusion matrix): <a href="ai/training/">ai/training/</a></sub></p>

The same weights run in three places: `best_ncnn_model/` on the wand, `best.onnx` on the server (photo mode, ONNX
Runtime, photos cut into tiles so small fruit keeps the scale the model learned), `best.pt` for training.
**Weak point**: strong afternoon sun (more missed fruit); round orange objects can be taken for oranges. Next:
retrain with images from Tunisian orchards, starting with those of the field trial.

### Test on a real Tunisian orchard

A photo (4032 × 3024) and a 7-second video taken with a phone in the orchard we visited, on the morning of the field
trial (26 November 2026, overcast). The model had **never seen this orchard**: same weights, same settings as above.

| Test | How | Result |
|---|---|---|
| Photo, 4032 × 3024 | server photo mode (whole photo + overlapping tiles, boxes cut at the tile edges merged) | **253 oranges detected**, mean confidence 0.70, 0.6 s on a laptop CPU |
| Same photo, one pass | shrunk to 416 px, like one wand image | 78 oranges: small, distant fruit needs the tiles, or a closer camera (the wand) |
| Video, 7 s, 212 images | wand pipeline (640 px images, ByteTrack, an orange counted once when tracked on ≥ 2 images) | **104 oranges counted**, up to 49 on one image |

<p align="center">
  <img src="docs/readme/verger-detection.jpg" width="62%" alt="253 oranges detected on one photo of a real tree">
</p>
<p align="center">
  <img src="docs/readme/verger-video.jpg" width="49%" alt="Video frame, each orange keeps its tracking number">
  <img src="docs/readme/verger-comptage.png" width="49%" alt="Count along the video">
</p>
<p align="center"><sub>253 oranges found on one photo, including small and partly hidden fruit · in the video each
orange keeps its number from image to image · the count grows steadily as new fruit enters the image</sub></p>

These are detections, not an accuracy figure: nobody counted these fruits by hand, and the video also sweeps the
trees behind, so its count is not the crop of one tree. Hand counts and picked, weighed trees are the next step;
these images will be the first Tunisian ones added to the training set.

---

## 6. From counts to a sealed report

The walking count misses fruit hidden inside the canopy; Ghalogram corrects it with **random close sweeps**, the
method of our Phase 2.1 blueprint ([`engine.py`](software/backend/app/estimation/engine.py)):

1. walking count of every tree passed;
2. close sweeps on **tree parts drawn at random** by the wand, each with a known probability;
3. on the drawn parts, the ratio *close count / walking count*, per side (alley, row), corrects every walked tree;
4. division by the close-sweep detection rate; expansion to each zone (trees in the zone / trees walked);
5. kilograms from the measured diameters and a size→weight model per variety;
6. **90 % range by bootstrap** (walked sections, stops and the detection rate resampled);
7. fair on-tree price, sell-or-pick comparison, size grades, ripeness, damage, and **seven quality checks** giving a
   grade A/B/C; one of them re-runs every random draw: a mismatch gives grade C.

The report is then **signed with Ed25519**: changing a single figure breaks the signature, which anyone checks on `/v`.

**Accuracy on simulated orchards** (150 orchards per size, true crop known, [`software/mock/`](software/mock/)):

| Orchard | Error of the estimate | True crop inside the 90 % range | Average half-width |
|---|---|---|---|
| 300 trees | +0.6 % ± 5.3 % | **145 / 150 (97 %)** | ±12.0 % |
| 200 trees | +1.0 % ± 6.9 % | **143 / 150 (95 %)** | ±13.7 % |

These figures come from our simulator; the real accuracy will be measured by picking and weighing trees (section 8).

### The server: from an upload to a sealed report

The server ([`software/backend/`](software/backend/), FastAPI) trusts nobody, not even our own app. When the app sends
a visit at the end of the walk (`POST /sessions`,
[`services.ingest_session`](software/backend/app/services.py)), it goes through these steps in order. If any of them
fails, the visit is refused with the reason:

1. **Contract**: every message of the visit's log is checked against the
   [JSON Schema of the data contract](software/contract/wand-messages.schema.json); a message of unknown type is refused.
2. **Who and where**: the visit must match a known orchard (same variety) and a planned visit **assigned to this
   operator**, with the **owner's consent** recorded.
3. **Photos**: every photo the log refers to must have been uploaded by this operator for this visit, with the same
   SHA-256 fingerprint.
4. **Estimate**: the server recomputes everything from the raw log (the figure on the phone is only a preview) and
   **re-runs every random draw**; a draw that does not match lowers the report to grade C.
5. **Seal**: the report, which also carries the fingerprint of the uploaded log, is written as canonical JSON, hashed
   (SHA-256) and **signed with Ed25519** ([`sealing.py`](software/backend/app/sealing.py)). It gets a verification
   code and a private link, and the visit is marked done.

The same upload sent twice returns the same report. A refused visit (for example, too few random stops) can be
completed in the field and sent again. Once a visit is sealed, different content under its id is refused.

Around this core, the server also:

- reads the orchard on the satellite image: row direction and spacing by Fourier transform, tree grid, crowns,
  vigour zones ([`app/geo/`](software/backend/app/geo/));
- runs the grower's request: price, days offered, phone code, messages ([`app/booking/`](software/backend/app/booking/));
- counts oranges on photos with the same YOLO11n in ONNX Runtime, for the photo mode
  ([`app/vision/`](software/backend/app/vision/));
- makes the two-page PDF with the signed report attached inside ([`pdf_report.py`](software/backend/app/pdf_report.py));
- serves the web pages and the API (`/docs`).

Full technical reference: [ARCHITECTURE.md](ARCHITECTURE.md).

---

## 7. Field trial, 26 November 2026

We visited a real farm in **Marja, Slimane (Cap Bon)** and tested every component of the project, from A to Z, as a
complete illustration of the product:

1. **Request**: a farmer's request was made on the request page `/demande` (request GH-D-93CG: a clementine orchard
   of 1.07 ha traced on the satellite map, 400 trees declared, a price of 75 DT and an estimated duration of 57 min).
2. **Planning**: the visit was scheduled in the back-office and the message for the farmer was prepared.
3. **On site**: the operator checked the orchard plan in the field app.
4. **Walk**: the visit with the wand was then started in the app.

<p align="center">
  <img src="docs/readme/essai-operateur.jpg" height="300" alt="The operator walking in the orchard with the wand">
  &nbsp;
  <img src="docs/readme/essai-vue-direct.jpg" height="300" alt="Live view in the field app">
</p>
<p align="center"><sub>The operator walks in the orchard with the wand: camera head at the tip of the tube, phone
holder, grip with the push button · live view in the field app: each blue box is an orange seen and counted</sub></p>

The full upload of the session and the sealed report of this orchard were not completed during the trial.

**What we learned:**

1. **The operator needs to see.** With no screen on the wand, nobody knew what the camera saw, which led to the live
   view and the GPS guide.
2. **Real farmers do not have what a form asks for.** The owner of the orchard only knew a Google Maps Plus Code,
   not coordinates. The request page now accepts coordinates, a Google Maps link or a Plus Code. "Locate me" did
   nothing on the request page (HTTP): the server now also serves HTTPS, and the cause of a failure is shown.
3. **The weakest link is the field network.** The upload happens at the end of the visit and needs a connection,
   which is why offline work is the first product step.

---

## 8. What is real, what is simulated, what comes next

| Part | Status |
|---|---|
| Wand: Pi 4, camera, button, Bluetooth, live view, printed body | **built and used in a real orchard** |
| Orange detector | **trained and measured** (mAP50 0.785 validation, 0.775 test; ~3 images/s on the Pi) |
| Field app, server, web site, sealing, verification, cooperative | **working**, automated tests, used in the field trial |
| Accuracy of the kilograms | **measured on simulated orchards only** (95-97 % of true crops inside the 90 % range) |
| IMU and 60 GHz radar | **code written and tested in simulation**; sensors not mounted yet |

**Next**: calibrate in the field (pick and weigh trees, measure the real error); retrain the model with Tunisian
orchard images (afternoon sun); faster vision (Pi 5 or an AI accelerator); mount the IMU and the radar; a built-in
battery and a sealed head.

---

## 9. Repository, running and tests

| Folder | What is in it |
|---|---|
| [`software/`](software/) | API server (estimation, photo analysis, Ed25519 sealing, PDF reports), web pages, Flutter field app, **wand program for the Raspberry Pi** (`software/wand_pi/`), data contract wand ↔ software, simulated orchards |
| [`ai/`](ai/) | orange detection model: training notebook and results, weights (PyTorch, ONNX, NCNN), test scripts for the laptop and the Pi |
| [`hardware/`](hardware/) | the 3D design as code, the STL of every printed part with its role, what to buy, assembly, photos of the wand |
| [`docs/`](docs/) | challenge deliverables (Phase 1, 2.1, 2.2), architecture and features guide (PDF), grower request (FR), images of this page |

```
Ghalograme_phase3/
├── README.md · GETTING_STARTED.md · ARCHITECTURE.md · start_demo.bat · start_demo.sh
├── software/
│   ├── backend/         FastAPI server
│   ├── web/             web pages served by the server
│   ├── field_app/       Flutter operator app (Bluetooth wand or one photo per tree)
│   ├── wand_pi/         wand program on the Raspberry Pi (Bluetooth, vision, counting, IMU, radar)
│   ├── contract/        data contract wand <-> software (messages, Bluetooth service, JSON Schema)
│   └── mock/            simulated orchards and wand sessions (tests, demos)
├── ai/
│   ├── training/        notebook, curves, confusion matrix, results per light condition
│   ├── weights/         best.pt · best.onnx · best_ncnn_model/
│   ├── laptop/          try the model on photos, videos or the webcam
│   └── pi/              the model on the Raspberry Pi with its camera
├── hardware/
│   ├── cad/             the 3D design as code (CadQuery): generates every STL
│   ├── impression/stl/  STL of every printed part (described in hardware/README.md)
│   └── photos/canne_assemblee/   photos of the assembled wand
└── docs/
    ├── livrables/       Phase 1.pdf · Phase 2.1.pdf · Phase 2.2.pdf
    ├── demande-et-verger/   grower request and orchard layout (FR)
    ├── readme/          images of this page (field trial, home page)
    ├── report/          sources of the architecture PDF
    └── Ghalogram-Architecture-and-Features.pdf
```

**Run it** (Python 3.11+): `start_demo.bat` / `./start_demo.sh` installs the server, creates demo data (12 sealed
reports through the real pipeline) and starts it; the guided tour is in [GETTING_STARTED.md](GETTING_STARTED.md). By hand:

```bash
cd software/backend
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev,vision]"     # macOS/Linux: .venv/bin/python ; vision = real orange detector
.venv/Scripts/alembic upgrade head                        # creates dev.db (SQLite)
.venv/Scripts/python -m app.cli seed-demo                 # demo accounts, orchards, visits
.venv/Scripts/python -m app.cli seed-coop-demo            # a cooperative with 12 sealed reports
.venv/Scripts/python -m uvicorn app.main:app --port 8000
```

Pages: `/` home · `/demande` grower request · `/bo` back-office · `/c` cooperative · `/v` verification · `/docs` API.
Demo logins (local database only, password printed by `seed-demo`): `admin@ghalogram.tn` (back-office),
`amine@ghalogram.tn` (field app), `elamal@example.tn` (cooperative).
Field app: `cd software/field_app && flutter pub get && flutter run`. Wand: [software/wand_pi/README.md](software/wand_pi/README.md).

**Tests**

```bash
cd software/backend && .venv/Scripts/python -m pytest                  # API, estimation, sealing, detector
cd software && backend/.venv/Scripts/python -m pytest wand_pi/tests    # wand program (no Bluetooth needed)
cd software/field_app && flutter analyze && flutter test
```

**Further reading**: [ARCHITECTURE.md](ARCHITECTURE.md) (technical reference),
[docs/Ghalogram-Architecture-and-Features.pdf](docs/Ghalogram-Architecture-and-Features.pdf) (the product with
screenshots), [software/contract/data-contract.md](software/contract/data-contract.md) (Bluetooth service and
messages), [ai/README.md](ai/README.md), [hardware/README.md](hardware/README.md), [docs/livrables/](docs/livrables/).

**Not in this repository**: the "Oranges in the field" dataset (≈ 800 MB, public, goes in `ai/data/`); Python
environments and Flutter builds (rebuilt by the commands above); `software/backend/.env`, `.keys/`, `dev.db`,
`media/` (secrets and local data, **never commit them**); videos (too large for the repository).

**Licences**: the detector's weights come from Ultralytics YOLO11 (AGPL-3.0, recorded in the ONNX metadata); the
licence of the final product must be decided before any commercial use.
