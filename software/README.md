# Ghalogram — software

See **[../ARCHITECTURE.md](../ARCHITECTURE.md)** for the full architecture, how to run everything and how to use each part.

| Folder | What it is |
|---|---|
| [`contract/`](contract/data-contract.md) | Data contract between the wand and the software (Markdown + JSON Schema) |
| [`backend/`](backend/) | API server (FastAPI): estimation, photo analysis, Ed25519 sealing, PDF reports, verification, cooperatives, back-office; serves the web pages |
| [`web/`](web/) | Client report `/r`, verification `/v`, cooperative space `/c`, back-office `/bo` |
| [`field_app/`](field_app/README.md) | Flutter operator app: Bluetooth wand or one photo per tree |
| [`mock/`](mock/generate_session.py) | Simulated orchard and wand session, synthetic tree photos, for tests and demos |

Quick start: run `start_demo.bat` (Windows) or `./start_demo.sh` (macOS / Linux) at the root of the repository (see
[GETTING_STARTED.md](../GETTING_STARTED.md)). By hand:

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate      macOS / Linux: source .venv/bin/activate
python -m pip install -e ".[dev,vision]"
alembic upgrade head
python -m app.cli seed-demo          # demo accounts, orchards, visits and sealed reports
python -m app.cli seed-coop-demo     # demo cooperative and its member orchards
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Tests: `python -m pytest` in `backend/` (60 tests), `python -m pytest wand_pi/tests` in `software/` (67 tests, with
the backend environment), `flutter test` in `field_app/`.

## Estimator validation on the simulator

`mock/validate_estimator.py` simulates many orchards (`mock/generate_session.py`, contract v1.1: one-sided
sections, 6 sections per zone of which 2 reserves, reserves activated when the zone's walk counts have a
CV > 0.35, `sha256-v1` draws), estimates each with the backend engine and compares with the true crop:

```bash
cd mock
../backend/.venv/Scripts/python validate_estimator.py --seeds 150 --first-seed 2000
```

150 orchards per size (seeds 2000-2149), 1000 bootstrap draws:

| Orchard | Version | Error of the estimate (mean ± sd) | Mean abs. error | True crop inside the 90 % range | Average half-width | Trees walked |
|---|---|---|---|---|---|---|
| 300 trees (15 rows) | v1.0 route + old engine | −1.6 % ± 6.6 % | 5.1 % | 133 / 150 (89 %) | ±11.2 % | 120 |
| 300 trees (15 rows) | v1.1 route + engine now | +0.6 % ± 5.3 % | 3.9 % | 145 / 150 (97 %) | ±12.0 % | 125 |
| 200 trees (10 rows) | v1.0 route + old engine | −1.6 % ± 5.9 % | 5.1 % | 133 / 150 (89 %) | ±10.9 % | 120 |
| 200 trees (10 rows) | v1.1 route + engine now | +1.0 % ± 6.9 % | 5.0 % | 143 / 150 (95 %) | ±13.7 % | 104 |

* The old −1.6 % bias came from the mean fruit weight: drawn parts were weighted by 1/π only, so a small zone
  walked densely (young trees, small fruit) weighed too much. Each part now weighs (trees in zone / trees walked
  in zone) / π (`estimation/engine.py::stop_weight`); with the old route this alone brings the bias to +0.1 %.
* 200 trees: the last zone has only 2 rows; the v1.0 route walked both rows whole (40 of 40 trees), the v1.1 rule
  (one row per section, a row drawn twice gets a second, non-overlapping stretch) walks ~25 of them, hence the
  larger spread. The range widens with it, so the coverage stays above 90 %.
* These are simulator numbers only; the field trial (pick and weigh trees) must measure the real values.
