# Ghalogram — system architecture and user guide

**Team Orbis · IEEE SUP'COM SB · TSYP 14 · AOTN challenge**

Ghalogram measures the crop on an orchard's trees before an on-tree sale ("vente sur pied"). A trained operator walks the orchard with the wand. The software turns what the wand sees into a **sealed, verifiable report**: kilograms on the trees, an honest 90 % range, a fair on-tree price and the state of the fruit. Cooperatives (SMSA) add up their members' reports into a volume they can promise to buyers.

A designed PDF of the architecture, the pages and the features, with screenshots of every screen: [docs/Ghalogram-Architecture-and-Features.pdf](docs/Ghalogram-Architecture-and-Features.pdf).

Grower requests (web booking, owner consent, tours, SMS queue) and the orchard outline and tree grid checked on site have their own illustrated guide, in French: **[docs/demande-et-verger/README.md](docs/demande-et-verger/README.md)**.

This document describes the software only. The wand's hardware and the fruit-detection model are built by the rest of the team; they connect to the software through the [data contract](software/contract/data-contract.md).

---

## Contents

1. [The system at a glance](#1-the-system-at-a-glance)
2. [Repository layout](#2-repository-layout)
3. [Components](#3-components)
4. [Data model and access rights](#4-data-model-and-access-rights)
5. [Main flows](#5-main-flows)
6. [API reference](#6-api-reference)
7. [Running everything locally](#7-running-everything-locally)
8. [How to use each part](#8-how-to-use-each-part)
9. [Configuration](#9-configuration)
10. [Tests](#10-tests)
11. [Before production](#11-before-production)
12. [Known limitations and next steps](#12-known-limitations-and-next-steps)

---

## 1. The system at a glance

```mermaid
flowchart LR
  subgraph Field["In the orchard"]
    W["Wand<br/>camera · radar · IMU<br/>Raspberry Pi 5<br/><i>hardware + AI team</i>"]
    A["Field app (Flutter)<br/>operator's phone"]
    W <-- "BLE messages<br/>data contract v1.1" --> A
  end

  subgraph Server["Ghalogram server (FastAPI)"]
    API["REST API"]
    EST["Estimation engine"]
    SEAL["Ed25519 sealing"]
    DB[("PostgreSQL<br/>SQLite in dev")]
    WEB["Web pages<br/>/r · /v · /c · /bo<br/>/demande · /suivi · /accord"]
    API --> EST --> SEAL --> DB
    API --- DB
    WEB --- API
  end

  A -- "HTTPS: visits, orchard plan,<br/>session upload" --> API
  C["Client<br/>grower · owner · khaddar"] -- "request, link or QR code" --> WEB
  K["Cooperative manager"] -- "login" --> WEB
  G["Ghalogram team"] -- "login" --> WEB
  X["Anyone holding a report"] -- "verification code" --> WEB
```

| Part | Who uses it | What it does | Technology |
|---|---|---|---|
| **Wand** | Operator | Counts fruit while walking, draws random stops, sweeps them up close | Hardware team (Raspberry Pi 5, depth camera, 60 GHz radar) |
| **Data contract** | Hardware and software teams | Defines every message between wand and phone | Markdown + JSON Schema |
| **Field app** | Operator | Visits of the day, guided walk and sweeps (Bluetooth wand or one photo per tree), upload, sealed result | Flutter (Android/iOS; web for development) |
| **Photo analysis** | Server | Counts fruit on each tree photo and close photo with the team's YOLO11n orange detector (demo analyser when the model file is absent) | Python, ONNX Runtime, Pillow |
| **API server** | All apps | Accounts, orchards, visits, session intake, estimation, sealing, verification, cooperative totals | Python 3.11+, FastAPI, SQLAlchemy, Alembic |
| **Estimation engine** | Server | Turns a session into kilograms with a 90 % range | Pure Python module |
| **Client report** `/r/…` | Grower, owner, khaddar | The sealed report, readable on a phone, no login; photo gallery; PDF download | HTML/CSS/JS served by the API; PDF with ReportLab |
| **Verification** `/v/…` | Anyone | Checks a report code, a report PDF or a report file | Same |
| **Cooperative space** `/c` | SMSA manager | Members' volume, safe-to-commit volume, contract planner | Same |
| **Back-office** `/bo` | Ghalogram team | Requests, tours, messages to send, visits, orchards, customers, reports, accuracy, accounts | Same |
| **Grower request** `/demande` · `/suivi/…` · `/accord/…` | Grower, absent owner | Ask for a visit on a satellite map, see the price, pick a day, follow or cancel; owner's consent | Same + Leaflet; `app/booking/` |
| **Orchard layout** | Operator, on site | Outline, row direction and spacings (read on satellite imagery), tree grid, missing trees | `app/geo/` (NumPy FFT); `flutter_map` in the app |
| **Mock wand** | Developers, demos, tests | Simulates a virtual orchard and a full wand session | Python |

---

## 2. Repository layout

```
Ghalograme_phase3/
├── README.md                      ← overview of the whole project
├── ARCHITECTURE.md                ← this document
├── ai/                            ← orange detection model: training, weights (PyTorch, ONNX, NCNN), test scripts
├── hardware/                      ← the wand: printed parts (STL), assembly, CAD scripts, photos
├── docs/                          ← designed PDF of this guide and its sources, deliverables (docs/livrables/),
│                                    grower request and orchard layout (docs/demande-et-verger/)
└── software/
    ├── contract/                  ← agreement between the wand and the software
    │   ├── data-contract.md
    │   └── wand-messages.schema.json
    ├── mock/
    │   ├── generate_session.py    ← virtual orchard + simulated wand session (tests, demo data, field-app screen tests)
    │   └── tree_photos.py         ← synthetic tree and close-up photos (demos, tests, screenshots)
    ├── wand_pi/                   ← wand program on the Raspberry Pi: Bluetooth peripheral of the data contract
    │                                (steps A-C done: service, session, status, resend, summary; see its README)
    ├── backend/                   ← API server
    │   ├── app/
    │   │   ├── main.py            ← FastAPI app, routes, serves the web pages
    │   │   ├── config.py          ← settings read from .env
    │   │   ├── models.py          ← database tables
    │   │   ├── schemas.py         ← request/response shapes
    │   │   ├── security.py        ← passwords (argon2), login tokens (JWT), roles
    │   │   ├── contract.py        ← validates uploaded sessions against the JSON Schema
    │   │   ├── estimation/        ← engine.py (method) + reference.py (calibration, prices)
    │   │   ├── sealing.py         ← canonical JSON, SHA-256, Ed25519 signature, verification codes
    │   │   ├── services.py        ← session intake → report; cooperative totals
    │   │   ├── photos.py          ← tree photos: storage, checks at upload, link to the report
    │   │   ├── vision/detector.py ← YOLO11n orange detector (ONNX Runtime, tiles, NMS)
    │   │   ├── vision/analyzer.py ← photo analysis: detections → contract fields (demo analyser without the model)
    │   │   ├── pdf_report.py      ← report PDF with the signed report attached; reads it back for /v
    │   │   ├── pdf_assets/        ← Poppins fonts and logo for the PDF and the annotated photos
    │   │   ├── booking/           ← grower requests: price, days offered, phone codes, messages, life cycle
    │   │   ├── geo/               ← orchard outline, tree grid, row detection on satellite imagery
    │   │   ├── routers/           ← auth, field app, reports & verification, cooperatives, back-office,
    │   │   │                        requests (public + back-office)
    │   │   └── cli.py             ← signing key, admin account, demo data
    │   ├── migrations/            ← Alembic database migrations
    │   ├── tests/                 ← API tests on simulated sessions
    │   ├── pyproject.toml
    │   └── .env.example
    ├── field_app/                 ← Flutter operator app
    │   ├── lib/
    │   │   ├── api.dart, app_state.dart
    │   │   ├── wand/              ← WandLink interface, BleWand + scanner, BLE framing, CameraWand (photo per tree)
    │   │   ├── session/           ← route planner, recorder (logs messages, assembles the bundle)
    │   │   ├── field/gps.dart     ← phone GPS, one gps_fix per second during the walk
    │   │   ├── screens/           ← login, home tabs (visits, wand, profile), prepare, check the orchard
    │   │   │                        (layout_screen), walk & sweep, result
    │   │   └── widgets/           ← design components, orchard map, tree parts, wand panel
    │   ├── assets/                ← logo, Poppins fonts (bundled: works offline)
    │   └── test/                  ← BLE framing, route planner, screen renders with a test-only fake wand
    └── web/                       ← pages served by the API
        ├── index.html, styles.css, logo.png, logo-mark.png
        ├── app.js                 ← routing, report page /r, verification /v
        ├── coop.js                ← cooperative space /c
        ├── bo.js                  ← back-office /bo
        ├── bo-requests.js         ← back-office: requests, tours, messages
        ├── demande/               ← grower request /demande, tracking /suivi, owner consent /accord
        └── i18n.js                ← French and Arabic strings
```

---

## 3. Components

### 3.1 Data contract (wand ↔ software)

[`software/contract/data-contract.md`](software/contract/data-contract.md) is the agreement with the hardware/AI team. Small JSON messages travel over Bluetooth Low Energy (≤ 2 KB each); 3D point clouds stay on the wand and are only referenced.

| Direction | Message | Meaning |
|---|---|---|
| phone → wand | `session_start` | orchard, variety, planned route, stop policy, random seed |
| phone → wand | `gps_fix`, `control` | position every second; pause / resume / end |
| wand → phone | `tree_observed` | one per tree: walking count, count per canopy part, diameter histogram, image quality |
| wand → phone | `stop_request` | the wand drew this tree for a close sweep, with the **exact draw probabilities** |
| wand → phone | `sweep_progress`, `sweep_result` | coverage while sweeping; close count, diameters, ripeness, damage, radar flags |
| wand → phone | `status`, `session_summary` | battery, step of the walk, warnings (too fast, blur, tree skipped…); totals at the end |
| phone → wand | `route_update` (v1.1) | reserve sections activated because the trees of a zone differ a lot |

v1.1 (contract §10) adds one-sided sections (each walked once, camera on one side), the button semantics of the wand, and the draw method `sha256-v1`: the stop draw is a SHA-256 of `seed` and `tree_id`, identical in Python (wand, server) and Dart (app), so the server **re-runs every draw** and reports it in the quality checks.

At the end, the phone uploads a **session bundle**: orchard snapshot, route, stop policy, seed and the full message log. The server recomputes everything from this log; the phone's live figure is only a preview.

### 3.2 Field app (Flutter)

The operator's tool, connected to the real wand over Bluetooth. Screens: **login → today's visits** (with the paired wand's state) **→ wand pairing → prepare** (orchard map with the drawn route, pre-start checks: wand, battery, GPS, owner's consent) **→ guided walk** (status strip, progress per section, trees coloured on the map, live preview) **→ sweep** (part of the tree to sweep, coverage meter, fruit found, radar, draw) **→ upload → sealed report** (kilograms, range, grade, verification code, share link).

- `wand/ble_wand.dart`: `BleWand` (flutter_reactive_ble, BSD licence) and `WandScanner`; automatic reconnection; gaps in `seq` trigger a `resend_request`. Transport defined in contract §1.1.
- `session/route_planner.dart` draws the walked sections (contract §10.1): per zone, 6 rows by systematic sampling with a random start, 10 trees each, seen from one side (alley and camera side given to the operator); 2 of the 6 are **reserves**. The seed is logged in the bundle.
- `session/recorder.dart` activates a zone's reserves (`route_update`) when the walk counts of its 4 core sections have a coefficient of variation above 0.35 (adaptive sampling; the rule looks at the spread only, never at the level).
- `session/stop_draw.dart`: the `sha256-v1` draw used in photo mode (same function as the wand and the server).
- `field/gps.dart` sends one `gps_fix` per second to the wand while walking.
- `session/recorder.dart` logs every message in both directions and builds the bundle exactly as the contract describes.
- The earlier version that replayed a simulated session is kept on the git branch `simulation-prototype`.
- French interface; green/orange design shared with the web pages (§3.8); light and dark mode.

### 3.2b Photo per tree

Without the wand, the operator measures with the phone camera (or a computer's webcam in the browser): one photo per tree along the drawn route, and a close photo of each part the draw picks. `wand/camera_wand.dart` turns each analysed photo into the same contract messages as the wand, so the bundle, estimator and seal do not change. The server stores the photos (`MEDIA_DIR`), analyses them (`app/vision/analyzer.py` with the team's orange detector, see *Fruit detection* below), seals their SHA-256 into the report, and the client report shows them in a gallery. Contract §9 describes the exchange. The mode is chosen in the app's **Canne** tab (Photo par arbre · Canne Bluetooth); without a camera, **Importer une photo** takes image files.

### 3.3 API server (FastAPI)

One server provides the REST API **and** serves the web pages, so report links, QR codes and verification share one address.

- **Accounts and roles:** argon2 password hashes, JWT login tokens, three roles (§4). Customers have no login: they are profiles, and get their reports by share link.
- **Session intake** (`POST /sessions`), in `services.ingest_session`:
  1. the bundle is checked against the JSON Schema of the contract;
  2. it is matched to the orchard and to a visit assigned to this operator, **with the owner's consent recorded**;
  3. the estimation engine computes the report;
  4. every photo the session references must have been uploaded by this operator for this session, with the same SHA-256;
  5. the report is sealed and stored, its photos are linked to it, and the visit is marked done.
  Uploading the same session twice returns the same report. A **refused** session (for example too few random stops) can be completed in the field and sent again; once sealed, a session is closed and different content under its id is refused.
- **Photos** (`POST /operator/photos`): stored in `MEDIA_DIR` (original and annotated copy), analysed, answered with the contract fields and the annotated photo.
- **Report PDF** (`GET /public/reports/{token}/pdf`): two designed A4 pages (estimate, price, fruit state, photos, seal with QR code). The exact signed report is attached inside the PDF, so the PDF itself can be checked on `/v`.
- **Database:** PostgreSQL in production (JSONB columns), SQLite in development and tests; schema managed by Alembic.

### 3.4 Estimation engine

`backend/app/estimation/engine.py` implements the method of the Phase 2.1 blueprint (section II-E):

1. The walking count of every tree passed (misses fruit hidden in the canopy).
2. Close sweeps on tree parts **drawn at random by the wand**, each with a known probability.
3. The ratio close / walking count on the drawn parts, computed separately for the alley face and the row face, corrects the walking count of every walked tree.
4. Division by the close-sweep detection rate (calibrated per species on harvested trees).
5. Expansion to each zone (trees in the zone / trees walked).
6. Kilograms from the measured diameters and a size→weight model per variety.
7. **90 % range** by bootstrap: walked sections, stops and the detection rate are resampled.

It also produces the fair on-tree price, the sell-or-pick comparison, size grades, ripeness, damage, the per-tree map, the "range after each stop" curve and six quality checks that give the report grade (A / B / C).

Each drawn part weighs (trees in its zone / trees walked in its zone) / π. Only walked sections are resampled by the
bootstrap (reserves that were not activated are left out). A seventh check, **draws**, re-runs the `sha256-v1` draw
on every tree of the bundle; a mismatch gives grade C.

Validation on simulated orchards (`software/mock/validate_estimator.py`, 150 orchards per size, seeds 2000–2149):

| Orchard | Version | Error of the estimate | True crop inside the 90 % range | Average half-width |
|---|---|---|---|---|
| 300 trees | v1.0 route, old engine | −1.6 % ± 6.6 % | 133 / 150 (89 %) | ±11.2 % |
| 300 trees | v1.1 route, current engine | +0.6 % ± 5.3 % | 145 / 150 (97 %) | ±12.0 % |
| 200 trees | v1.0 route, old engine | −1.6 % ± 5.9 % | 133 / 150 (89 %) | ±10.9 % |
| 200 trees | v1.1 route, current engine | +1.0 % ± 6.9 % | 143 / 150 (95 %) | ±13.7 % |

Details in [software/README.md](software/README.md#estimator-validation-on-the-simulator).

These numbers come from our simulator. The field trial (pick and weigh trees) must measure the real values.

### 3.5 Sealing and verification

`backend/app/sealing.py`:

- The report is written as **canonical JSON** (sorted keys, no spaces, UTF-8).
- Its **SHA-256** is the fingerprint; the server **signs it with Ed25519**. The private key never leaves the server; the public key is published at `/verify/key`.
- The **verification code** (e.g. `GH-27NS-YVQ5`) is derived from the fingerprint and printed on the report with a QR code.
- The server keeps a registry of every fingerprint it issued. A report can be **revoked**; its page and its verification then say so.
- Anyone can check a code on `/v/…`, or drop the report PDF or JSON file (`POST /verify/file`): any change, even one digit, is detected.
- The SHA-256 of every field photo is part of the signed report, so a photo cannot be swapped afterwards.

### 3.6 Web pages

All served by the API from `software/web/`; plain HTML/CSS/JavaScript modules, no build step.

| Page | Address | For | Content |
|---|---|---|---|
| Client report | `/r/{share_token}` | grower, owner, khaddar | estimate and range, fair price, sell-or-pick, orchard map, fruit state, measured spots, field photos with the fruit found, confidence curve, quality checks, seal with QR code, PDF download |
| Verification | `/v` or `/v/{code}` | anyone | check by code; check a report PDF or JSON file |
| Cooperative space | `/c` | SMSA manager (login) | total and safe-to-commit volume, forward-contract planner, varieties, members table linked to reports, map, harvest readiness, visits, contract usage |
| Back-office | `/bo` | Ghalogram team (login) | overview, **requests, tours, messages to send**, visits, customer profiles, orchards, reports (revoke, weighed harvest), accuracy, accounts |
| Grower request | `/demande` | grower (no login, phone code) | 5 steps: orchard on a satellite map (pin, optional outline), need and deadline, price and day (tour days first), contact and consent, summary |
| Request tracking | `/suivi/{token}` | grower | progress, appointment, orchards, reports; move or cancel |
| Owner's consent | `/accord/{token}` | absent owner | who asks, which orchard, what the operator does; agree or refuse |

Client report, verification, cooperative space and the grower request pages are in **French and Arabic** (right to left); the back-office is French only. All pages work in light and dark mode and on a phone.

### 3.7 Mock wand

`software/mock/generate_session.py` (contract v1.1: one-sided sections, reserves, `sha256-v1` draws) builds a virtual orchard with a known true crop (zones, varieties, fruit hidden in the canopy) and produces the exact messages the real wand will send. It is used by the backend tests, by `seed-coop-demo`, and by the field app's screen tests (`test/fixtures/session_32.json`). `tree_photos.py` draws synthetic tree and close-up photos that go through the real upload and analysis path.

```bash
python software/mock/generate_session.py --seed 32     # writes software/mock/out/
python software/mock/tree_photos.py OUT_DIR 6          # tree_00.jpg…, close_00.jpg…
python software/mock/validate_estimator.py --seeds 150 # estimator error and range coverage on simulated orchards
```


### 3.7b Wand program (Raspberry Pi)

`software/wand_pi/` (details in its [README](software/wand_pi/README.md)) is the program of the wand itself:

- `links.py`: Bluetooth peripheral (`bless` on BlueZ) with the RX / TX / INFO characteristics of contract §1.1;
- `vision.py`: camera (or video) → YOLO11n NCNN → ByteTrack, in its own thread (~3 images/s on a Pi 4);
- `counting.py`: the operator clicks the handle button when a trunk is in front of the camera; each fruit goes to the
  tree whose click is closest in time; level from the height in the image, face from the time distance to the trunk,
  diameter from the box size at an assumed distance;
- `draw.py`: the `sha256-v1` stop draw; `session.py`: the state machine (wait for a section → walk → stop → sweep);
- `button.py`: GPIO button (long press = start / end a section, short press = trunk or sweep start / end), or the
  keyboard; `systemd/ghalo-canne.service`: start at boot.

`python canne.py --console --video FILE --clics-auto 4` replays a video with automatic clicks, to show the whole
flow without an orchard.

Head sensors of the design (v0.4.0, off on the current prototype): `imu.py` (MPU-6050, orientation filter),
`radar.py` (Acconeer XM125 60 GHz) and `fusion.py` (radar flags behind the leaf wall, confirmed by the camera with
the IMU pose; swept-area map of a stop). Fruit level from the camera elevation, `too_fast` on fast head swings,
coverage from the orientation; radar flags are reported, never counted (contract §11).

### 3.7c Satellite: vigour zones and crowns

`backend/app/geo/canopy.py` measures the canopy cover around every grid point on the imagery the server already reads
for row detection (or an uploaded drone orthophoto, `POST /operator/orchards/{code}/orthophoto`). It gives each tree
a `vigour` and a `crown_m`, and **suggests** the places with no crown as empty (the operator confirms them in the
app). `geo/zoning.py` then cuts the rows into 1–4 contiguous bands of similar vigour by dynamic programming (same
zone format, `zones_method: "vigour"`); without imagery the equal bands stay. `geo/sentinel.py` can use Sentinel-2
NDVI instead (optional extra `[satellite]`, off by default). Google Maps imagery must not be analysed automatically
(terms of use): drone or licensed imagery is the recommended source.

### 3.8 Design

Shared by the field app and the web pages, built around the logo: **green first** (deep forest `#0B4527` → green `#14713D` → lime `#8CC63F`) and **warm orange second** (`#F28C28`) for what needs attention now (the drawn route, the part to sweep, the 90 % range, the main field action). Pale leaf background, white rounded cards with soft shadows, green gradient headers with an aerial-orchard pattern and glass panels, pill buttons, Poppins type, smooth entrance and count-up animations. The field app adds a floating pill navigation (Visites · Canne · Profil), a slide-to-start control so a measurement never starts by accident, and a full-screen orange sweep view with a coverage ring. Tokens: `field_app/lib/theme.dart` and `web/styles.css`; components: `field_app/lib/widgets/ui.dart`; logo: `field_app/assets/brand/logo_mark.png`, `web/logo-mark.png`.

---

## 4. Data model and access rights

```mermaid
erDiagram
  COOP ||--o{ CUSTOMER : "has members"
  CUSTOMER ||--o{ ORCHARD : owns
  CUSTOMER ||--o{ VISIT : orders
  ORCHARD ||--o{ VISIT : "is measured in"
  USER ||--o{ VISIT : "operator of"
  VISIT ||--o| WAND_SESSION : "produces"
  WAND_SESSION ||--|| REPORT : "is sealed into"
  REPORT ||--o| GROUND_TRUTH : "checked by"
```

| Table | Holds |
|---|---|
| `coops` | cooperative, season, reports included in the season contract |
| `customers` | whoever orders reports: grower, absentee owner, khaddar, coop |
| `users` | logins of the Ghalogram team and of cooperative managers, with a role (linked to their coop for a manager) |
| `orchards` | code, variety, trees, location, zones, satellite tree positions |
| `visits` | planned measurement: date, operator, price, **owner's consent**, status |
| `wand_sessions` | uploaded bundle (full message log) and its fingerprint |
| `reports` | the exact signed text, fingerprint, signature, verification code, share token, bootstrap draws |
| `tree_photos` | photos taken in the field, their analysis, the report they belong to (files in `MEDIA_DIR`) |
| `ground_truths` | weighed harvest after the sale, to measure accuracy |

| Role | Can |
|---|---|
| `operator` | see visits assigned to them, download the orchard plan, upload sessions, see reports they produced |
| `coop_manager` | see their cooperative's dashboard and members' reports |
| `admin` | everything in the back-office |
| *(no login)* | open a report with its share link; verify a code or a file. This is how customers (growers, owners, khaddars) read their reports: they are profiles in `customers`, without account or password |

A report that a user may not see answers "not found", so report codes cannot be probed.

---

## 5. Main flows

### 5.1 From a visit to a sealed report

```mermaid
sequenceDiagram
  actor Admin
  actor Operator
  participant App as Field app
  participant Wand
  participant API
  actor Client
  Admin->>API: create visit (orchard, date, operator, consent)
  Operator->>App: open today's visits
  App->>API: GET /operator/visits, GET orchard plan
  Operator->>App: Start measurement
  App->>API: POST /operator/visits/{id}/start
  App->>Wand: session_start (route, stop policy, seed)
  loop every tree
    Wand-->>App: tree_observed
    opt tree drawn at random
      Wand-->>App: stop_request
      Operator->>Wand: sweeps the part shown on the phone
      Wand-->>App: sweep_progress… sweep_result
    end
  end
  Operator->>App: Finish and send
  App->>Wand: control: end
  Wand-->>App: session_summary
  App->>API: POST /sessions (bundle)
  API->>API: validate → estimate → seal (Ed25519) → store
  API-->>App: report: kg, range, grade, code, share link
  App-->>Client: share link / QR code
  Client->>API: GET /r/{token}
```

In **photo-per-tree** mode the phone plays the wand's part: for each tree it uploads the photo (`POST /operator/photos`), receives the analysis and logs `tree_observed` with a `photo` reference; it runs the stop draw itself (same formula, same seed) and, for a drawn tree, uploads the close photo and logs `sweep_result`. The rest of the flow is identical.

### 5.2 Checking a report

The buyer receives the report (link, printout or file). On `/v/{code}` the server shows what it registered for that code (orchard, estimate, date, fingerprint). If the buyer uploads the file, the server recomputes its fingerprint and checks the Ed25519 signature: **authentic**, **modified** or **revoked**.

### 5.3 Cooperative commitment

For each measured orchard the server keeps 1,000 bootstrap outcomes. The cooperative total is drawn by adding one outcome of each orchard; orchards not measured yet are projected from measured orchards of the same variety. The **safe-to-commit volume** is the 10th percentile: the cooperative holds at least that much with 90 % confidence. The planner on `/c` gives the chance of delivering any volume.

### 5.4 Proving accuracy

After the harvest, the Ghalogram team asks the owner for the weighed kilograms and records them in the back-office. `/bo/precision` compares estimates with weighed harvests: average error, bias and the share of harvests inside the announced range (target 90 %). These figures feed recalibration of the size→weight tables and of the close-sweep detection rate.

---

## 6. API reference

Interactive documentation: **http://localhost:8000/docs** when the server runs.

| Area | Endpoint | Role |
|---|---|---|
| Login | `POST /auth/token` (form: username, password) · `GET /auth/me` | all |
| Field app | `GET /operator/visits` · `POST /operator/visits/{id}/start` · `GET /operator/orchards/{code}/plan` · `POST /operator/orchards/{code}/row-hint` · `POST /operator/orchards/{code}/layout/preview` · `PUT /operator/orchards/{code}/layout` · `POST /operator/photos` · `POST /sessions` | operator |
| Grower request | `GET /public/requests/config` · `POST /public/requests/phone/start` · `POST /public/requests/phone/verify` · `POST /public/requests/quote` · `POST /public/requests` · `GET /public/requests/track/{token}` (+ `/days`, `/move`, `/cancel`) · `GET,POST /public/requests/consent/{token}` | none (private links) |
| Requests back-office | `GET,POST /admin/requests` · `GET /admin/requests/{id}` · `POST /admin/requests/{id}/schedule` · `POST /admin/requests/{id}/consent` · `POST /admin/requests/{id}/reject` · `GET,POST /admin/tours` · `DELETE /admin/tours/{id}` · `GET /admin/messages` · `POST /admin/messages/{id}/sent` | admin |
| Reports | `GET /reports` · `GET /reports/{code}` · `POST /reports/{code}/ground-truth` | by role |
| Public | `GET /public/reports/{share_token}` · `GET /public/reports/{share_token}/pdf` · `GET /public/reports/{share_token}/photos/{photo_id}` · `GET /verify/key` · `GET /verify/{code}` · `POST /verify/{code}/check` · `POST /verify/file` · `GET /health` | none |
| Cooperatives | `GET /coops/mine` · `GET /coops/{id}/dashboard` · `GET /coops/{id}/volume` · `GET /coops/{id}/commitment?kg=` | coop manager, admin |
| Back-office | `GET /admin/overview` · `GET,POST /admin/visits` · `PATCH /admin/visits/{id}` · `GET,POST /admin/orchards` · `GET,POST /admin/customers` · `PATCH /admin/customers/{id}` · `GET,POST /admin/coops` · `GET,POST /admin/users` · `PATCH /admin/users/{id}` · `GET /admin/reports` · `POST /admin/reports/{code}/revoke` · `GET /admin/accuracy` | admin |

Web pages: `/r/{share_token}`, `/v`, `/v/{code}`, `/c`, `/bo`, `/bo/{section}`, `/demande`, `/suivi/{token}`, `/accord/{token}`. Details of the request API: [docs/demande-et-verger §8](docs/demande-et-verger/README.md#8-api).

---

## 7. Running everything locally

### Prerequisites

- Python 3.11 or newer
- Flutter 3.x (for the field app; the web target is enough for development)
- PostgreSQL only for production-like runs: development uses a SQLite file by default

### 7.1 Server and web pages

```bash
cd software/backend
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev,vision]"   # on macOS/Linux: .venv/bin/python ; vision = real orange detector
.venv/Scripts/alembic upgrade head                      # creates dev.db
.venv/Scripts/python -m app.cli seed-demo               # demo coop, operator, 2 orchards, visits
.venv/Scripts/python -m app.cli seed-coop-demo          # optional: 18-orchard cooperative, 12 measured
.venv/Scripts/python -m uvicorn app.main:app --port 8000
```

Then open:

| Page | Address |
|---|---|
| API documentation | http://localhost:8000/docs |
| Home page (growers) | http://localhost:8000/ |
| Verification | http://localhost:8000/v |
| Cooperative space | http://localhost:8000/c |
| Back-office | http://localhost:8000/bo |
| A client report | the share link returned after an upload, or "Ouvrir" in `/bo/rapports` |

The Ed25519 signing key is created automatically in `software/backend/.keys/` on first start in development.

### 7.2 Field app

```bash
cd software/field_app
flutter pub get
flutter run -d <android or iOS phone>     # Bluetooth needs a phone
flutter run -d chrome                     # photo-per-tree mode with the computer's webcam, or imported photos
```

The server address is set on the login screen (**Réglages**, top right) or later in **Profil → Serveur**; on a phone it is the computer's address on the local network, not `localhost`. The measuring mode (Photo par arbre · Canne Bluetooth) and wand pairing are in the **Canne** tab.

### 7.3 Demo accounts

All demo accounts use the password printed by `seed-demo`. They exist only in your local database.

| Account | Role | Use it for |
|---|---|---|
| `amine@ghalogram.tn` | operator | field app |
| `elamal@example.tn` | coop manager | cooperative space `/c` |
| `admin@ghalogram.tn` | admin | back-office `/bo` |

To start again from an empty database, delete `software/backend/dev.db` and rerun the commands of 7.1.

### 7.4 Preview configurations

`.claude/launch.json` defines `ghalogram-api` (the server on port 8000) and `ghalogram-field-web` (serves `software/field_app/build/web` on port 8080 after `flutter build web`).

---

## 8. How to use each part

### Operator (field app)

1. Log in. The **Visites** tab lists the visits assigned to you; a visit without the owner's consent cannot be started.
2. In the **Canne** tab, choose the mode: **Photo par arbre** (phone camera) or **Canne Bluetooth** (search, pair; the wand is remembered).
3. Open a visit: check the orchard map with the route drawn at random, the pre-start checks (wand, battery, GPS, consent), then **Glisser pour démarrer**.
4. Walk the route section by section.
   - *Wand:* the app gives the section ("Rang 5, arbres T3 → T12, allée 5, caméra à gauche"). Long press on the button to start, then one click each time a trunk is in front of the camera; trees fill in on the map; slow down when the app asks. A long press ends the section early.
   - *Photo:* the app says which tree is next ("Rang 4, côté gauche"); frame the whole tree and shoot. Each photo comes back with the fruit circled.
5. When the draw picks a tree, the screen turns orange and shows the part ("côté rang · milieu"). With the wand, click to start the sweep, sweep the part at 30–50 cm, click again to end; in photo mode, take a close photo of that part. You never choose the trees: the draw does. **Arrêt inaccessible** skips a part only if it is unsafe.
6. At the end, **Terminer et envoyer**. The server recalculates and seals the report; you get the tonnes, the range, the grade and the **verification code**. Share the report link with the client. If the server refuses the session (too few stops), complete it in the field and send again.

### Client (grower, owner, khaddar)

1. Open the link or scan the QR code: no account needed.
2. Read the estimate and its range, the fair on-tree price and the sell-or-pick comparison before negotiating. The photos taken in the orchard are in the report.
3. **Télécharger** saves the report as a PDF to send by WhatsApp or e-mail, or to print.
4. To prove the report is genuine, share the code: the buyer checks it on `/v`, or drops the PDF there.

### Cooperative manager

1. Log in on `/c`.
2. **Volume sûr à engager** is what you can promise with 90 % confidence. Switch between measured orchards only and the projection with orchards still to measure, and filter by variety.
3. In **Contrats à terme**, move the volume to see the chance of delivering it and the contract value at your price.
4. The members table links to each sealed report; **Maturité** helps order picking and deliveries; **Prochaines visites** shows grouped measurement days.

### Ghalogram team (back-office)

1. Log in on `/bo` with an admin account.
2. **Clients:** the profiles of all customers (they have no login): filter by type, search, last measurement and next visit. A client's page shows the profile (editable), their orchards, reports (copy the link to send it again by WhatsApp or SMS), visits and what they ordered.
3. **Vergers:** all orchards with search; add an orchard to an existing client.
4. **Visites:** plan a visit, assign an operator, record the owner's consent (required before measuring).
5. **Rapports:** open or revoke a report; after the sale, record the weighed harvest.
6. **Précision:** follow the accuracy KPI against weighed harvests.
7. **Accès**, two pages, each with its own add button; deactivate an access with its switch:
   - **Équipe Ghalogram** (`/bo/equipe`): admins and operators, with each operator's open visits.
   - **Coopératives** (`/bo/cooperatives`): season contract, members and the managers who access `/c`.

### Hardware / AI team

Read the [data contract](software/contract/data-contract.md). Validate your messages against [`wand-messages.schema.json`](software/contract/wand-messages.schema.json); a recorded session from the mock wand (`software/mock/generate_session.py`) shows the expected stream. The server rejects any bundle that does not follow the schema and lists the problems.

- **Hardware:** the wand is a BLE GATT server with the service and characteristics of contract **§1.1** (NDJSON byte stream, MTU 247, local name `GH-W-<serial>`), implemented by `software/wand_pi/` (§3.7b).
- **Fruit detection:** `backend/app/vision/detector.py` runs the team's YOLO11n (`ai/`, trained at 416 px, one class) exported to ONNX, with ONNX Runtime: no torch or Ultralytics on the server. The file is read from `DETECTOR_MODEL` (default `backend/models/oranges-yolo11n.onnx`, a copy of `ai/weights/best.onnx`); without it, or without onnxruntime, the demo analyser takes over and marks its photos "analyse démo". A tree photo is also cut into overlapping tiles so small fruit stays at the scale the model learned. `analyzer.py` turns the boxes into the contract fields (§9):
  - walking photo: count; part of the tree from the place on the photo (centre of the canopy = alley face, sides = row face; thirds = high / mid / low); blur from the Laplacian variance;
  - close photo: count, ripeness from the fruit's hue, relative sizes.
  Not measurable from one photo, kept from the variety's reference values: diameters in mm (photo sizes are relative, scaled to the variety's mean), canopy size, occlusion. Damage and radar are not detected (0).
  Measured on the team's labelled photos ("Oranges in the field", 25 per condition): the model finds 0.67 of the labelled oranges in afternoon sun, 0.76–0.84 in afternoon cloud or rain, 0.89–0.98 in the morning, evening, night and indoors; about 0.4 s per 640 px photo on a laptop CPU. The estimator's close-sweep detection rate (`reference.py`, 0.95) is optimistic beside these figures and must be calibrated on harvested trees.
  Licence: the weights come from Ultralytics YOLO11 (AGPL-3.0, metadata of the ONNX file): to be decided by the team (task PIL-04) before any commercial use.

---

## 9. Configuration

Copy `software/backend/.env.example` to `.env`. Never commit `.env` or the `.keys/` folder.

| Variable | Meaning | Development default |
|---|---|---|
| `DATABASE_URL` | database | `sqlite:///…/dev.db` |
| `JWT_SECRET` | secret that signs login tokens | a dev-only value (refused in production) |
| `JWT_EXPIRE_MINUTES` | login duration | 720 |
| `SIGNING_KEY_PATH` | Ed25519 private key that seals reports | `.keys/report-signing-ed25519.pem` (created automatically in development) |
| `SIGNING_KEY_ID` | identifier printed in each seal | `gh-dev` |
| `PUBLIC_VERIFY_URL` | public address of the server, used in report links and QR codes | `http://localhost:8000` |
| `REPORT_CONVERGENCE` | compute the "range after each stop" curve when sealing (slower) | `true` |
| `MEDIA_DIR` | where tree photos are stored | `backend/media` |
| `ENVIRONMENT` | `production` turns on the safety checks | `development` |

---

## 10. Tests

```bash
cd software/backend
.venv/Scripts/python -m pytest
```

60 tests (`software/backend`), among them `test_v11.py` (draws and their verification, planning rule, reserves, `tree_idx`, wand output without point clouds) and `test_canopy.py` (crowns, missing trees, vigour bands, orthophoto upload). The wand program has 67 tests (`cd software && backend/.venv/Scripts/python -m pytest wand_pi/tests`), 13 of them for the IMU and the radar, every emitted message validated against the schema; 6 of them (lab mode) need OpenCV and are skipped without it. Of the older tests, 19 run on simulated sessions from the mock wand: login and roles, visits and consent, contract validation, sealing and idempotent upload, completing a refused session, detection of edited reports with the public key, access rules, cooperative totals and commitments, weighed harvest and accuracy, back-office endpoints, web pages served; photo upload, analysis and sealing, photos from another session refused; the report PDF, and detection of an edited PDF. 10 check the orchard geometry (`test_geo.py`: area, refused outlines, grid count and numbering, zones, row detection and grid offsets on synthetic imagery) and 8 the grower request path (`test_requests.py`: quote, single-use phone code, request → schedule → messages → operator plan → verified grid, absent owner's consent, move and cancel, report closing the request).

The field app is checked with `flutter analyze` and `flutter test`:

| Test | Checks |
|---|---|
| `test/protocol_test.dart` | BLE framing (split and merged packets), route planner reproducible from the seed |
| `test/contract_v11_test.dart` | v1.1 planner rule (6 rows per zone, reserves, sides and alleys), `sha256-v1` reference draws, adaptive activation, photo mode on one-sided sections, walk-screen guidance |
| `test/screens_test.dart` | renders every screen into `build/screens/` with a test-only fake wand (`--update-goldens`) |
| `test/photo_e2e_test.dart` | against a running server: photos → sealed report with its photos; refused session completed and accepted (`--dart-define=GHALO_SERVER=http://localhost:8000`) |

---

## 11. Before production

- Set `ENVIRONMENT=production`, a strong `JWT_SECRET`, a PostgreSQL `DATABASE_URL` and the real `PUBLIC_VERIFY_URL`.
- Create the signing key once with `python -m app.cli create-signing-key`, back it up securely, and never regenerate it: reports signed with it are only checkable with it.
- Create the first admin with `python -m app.cli create-admin EMAIL "Name"`; do not run the demo seeds.
- Serve over HTTPS and restrict CORS (currently open to all origins for development).
- Replace the illustrative prices and calibration values in `estimation/reference.py` (see §12).
- Put `MEDIA_DIR` on backed-up storage: sealed reports refer to the photos by their SHA-256.
- Replace the demo photo analyser with the delivered detection model.

---

## 12. Known limitations and next steps

| Topic | Today | Next step |
|---|---|---|
| Calibration and prices | illustrative values in `estimation/reference.py` | calibrate size→weight and close-sweep detection with the Centre Technique des Agrumes and harvested trees; real price bulletins; move to dated database tables |
| Real wand | Bluetooth, session and messages verified on a Raspberry Pi 4 with the Android app; counting, draw and sweep tested on the PC (fake vision, video replay) | full walk in an orchard: check fps, clicks, blur and ripeness thresholds; calibrate the assumed distances (no depth camera) |
| Photo analysis | real counts by the team's YOLO11n; sizes in mm, canopy and damage not measured from one photo | calibrate the close-sweep detection rate and the size→weight model on harvested trees; depth camera for sizes |
| Sealing time | the estimate runs during the upload (~10 s with the convergence curve) | run it in a background job and notify the app |
| Range on small orchards | 95 % coverage but a wider range (±13.7 %) on 200-tree orchards: a 2-row zone gets ~25 walked trees | longer sections in narrow zones |
| Satellite | vigour zones and missing trees from imagery tested on synthetic images and one real block; Sentinel-2 NDVI implemented but not run | check suggestions against the field; licensed or drone imagery |
| Cooperative range | orchards treated as independent | add the shared calibration uncertainty |
| 3D views | point clouds stay on the wand | upload them after the walk and show them in the report |
| Offline field work | upload needs the network at the end | keep sessions on the phone and send them later |
| Languages | field app and back-office in French | Arabic in the field app |
| Payment | not part of the product (decision) | — |
