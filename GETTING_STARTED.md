# Getting started: try the Ghalogram prototype

**Ghalogram** measures the crop on the trees of a citrus orchard before an on-tree sale. An operator walks the
orchard with a **wand** (camera + Raspberry Pi + button, Bluetooth) linked to an **Android app**. The **server**
turns the counts into a **sealed, verifiable report**: kilograms on the trees with a 90 % range, a fair on-tree
price and the state of the fruit.

You can test three parts of it, from the quickest to the most complete:

| | What you test | Time | You need |
|---|---|---|---|
| **1** | Server and web pages: grower request, back-office, sealed reports, verification, cooperative | 5-10 min | a computer with Python 3.11+ |
| **2** | The Android field app: how it was tested (APK on the operator's phone), how it works, screenshots; optionally run it from source | 5 min (reading) | optional: Flutter |
| **3** | The wand program, without the hardware (simulation and tests) | 5 min | same as 1 |

The physical wand is described in [`hardware/`](hardware/): printed parts, assembly, photos of the assembled wand.

---

## 1. Server and web pages

**Start it** (first run installs everything: 3-5 minutes; then a few seconds):

- **Windows**: double-click **`start_demo.bat`** (at the root of this repository).
- **macOS / Linux**: `./start_demo.sh`

Python 3.11 or newer is required ([python.org](https://www.python.org/downloads/); on Windows tick
*"Add python.exe to PATH"*). The script creates a local environment, a local database with demo data
(accounts, orchards, a cooperative with **12 sealed reports**), then starts the server. Leave its window open.

**Demo accounts.** The password is printed in that window, on the line `Demo data created. Logins (password: …)`
(it is the public demo constant `DEMO_PASSWORD` in `software/backend/app/cli.py`). These accounts exist only in
your local database.

| Account | Role | Where |
|---|---|---|
| `admin@ghalogram.tn` | Ghalogram team | back-office `/bo` |
| `elamal@example.tn` | cooperative manager | `/c` |
| `amine@ghalogram.tn` | field operator | field app (part 2) |

**Suggested tour** (all at http://localhost:8000):

1. **A grower asks for a measure** — open **http://localhost:8000/demande** (French / Arabic).
   - Place the orchard on the satellite map: tap the map, or paste coordinates (e.g. `36.7389, 10.5377`) or a
     Google **Plus Code** in the field under the map, then *Aller*.
   - Optionally trace the outline, answer the questions, see the **price**, pick a day.
   - In demo mode the phone code is shown on the page. At the end you get a private **tracking link**.
2. **The team plans it** — **http://localhost:8000/bo**, log in as `admin@ghalogram.tn`.
   - *Demandes*: your request; schedule it.
   - *Rapports*: the 12 sealed reports. Open one.
3. **A sealed report** — the client page: kilograms with the **90 % range**, fair price, sell-or-pick advice,
   size grades, map of the trees, quality grade (A/B/C), **PDF download**, and a **verification code**
   (e.g. `GH-XXXX-XXXX`) with a QR code.
4. **Anyone can check it** — **http://localhost:8000/v**: type the code, or drop the report PDF. The server checks
   the **Ed25519 signature** of the report; a changed figure is detected (covered by the automated tests).
5. **The cooperative** — **http://localhost:8000/c**, log in as `elamal@example.tn`: volume of its 18 member
   orchards, the volume it can safely promise to buyers, contract planner.
6. **The API** — **http://localhost:8000/docs** (every endpoint, try them live).

The 12 reports were produced by the **real pipeline**: a simulated wand walks virtual orchards whose true crop is
known, the server checks every message, **re-runs every random stop draw**, estimates and seals. The terminal
prints each estimate next to the true crop of the virtual orchard.

---

## 2. The Android field app (how it was tested, and how to try it)

The operator's app is in [`software/field_app/`](software/field_app/) (Flutter). **We tested it as an Android APK
built from this code and installed on the operator's phone**, including in a real orchard on 26 November 2026:
the phone shared its connection, the wand and a laptop running the server joined it, and the app drove the visit.

**How it works, step by step**

1. The operator logs in (server address in *Réglages*) and sees the **visits of the day**.
2. **Orchard plan**: outline, row direction and tree grid read on the satellite image; the operator checks it.
3. **Route**: the app draws the row sections to walk at random (4 per zone, plus 2 reserves added only if the
   trees are very uneven). The draw is recorded so the server can redo it.
4. **Measure**, in one of two modes (*Canne* tab):
   - **Wand (Bluetooth)**: the app sends the route and its GPS fix every second to the wand. The operator presses
     the handle button at each trunk; the wand counts the oranges tree by tree and asks for **close sweeps on
     trees drawn at random**. The app shows a **live camera view** (a box around each orange, "you are filming a
     tree", count per tree) or a **GPS map** of the route, and logs every message both ways.
   - **Photo per tree** (no wand): one photo per tree; the server counts the oranges with our YOLO11n model and
     sends back the annotated photo.
5. **End of the visit**: the app uploads the full message log; the server checks it, **redoes every draw**,
   estimates the kilograms with a 90 % range and **seals the report**, which comes back to the app and appears in
   `/bo` (part 1).

**See it without a phone**: screenshots of every screen in [`docs/report/img/`](docs/report/img/)
(`field-*.jpg`: login, visits, prepare, walk, wand, sweep, result), the screens recorded in a real orchard
([README, section 3](README.md#3-the-field-app)), and the 12 sealed reports of
part 1, produced by the same upload path.

**Run it yourself (optional, needs [Flutter](https://docs.flutter.dev/get-started/install) 3.x)**, with the
server of part 1 running:

```bash
cd software/field_app
flutter pub get
flutter run -d chrome          # in a browser: "Photo par arbre" mode with the computer's webcam or imported photos
flutter build apk --release    # or build the Android app: build/app/outputs/flutter-apk/app-release.apk
```
Log in as `amine@ghalogram.tn`. On a phone, the server address is the computer's address on the same Wi-Fi
(`ipconfig` on Windows), e.g. `http://192.168.1.20:8000`, not `localhost`; allow Python in the firewall if asked.

---

## 3. The wand program, without the hardware

The program that runs on the wand's Raspberry Pi is in [`software/wand_pi/`](software/wand_pi/). Without a Pi,
camera or Bluetooth, you can still see it work:

```bat
:: Windows
cd software\wand_pi
..\backend\.venv\Scripts\python canne.py --console --sans-camera --sans-bouton --vue-port 0 < essai_console.ndjson
```
```bash
# macOS / Linux
cd software/wand_pi
../backend/.venv/bin/python canne.py --console --sans-camera --sans-bouton --vue-port 0 < essai_console.ndjson
```
It reads phone messages from a file and answers on the terminal, exactly as it would over Bluetooth
(messages of the [data contract](software/contract/data-contract.md)).

**Automated tests** (after part 1), from the root of the repository:

```bat
:: Windows
software\backend\.venv\Scripts\python -m pip install -e "software/backend[dev]"
cd software && backend\.venv\Scripts\python -m pytest wand_pi/tests && cd ..
cd software\backend && .venv\Scripts\python -m pytest && cd ..\..
```
```bash
# macOS / Linux
software/backend/.venv/bin/python -m pip install -e "software/backend[dev]"
(cd software && backend/.venv/bin/python -m pytest wand_pi/tests)    # wand: walk, stops, sweeps, IMU, radar
(cd software/backend && .venv/bin/python -m pytest)                  # server: estimation, sealing, API, pages
```
Every message the wand emits is validated against the contract's JSON Schema. The IMU and 60 GHz radar of the
Phase 2.1 design are implemented and tested in simulation (`ghalo_wand/imu.py`, `radar.py`, `fusion.py`);
they are not yet mounted on the prototype.

---

## What is real and what is simulated

| | Status |
|---|---|
| Orange detector (YOLO11n) | trained and measured: mAP50 0.785; ~3 images/s on the Raspberry Pi 4 |
| Wand (Pi 4, camera, button, Bluetooth, live view) | built and used in a real orchard on 26 November 2026 |
| Server, web pages, app, sealing, verification | working, tested (automated tests + field trial) |
| Accuracy of the kg estimate | **measured on simulated orchards only** (true crop inside the 90 % range for 95-97 % of them); field calibration on harvested trees is the next step |
| IMU and 60 GHz radar | code written and tested in simulation; hardware not mounted yet |

## If something goes wrong

- **"Python 3.11 or newer is needed"**: install it from python.org, then run the script again.
- **Port 8000 already used**: close the other program, or run the last line of the script with `--port 8001`.
- **The phone cannot reach the server**: same Wi-Fi for both, the computer's address (not `localhost`), and the
  firewall must allow Python.
- **Start again from scratch**: delete `software/backend/dev.db` and run the script again.
- More details: [README.md](README.md), [ARCHITECTURE.md](ARCHITECTURE.md) (§7 running everything, §10 tests).
