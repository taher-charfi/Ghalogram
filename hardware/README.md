# The wand (hardware)

A pole carried by the operator with a camera head, a Raspberry Pi and a power bank, linked to the phone by
Bluetooth. The operator holds the handle, presses the button at each trunk and reads the app on the phone clipped
to the pole. The program that runs on it is in [`software/wand_pi/`](../software/wand_pi/).
Photos of the assembled prototype: [`photos/canne_assemblee/`](photos/canne_assemblee/).

| Folder | Content |
|---|---|
| `impression/stl/` | **The 3D-printed parts**, one STL per part, already oriented for printing (table below) |
| `cad/` | The 3D design as code (Python, CadQuery): it generates every STL (section 4); `cad/step/` the phone-holder ball joint in STEP |
| `photos/canne_assemblee/` | Photos of the assembled wand |

## 1. The parts to print (`impression/stl/`)

<p align="center">
  <img src="impression/apercu_pieces.png" width="100%" alt="Some of the printed parts, from their STL files">
</p>
<p align="center"><sub>Rendered from the STL files: 04 head box, 08 handle, 09 forearm rest, 01 tube plug and hinge
fork, 16a phone ball joint</sub></p>

Printer used: Raise3D Pro2 (bed 305 × 305 mm, every part fits). Common settings: **0.4 mm nozzle, 0.2 mm layers**.
Material: PLA (PETG also works); bumpers preferably in TPU. Sizes are as laid on the bed (mm).

| # | File | Part | Qty | What it does | Size (mm) | Walls · infill | Supports |
|---|---|---|---|---|---|---|---|
| 01 | `01_yoke.stl` | Tube plug + hinge fork | 1 | Pushed into the front end of the tube; carries the 2 ears of the hinge (M5 bolt, index pin) | 78 × 31 × 42 | 4 · 60 % | none, 5 mm brim |
| 02 | `02_tongue.stl` | Hinge tongue | 1 | Joins the head to the fork: Ø30 disc with the M5 hole and 3 index holes (0°, 90° left, 90° right) | 40 × 30 × 20 | 4 · 60 % | none |
| 03 | `03_collar_c.stl` | Cable guide | 1 | Collar around the front slot of the tube + arm + C-ring under the hinge axis; the cables pass through it | 69 × 39 × 97 | 4 · 40 % | yes (≈ 4 cm²), 5 mm brim |
| 04 | `04_head_a.stl` | Head box | 1 | Holds the Raspberry Pi 4, the camera (front face, portrait), the fan and the slot of the future radar; cable entry in the bottom | 109 × 77 × 34 | 3 · 25 % | yes (≈ 5 cm²) |
| 05 | `05_head_a_lid.stl` | Head lid | 1 | Closes the head, carries the 30 mm fan (4 × M3) behind an air grille | 101 × 77 × 4 | 3 · 25 % | none |
| 06 | `06_trap.stl` | Radar hatch | 1 | Closes the slot kept for the XM125 radar (2 × M2) | 33 × 20 × 2 | 2 · 20 % | none |
| 07 | `07_bumpers.stl` | Corner bumpers | 4 | Protect the 4 corners of the head against branches | 39 × 12 × 12 | 2 · 20 % | none, 5 mm brim |
| 08 | `08_grip.stl` | Handle | 1 | Handle on top of the tube: push button under the thumb, status LED, channel for the 4 wires | 75 × 39 × 125 | 4 · 40 % | yes (≈ 5 cm²), 5 mm brim |
| 09 | `09_cuff.stl` | Forearm rest | 1 | Cradle under the forearm with strap slots, so the wand is carried on the arm | 107 × 98 × 85 | 3 · 30 % | yes (≈ 8 cm²), 5 mm brim |
| 10 | `10_ebox.stl` | Power-bank box | 1 | Under the tube behind the hand; rear window for the USB-A plug and recharging | 100 × 34 × 73 | 3 · 25 % | yes (≈ 22 cm²) |
| 11 | `11_ebox_lid.stl` | Power-bank box lid | 1 | Closes the box (4 × M3) | 100 × 73 × 4 | 3 · 25 % | none |
| 12 | `12_caps.stl` | Clamping saddles | 2 | Clamp the power-bank box on the tube (2 × M4 each) | 39 × 17 × 16 | 4 · 50 % | none, 5 mm brim |
| 16a | `16a_rotule_tige_base.stl` | Phone-holder ball joint + lower half-ring | 1 | Ø15 mm ball (fits the bought bike holder) on a stem, with the lower half of a ring around the tube and 4 trapped M4 nuts | 30 × 56 × 39 | 4 · 40 % | under the ball |
| 16b | `16b_rotule_bague_haut.stl` | Phone-holder upper half-ring | 1 | Closes the ring around the tube; 16a + 16b are clamped by 4 × M4 | 30 × 56 × 16 | 4 · 40 % | none |

14 files, 18 pieces, about 0.6 kg of PLA if printed solid (much less with the infill above).
Print order: first the small hinge parts 01-03 (if one fails it is seen early and costs little), then the head
04-07, the handle 08, and the rest.

**Dimensions to check before printing.** The parts that wrap the tube (01, 03, 08, 09, 10, 12, 16a/b) are drawn for
a **Ø25 × 1.5 mm tube** (measure yours first). With another tube, change the tube values in
`cad/params.py` and regenerate (section 4).

**After printing.** Screw holes are printed slightly undersized on purpose: open them with a drill, Ø3.2 for M3,
Ø4.2 for the Ø4 pin and M4, Ø5.2 for M5. Remove the supports and the brim; no brim inside holes.

## 2. What to buy

| Item | Qty | Used for |
|---|---|---|
| Tube Ø25 × 1.5 mm, about 1.5 m | 1 | the pole |
| Raspberry Pi 4 B (4 GB) + heatsink + microSD 32 GB | 1 | the computer, in the head |
| Camera Module v2.1 (IMX219) + CSI ribbon | 1 | the camera, on the head front face |
| Fan 5 V 30 × 30 mm | 1 | head lid |
| Push button 12 × 12 mm + cap | 1 | handle |
| Power bank 5000 mAh (≈ 91 × 64 × 14 mm) + USB-A → USB-C 3 A cable + 90° USB-C adapter | 1 | power, in the power-bank box |
| 4-wire cable ≈ 1.5 m, female Dupont connectors, spiral sleeve Ø6-8, cable ties | — | button and LED wiring along the tube |
| Bike phone holder with a Ø15 mm ball socket | 1 | the phone, on parts 16a/16b |
| Velcro strap 40-50 cm | 1 | forearm rest |

**Screws** (stainless or zinc-plated, any head):

| Screw | Qty | Where |
|---|---|---|
| M2 × 6 + M2 nut | 4 | camera on the head front face (nuts behind the board) |
| M2 × 6 (plastic screw) | 2 | radar hatch 06 |
| M2.5 × 6 (plastic screw) | 4 | Raspberry Pi on the bottom of the head |
| M3 × 14 + M3 nut | 4 | fan on the head lid 05 |
| M3 × 30 + M3 nut | 1 | hinge tongue 02 through the head |
| M3 × 10 | 4 | power-bank box lid 11 |
| M4 × 16 + M4 nut | 6 | collars of the handle 08 (2), forearm rest 09 (2), cable guide 03 (2) |
| M4 × 30 + M4 nut | 5 | clamping saddles 12 (4) + tube plug 01 (1) |
| M4 × 20 (nuts trapped in 16a) | 4 | phone-holder ring 16a + 16b |
| M5 × 40 (or 45) bolt + M5 washer + M5 nylon lock nut | 1 | hinge axis |
| Ø4 × 34-40 ring pin + 20 cm cord | 1 | hinge index (head locked at 0° or 90°) |
| M4 × 40 + M4 nut (optional) | 1 | plan B: head bolted at 90° if the rotation is not wanted |

## 3. Assembly

1. **Tube.** Drill a Ø4.5 hole through both walls 25 mm from the front end (tube plug screw). Cut the front cable
   slot 22 × 8.5 mm under the front end and a Ø6 hole under the handle position; deburr with a round file.
2. **Hinge.** Push the plug + fork **01** into the front end and lock it with the M4 × 30 through the tube. Put the
   tongue **02** between the two ears, insert the M5 bolt (washer under the head), tighten the lock nut once with a
   spanner. The ring pin goes through the rear holes to lock the head at 0°, 90° left or 90° right; tie it to the
   fork with the cord.
3. **Head.** Fix the Raspberry Pi in **04** (4 × M2.5), the camera on the front face (4 × M2 + nuts, portrait), plug
   the CSI ribbon. Fix the fan under the lid **05** (4 × M3 × 14), blowing on the heatsink. Close the radar slot
   with **06**. Fit the 4 bumpers **07** on the corners. Join the head to the tongue with the M3 × 30.
4. **Cable guide.** Clamp **03** around the front slot (2 × M4 × 16): the cables leave the tube through the slot and
   reach the head under the hinge axis, so the head can turn without pulling them.
5. **Handle and button.** Clamp the handle **08** on the tube (2 × M4 × 16), button under the thumb. Run the 4-wire
   cable inside the tube from the handle (Ø6 hole) to the head; connect the button between **GPIO 17 (BCM)** and
   ground of the Pi (the program uses the internal pull-up).
6. **Power.** Put the power bank in **10**, plugs to the rear, clamp the box under the tube behind the hand with the
   2 saddles **12** (4 × M4 × 30), close with **11** (4 × M3 × 10). The USB cable runs along the tube in the spiral
   sleeve to the Pi (90° USB-C adapter).
7. **Forearm rest.** Clamp **09** behind the handle (2 × M4 × 16), thread the Velcro strap through the slots.
8. **Phone holder.** Close **16a + 16b** around the tube in front of the handle (4 × M4 × 20), snap the bike holder
   on the Ø15 ball and turn the phone towards the operator.
9. **Check.** Power on: the Pi starts the wand program (`software/wand_pi/`), the phone app finds the wand over
   Bluetooth, and a short press on the button counts a tree.

## 4. The 3D design as code (`cad/`)

Every part is drawn in Python with [CadQuery](https://cadquery.readthedocs.io), so a dimension changed in one place
updates all the parts that depend on it.

```bash
pip install cadquery
cd hardware
python cad/build_impression.py      # parts 01-12 -> impression/stl/ (each part alone, oriented for printing)
python cad/build_rotule_tige.py     # parts 16a, 16b -> impression/stl/ + cad/step/*.step
```

| File | Role |
|---|---|
| `params.py` | **every dimension**: tube Ø25 × 1.5, Raspberry Pi, camera, power bank, phone, button, wall thickness, clearances |
| `components.py` | the bought components at their real size (Pi 4, camera, fan, power bank, phone, button, tube), to fit the parts around them |
| `printed_parts.py` | the printed parts: clamps on the tube, handle, forearm rest, power-bank box and lid, saddles, head box and lid |
| `hinge_index.py` | the indexed hinge: fork, tongue, index holes (0°, 90° left, 90° right), cable guide, tube machining |
| `build_concepts.py` | `Part` (solid, mass, centre of gravity) and the parts common to the whole wand |
| `build_concept_A2.py`, `build_heads_A2.py` | the handle on top of the tube, the corner bumpers, the ventilated head with the radar slot |
| `build_A2_retenue.py` | the final wand: handle with button and status LED, head, hinge |
| `etude_cablage.py`, `build_cablage.py` | cable paths (power bank → tube → head, button → head) and the cuts they need in the tube and the power-bank box |
| `build_impression.py` | takes every printed part from the assembly, chooses its printing orientation (largest flat face down, least overhang) and writes the STL |
| `build_rotule_tige.py` | the phone-holder ball joint (Ø15 ball for the bike holder) and its two-part ring on the tube |

The STL in `impression/stl/` are exactly what these two commands produce.

## Electronics of the prototype

Raspberry Pi 4 (4 GB) · Camera Module v2.1 (IMX219) on the CSI port · 5 V / 3 A from the power bank · push button
on GPIO 17 · Bluetooth LE built into the Pi (link to the phone) · Wi-Fi for maintenance only. The IMU (MPU-6050)
and the 60 GHz radar (Acconeer XM125) of the design go on the I2C bus of the Pi; their code is ready
(`software/wand_pi/ghalo_wand/imu.py`, `radar.py`) but they are not mounted on this prototype.
