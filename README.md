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
  <img src="hardware/photos/canne_assemblee/01_canne_vue_ensemble.jpeg" width="32%" alt="The wand">
  <img src="docs/readme/essai-comptage.jpg" width="18%" alt="Live count in the orchard">
  <img src="docs/readme/site-accueil.jpg" width="44%" alt="Web site home page">
</p>
<p align="center"><sub>The wand we built · the field app counting oranges live in a real orchard (26 Nov 2026) · the web site</sub></p>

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

<table>
<tr>
<td width="50%"><img src="hardware/photos/canne_assemblee/01_canne_vue_ensemble.jpeg" alt="Whole wand"><br><sub>The whole wand on its Ø25 mm tube: forearm rest, power-bank box, handle with the push button</sub></td>
<td width="50%"><img src="hardware/photos/canne_assemblee/04_boitier_ouvert_raspberry_pi.jpeg" alt="Head open"><br><sub>Head box open: Raspberry Pi 4, camera ribbon, button wires, 5 V fan in the lid</sub></td>
</tr>
<tr>
<td><img src="hardware/photos/canne_assemblee/02_poignee_bouton.jpeg" alt="Handle"><br><sub>Handle: short press = a trunk passes the camera; long press = start/end a section</sub></td>
<td><img src="hardware/photos/canne_assemblee/06_support_telephone.jpeg" alt="Phone holder"><br><sub>Phone holder on the tube (our printed ball joint + a bike holder): the operator reads the app while walking</sub></td>
</tr>
</table>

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

**Make one**: [hardware/README.md](hardware/README.md) lists the **14 STL files** (18 printed pieces) with the role,
size and print settings of each, what to buy, the screws, and the assembly in 9 steps. The CAD code in
[`hardware/cad/`](hardware/cad/) regenerates every STL.

---

## 3. The field app

Flutter app for Android ([`software/field_app/`](software/field_app/)), used by the operator. We tested it as an APK
built from this code on the operator's phone, in the lab and in a real orchard.

**In the real orchard (screen recording, 26 November 2026):**

<table>
<tr>
<td width="25%"><img src="docs/readme/essai-comptage.jpg" alt="Live count"></td>
<td width="25%"><img src="docs/readme/essai-balayage.jpg" alt="Close sweep"></td>
<td width="25%"><img src="docs/readme/essai-balayage-fini.jpg" alt="Sweep done"></td>
<td width="25%"><img src="docs/readme/essai-parcours.jpg" alt="Route progress"></td>
</tr>
<tr>
<td><sub><b>Walking</b>: the wand's camera seen live, a box around each orange tracked (19 on this image), 2.1 images/s, the button guide</sub></td>
<td><sub><b>Random stop</b>: "sweep the alley side, middle of the tree"; 89 % of the part covered, 11 fruits found so far</sub></td>
<td><sub><b>Sweep done</b>: part covered, 4 fruits found; the walk resumes</sub></td>
<td><sub><b>Route</b>: sections walked (green ✓), current section (orange), 37 trees, 289 fruits seen, 4 stops, a first harvest preview</sub></td>
</tr>
</table>

**All the screens** (captured by the app's screen tests on demo data):

<table>
<tr>
<td width="20%"><img src="docs/report/img/field-visits.jpg" alt="Visits"><br><sub>Visits of the day and the paired wand</sub></td>
<td width="20%"><img src="docs/report/img/field-prepare.jpg" alt="Prepare"><br><sub>Prepare: orchard plan, drawn route, pre-start checks</sub></td>
<td width="20%"><img src="docs/report/img/field-walk.jpg" alt="Walk"><br><sub>Guided walk: section, trees, counts</sub></td>
<td width="20%"><img src="docs/report/img/field-sweep.jpg" alt="Sweep"><br><sub>Close sweep with its coverage ring</sub></td>
<td width="20%"><img src="docs/report/img/field-result.jpg" alt="Result"><br><sub>Sealed result back in the app</sub></td>
</tr>
</table>

Without the wand, the same app measures in **photo mode**: one photo per tree, counted on the server by the same
model ([screen](docs/report/img/field-photo-analysed.jpg)).

---

## 4. The web site

Served by the same server ([`software/web/`](software/web/)), in French and Arabic, light and dark.

<table>
<tr>
<td width="50%"><img src="docs/readme/site-accueil.jpg" alt="Home"><br><sub><b>Home</b> <code>/</code>: what Ghalogram does, in four steps</sub></td>
<td width="50%"><img src="docs/demande-et-verger/img/1-verger.jpg" alt="Request"><br><sub><b>Grower request</b> <code>/demande</code>: the orchard on the satellite map, then need, day, contact, summary</sub></td>
</tr>
<tr>
<td><img src="docs/report/img/report-hero.jpg" alt="Report"><br><sub><b>Sealed report</b> <code>/r/…</code>: kilograms with the 90 % range, fair price, sell-or-pick advice</sub></td>
<td><img src="docs/report/img/report-map.jpg" alt="Report map"><br><sub>Report: map of the trees measured, fruit state, size grades</sub></td>
</tr>
<tr>
<td><img src="docs/report/img/verify.jpg" alt="Verify"><br><sub><b>Verification</b> <code>/v</code>: code or PDF → signature checked</sub></td>
<td><img src="docs/report/img/coop-hero.jpg" alt="Cooperative"><br><sub><b>Cooperative</b> <code>/c</code>: total volume and the volume safe to promise</sub></td>
</tr>
<tr>
<td><img src="docs/report/img/bo-overview.jpg" alt="Back-office"><br><sub><b>Back-office</b> <code>/bo</code>: requests, rounds, messages, visits, reports, accuracy</sub></td>
<td><img src="docs/report/img/pdf-report-1.jpg" alt="PDF" width="70%"><br><sub>Report PDF (2 pages, signed report attached inside)</sub></td>
</tr>
</table>

More: the request flow step by step in [docs/demande-et-verger/](docs/demande-et-verger/), the API at `/docs`.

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

<table>
<tr>
<td width="50%"><img src="ai/training/results.png" alt="Training curves"><br><sub>Training curves: losses, precision, recall, mAP over the epochs</sub></td>
<td width="50%"><img src="ai/training/BoxPR_curve.png" alt="PR curve"><br><sub>Precision-recall curve</sub></td>
</tr>
<tr>
<td><img src="ai/training/val_batch0_pred.jpg" alt="Predictions"><br><sub>Predictions on validation images</sub></td>
<td><img src="ai/training/confusion_matrix_normalized.png" alt="Confusion matrix"><br><sub>Normalized confusion matrix</sub></td>
</tr>
</table>

The same weights run in three places: `best_ncnn_model/` on the wand, `best.onnx` on the server (photo mode, ONNX
Runtime, photos cut into tiles so small fruit keeps the scale the model learned), `best.pt` for training.
**Weak point**: strong afternoon sun (more missed fruit); round orange objects can be taken for oranges. Next:
retrain with images from Tunisian orchards, starting with those of the field trial.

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

---

## 7. Field trial, 26 November 2026

We took the whole chain to a real **clementine orchard in Cap Bon**. The phone shared its connection; the wand and a
laptop running the server joined it.

| Time | What we did | Result |
|---|---|---|
| 10:07 | The grower's request made on `/demande` from a phone | request created: 1.07 ha outline, price shown (75 DT), day chosen |
| 10:10 | The team scheduled it in `/bo` | visit created, message to the grower prepared |
| 10:22 | The operator checked the orchard plan in the app | grid of **86 trees on 9 rows** read on the satellite image, confirmed on site |
| 11:24-11:31 | **Walk with the wand** | **39 trees** walked, **289 oranges** seen, **4 random stops** swept (up to 14 fruits found on one part), 7 min 27 s |

**Problems met and what we changed:**

1. **"Locate me" did nothing** on the request page opened on the phone: browsers give the position only to HTTPS
   sites. → The server now also serves HTTPS, and the button says why it fails.
2. **The grower did not know his coordinates**, only a Google **Plus Code**. → The request page accepts coordinates,
   a Google Maps link or a Plus Code (short codes completed as Google does).
3. **The upload of the visit was refused** by the server: *"unknown type 'lab_state'"*. A message of the wand's lab
   mode, still on its way when the visit started, entered the visit's log, and the server accepts only contract
   messages. The server did its job (it never seals what it cannot check), but the visit has to be measured again.
   → Fixed on both sides: the app keeps lab messages out of a visit's log, and the wand no longer sends them during
   a visit.
4. Before the trial, from our lab tests: automatic start of the wand (no screen in the field), **live camera view**
   in the app (the operator did not know what the camera saw), **GPS guide**, Bluetooth packet size on Android 14.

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
