# Ghalogram

**Team Orbis · IEEE SUP'COM SB · TSYP 14 · AOTN challenge · Phase 3 (prototype)**

Ghalogram measures the crop on an orchard's trees before an on-tree sale ("vente sur pied"). An operator walks the orchard with a wand (or takes one photo per tree with a phone); the software turns that into a **sealed, verifiable report**: kilograms on the trees with a 90 % range, a fair on-tree price and the state of the fruit. Cooperatives add up their members' reports into a volume they can promise to buyers.

> **Jury: test the prototype in 5 minutes** — double-click **`start_demo.bat`** (Windows) or run
> **`./start_demo.sh`** (macOS / Linux), then open http://localhost:8000. Step-by-step tour, demo accounts and the
> Android app: **[JURY.md](JURY.md)**. The Android app (APK) is on the [Releases](https://github.com/taher-charfi/Ghalogram/releases) page.

## The product in four parts

| Folder | Part | What is in it |
|---|---|---|
| [`software/`](software/) | **Software** | API server (estimation, photo analysis, Ed25519 sealing, PDF reports), web pages (grower request, report, verification, cooperative, back-office), Flutter field app, **wand program for the Raspberry Pi** (`software/wand_pi/`), the data contract between wand and software |
| [`ai/`](ai/) | **Orange detection model** | YOLO11n trained on the "Oranges in the field" dataset: training notebook and results, weights (PyTorch, ONNX for the server, NCNN for the Raspberry Pi), test scripts for the laptop and the Pi |
| [`hardware/`](hardware/) | **The wand** | Parametric CAD scripts, printed parts (STL, print plates), design pages (concepts, retained head, hinge, wiring), build photos |
| [`docs/`](docs/) | **Documents** | Challenge deliverables (Phase 1, 2.1, 2.2), architecture and features guide (PDF), grower request and orchard layout (FR) |

```
Ghalograme_phase3/
├── README.md            ← this page
├── ARCHITECTURE.md      ← technical reference: components, data model, API, setup, tests, limits
├── software/
│   ├── backend/         FastAPI server
│   ├── web/             web pages served by the server
│   ├── field_app/       Flutter operator app (Bluetooth wand or one photo per tree)
│   ├── wand_pi/         wand program on the Raspberry Pi (Bluetooth, session, counting)
│   ├── contract/        data contract wand <-> software (messages, Bluetooth service, JSON Schema)
│   └── mock/            simulated orchards and wand sessions (tests, demos)
├── ai/
│   ├── training/        notebook, curves, confusion matrix, results per light condition
│   ├── weights/         best.pt · best.onnx · best_ncnn_model/
│   ├── laptop/          try the model on photos, videos or the webcam
│   └── pi/              the model on the Raspberry Pi with its camera
├── hardware/
│   ├── cad/             CAD scripts (CadQuery) and their data (cad/out/)
│   ├── designs/         generated design pages (open in a browser)
│   ├── impression/      STL of every printed part and print plates
│   ├── forearm_rest/    forearm rest (script + STL)
│   └── photos/          printers, fixing, wiring, camera, phone holder
└── docs/
    ├── livrables/       Phase 1.pdf · Phase 2.1.pdf · Phase 2.2.pdf
    ├── demande-et-verger/   grower request and orchard layout (FR)
    ├── report/          sources of the architecture PDF
    └── Ghalogram-Architecture-and-Features.pdf
```

## Where to start

| Read | For |
|---|---|
| [docs/Ghalogram-Architecture-and-Features.pdf](docs/Ghalogram-Architecture-and-Features.pdf) | The whole product explained with screenshots |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Technical reference |
| [software/contract/data-contract.md](software/contract/data-contract.md) | How the wand and the software talk (Bluetooth service, messages) |
| [ai/README.md](ai/README.md) | The orange detector: data, training, accuracy per light condition, speed on the Pi |
| [hardware/README.md](hardware/README.md) | The wand: retained design, printed parts, wiring |
| [docs/livrables/](docs/livrables/) | Challenge deliverables |

## Run it locally

Requirements: Python 3.11+, Flutter 3.x (field app).

Quickest: `start_demo.bat` / `./start_demo.sh` do all the server steps below ([JURY.md](JURY.md)).

```bash
cd software/backend
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev,vision]"     # macOS/Linux: .venv/bin/python ; vision = real orange detector
.venv/Scripts/alembic upgrade head                        # creates dev.db (SQLite)
.venv/Scripts/python -m app.cli seed-demo                 # demo coop, operator, orchards, visits
.venv/Scripts/python -m uvicorn app.main:app --port 8000
```

Open http://localhost:8000/ (home page), `/demande` (grower request), `/bo` (back-office), `/c` (cooperative), `/v` (verification), `/docs` (API).
Field app: `cd software/field_app && flutter pub get && flutter run`. Wand program: see [software/wand_pi/README.md](software/wand_pi/README.md).

Demo logins (local database only), password printed by `seed-demo`: `admin@ghalogram.tn` (back-office), `amine@ghalogram.tn` (field app), `elamal@example.tn` (cooperative).

## Tests

```bash
cd software/backend && .venv/Scripts/python -m pytest          # API, estimation, sealing, detector
cd software && backend/.venv/Scripts/python -m pytest wand_pi/tests    # wand program (no Bluetooth needed)
cd software/field_app && flutter analyze && flutter test
```

## Not in this repository

| What | Why | Where to get it |
|---|---|---|
| "Oranges in the field" dataset (≈ 800 MB) | too large for GitHub | public dataset used for training; download it again and put it in `ai/data/` (git-ignored) |
| Python environments (`.venv/`), Flutter build outputs | rebuilt by the commands above | — |
| `software/backend/.env`, `.keys/` (report signing key), `dev.db`, `media/` | secrets and local data | created locally; **never commit them** |
| Demo video | too large | link given in the Phase 3 submission |

## Licences

The orange detector's weights come from Ultralytics YOLO11 (AGPL-3.0, recorded in the ONNX file metadata); the licence of the final product must be decided before any commercial use.
