# The wand (hardware)

A pole carried by the operator with a camera head, a Raspberry Pi and its battery, linked to the phone by Bluetooth. The program that runs on it is in `software/wand_pi/`.

| Folder | Content |
|---|---|
| `designs/` | Design pages, open them in a browser (3D viewer included): `ghalogram_canne_concepts.html` (concepts compared), `…_concept_A2.html` and `…_tetes_A2.html` (head options), **`…_A2_retenue.html` (retained design)**, `…_charniere.html` (indexed hinge 0° / 90° left / 90° right), `…_etude_cablage.html` and `…_cablage.html` (wiring), `…_pieces_impression.html` (printed parts), `…_visserie.html` (screws, nuts and inserts) |
| `cad/` | Parametric CAD in Python (CadQuery): `params.py` (dimensions), `components.py`, `printed_parts.py`, and one `build_*.py` per page; `build_rotule_tige.py` (phone-holder ball joint); `cad/out/` holds the data the pages are built from; `cad/step/` the ball-joint STEP files |
| `impression/stl/` | One STL per printed part, oriented for printing (01_yoke … 15_jauge_tube_bouchon, 16a/16b ball joint of the phone holder) |
| `impression/plateaux/` | Print plates (STL + top view) |
| `forearm_rest/` | Forearm rest: `forearm_rest.py` → `forearm_rest.stl` |
| `photos/` | **The assembled wand (`canne_assemblee/`)**, printers, fixing tests, wiring, camera ribbon, push button, phone holder (`support_tel/`) |

## Rebuild

```bash
pip install cadquery
python cad/build_A2_retenue.py        # -> designs/ghalogram_canne_A2_retenue.html
python cad/build_impression.py        # -> impression/stl/*.stl + designs/ghalogram_canne_pieces_impression.html
python cad/build_rotule_tige.py       # -> impression/stl/16a_*, 16b_* + cad/step/*.step
python cad/build_visserie.py         # -> designs/ghalogram_canne_visserie.html
```
(run from this `hardware/` folder)

## Electronics of the prototype

Raspberry Pi 4 (4 GB) · Camera Module v2.1 (IMX219) on the CSI port · 5 V / 3 A supply · Bluetooth LE built into the Pi (link to the phone) · Wi-Fi for maintenance only.
