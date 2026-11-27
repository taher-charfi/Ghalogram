# Wand program (Raspberry Pi)

The Pi side of the data contract (`../contract/data-contract.md`, v1.1): the wand is a Bluetooth Low Energy
peripheral named `GH-W-<serial>`; the field app connects to it, sends the session, GPS fixes and controls, and
receives the wand's messages. While the operator walks, the wand counts the oranges (camera + YOLO NCNN +
ByteTrack), splits them per tree with the trunk clicks of the handle button, draws the stops and measures the
close sweeps.

| Step | What the wand does | State |
|---|---|---|
| A-C | Bluetooth service (RX / TX / INFO), session envelope (`seq`, `t_ms`), `status` every 2 s, `resend_request`, `session_summary`, one log file per session | done, verified on a Raspberry Pi 4 with the Android app |
| D | count while walking (vision thread), trunk clicks -> per-tree `tree_observed` (parts, diameters, quality), v1.1 route, `route_update`, status `step` / `section_id` / warnings | done, tested on PC (fake vision); camera + model to check on the Pi |
| E | stop draw `sha256-v1` (§10.5), `stop_request`, close sweep (`sweep_progress`, `sweep_result`), `skip_stop`, `user_sweep` | done, tested on PC |
| F | start at boot (systemd), headless; simulation from a video (`--video --clics-auto`) | done; service to install on the Pi |

```
wand_pi/
├── canne.py               ← entry point (python canne.py --help)
├── ghalo_wand/
│   ├── protocol.py        ← UUIDs and NDJSON framing, same as field_app/lib/wand/ble_protocol.dart
│   ├── links.py           ← BleLink (bless / BlueZ) and ConsoleLink (JSON on the terminal)
│   ├── session.py         ← session state machine and every wand message
│   ├── route.py           ← v1.1 route sections, walking order, reserve sections, GPS helpers
│   ├── counting.py        ← per-tree segmentation by clicks, level / face / diameter, sweep counts (pure logic)
│   ├── draw.py            ← stop draw sha256-v1 (pure function of seed + tree_id)
│   ├── vision.py          ← camera / video source, YOLO + ByteTrack, hue / blur / light, own thread
│   ├── button.py          ← GPIO push button (gpiozero) and keyboard on stdin
│   ├── autoclick.py       ← automatic presses for the video simulation
│   └── system.py          ← CPU temperature, battery
├── systemd/ghalo-canne.service + installer_service.sh   ← start at boot
├── essai_console.ndjson   ← phone messages for --console (A-C)
├── essai_clics.txt        ← phone messages + button presses (one section, a stop, a reserve section)
├── essai_video.ndjson     ← session_start for the video demo
├── requirements.txt       ← bless, gpiozero (the detector stack is already in ~/ghalo/env)
└── tests/                 ← python -m pytest wand_pi/tests (PC: no camera, Bluetooth, ultralytics or cv2)
```

## Button and keyboard (contract §10.3)

| Press | Effect |
|---|---|
| long (≥ 1.5 s) | start the next section · end the current section (its last tree is sent then) |
| short, walking | "a trunk is in front of the camera": tree k is sent at click k+1 |
| short, after a `stop_request` | start the close sweep; a second short press ends it (`sweep_result`) |

Keyboard (local, SSH or VNC terminal): **Enter** = short press, **l + Enter** = long press. With `--console`, lines
starting with `{` are the phone's JSON messages. While paused (`control: pause`) presses and frames are ignored;
while a stop is pending trunk clicks are refused. Button wiring: GPIO 17 (BCM) to ground, internal pull-up.

## How the figures are made

* A fruit = one ByteTrack id seen on ≥ `--min-images` frames (default 2), counted once.
* Tree: the click closest in time to the fruit's median observation time (boundaries half-way between clicks;
  before the first / after the last click -> first / last tree). Times are on a *walk clock* that stops during
  stops and pauses.
* The last tree of a section is sent on the long press that ends it, automatically 4 s of walking after the
  `trees_expected`-th click, or at `control: end`.
* Level: box centre in the top / middle / bottom third of the image -> high / mid / low.
* Face: time to the tree's click ≤ half of the half-gap to the neighbouring click -> `alley`, else `row`.
* Diameter: `box_px × distance / f_px`, `f_px = 3.04 / 0.00112 × width / 3280` (IMX219). No depth camera: the
  distance is **assumed** (1.6 m walking, 0.45 m sweeping), so diameters are approximate.
* GPS of a tree: phone fix at the click if ≤ 8 m, else interpolated between the section's `start` and `end`.
* Sweep coverage is estimated from the time (`elapsed / 40 s`), ripeness from the hue (OpenCV < 18 ripe,
  18-30 turning, > 30 green), no damage / radar / point cloud (not measured by this wand). `canopy` and
  `occlusion_est` are left out of `tree_observed` rather than invented.
* `user_sweep`: same flow, no draw and no `stop_request`, `user_chosen: true`, stop_id from the same counter.

## Running it on the Pi (in `~/ghalo/wand_pi`, `source ~/ghalo/env/bin/activate`)

```
pip install -r requirements.txt
python canne.py                               # Bluetooth GH-W-0001, camera, button on GPIO 17
python canne.py --serie 0002 -v               # another wand number, show every message
python canne.py --sans-camera                 # no camera: trees are sent with 0 fruit
python canne.py --console --sans-camera < essai_clics.txt      # no phone: messages on the terminal
python canne.py --console --video essai.mp4 --clics-auto 4 < essai_video.ndjson > sortie.ndjson
```

Main options: `--modele ~/ghalo/best_ncnn_model`, `--imgsz 416`, `--conf 0.35`, `--min-images 2`,
`--distance-marche 1.6`, `--distance-balayage 0.45`, `--balayage-cible 40`, `--seuil-flou 50`,
`--bouton-gpio 17`, `--sans-bouton`, `--video-ips 5`, `--clics-auto N`, `--balayage-auto 6`, `--journaux DIR`.

**Video simulation** (PC with ultralytics + opencv, or the Pi): frames are taken in order (`--video-ips` per second
of video) and the whole session runs on the video clock, so the same file gives the same messages. With
`--clics-auto N` a section starts by itself, a trunk click comes every N s of video, a long press ends the section
after its `trees_expected` clicks, and each drawn stop is "swept" for `--balayage-auto` s of the video (the video
just goes on: it shows the flow, it is not a real close count; coverage target = that duration). With `--console`
the session ends by itself (summary) when the route is done or the video ends.

**Start at boot**: `bash installer_service.sh` (copies `systemd/ghalo-canne.service`, `daemon-reload`,
`enable --now`). Logs: `journalctl -u ghalo-canne -f`. Stop: `sudo systemctl stop ghalo-canne`; never at boot
again: `sudo systemctl disable --now ghalo-canne`. Under systemd there is no keyboard (stdin closed): the
button works, the program does not mind.

Sessions are written to `~/ghalo/sessions/<session_id>.ndjson`.

## Live view and lab mode (v0.3.0)

- **Live view over Wi-Fi** (`ghalo_wand/preview.py`, port 8080, `--vue-port 0` to turn it off): `/` page for a
  browser, `/image.jpg` the last image with one box per orange, `/etat.json` the state (counting or waiting, tree in
  front of the camera from the share of leaves, live count of the tree in front). The wand gives the address to the
  app in INFO (`view_url`). Images are drawn only while someone watches.
- **Lab mode** (`ghalo_wand/lab.py`; its phone app « Ghalogram Labo » is a separate test tool, kept outside this project): tests the model alone, outside a
  visit. Photo (one press), video (press, press) or whole tree. Each capture goes to `~/ghalo/labo/<id>/` with
  `result.json` (context labels, count, diameters, weight, then the ground truth typed on the phone), the images or
  videos and YOLO labels proposed by the model. Lab messages: `lab_start`, `lab_trigger`, `lab_cancel`, `lab_truth`,
  `lab_end` (phone) and `lab_state`, `lab_result`, `lab_truth_saved`, `lab_error` (wand); refused during a visit, and
  a `session_start` ends the lab.

## IMU and 60 GHz radar of the sensing head (v0.4.0)

The Phase 2.1 design puts an IMU and a 60 GHz radar next to the camera. Their code is written and tested (fake I2C
buses, simulated sweeps); the current prototype does not carry them, so they are **off by default**.

| File | Role |
|---|---|
| `ghalo_wand/imu.py` | MPU-6050 driver (I2C 0x68, 100 Hz), complementary filter: pitch and roll from gravity, relative yaw from the gyro (bias measured at start); pose history, angular speed |
| `ghalo_wand/radar.py` | Acconeer XM125 driver ("I2C distance detector" application, 0x52): configure 15 cm-1.2 m, calibrate, read up to 10 peaks (distance, strength); reader thread that measures **only during sweeps** |
| `ghalo_wand/fusion.py` | Radar-camera fusion: echoes behind the leaf wall become flags, placed with the IMU pose; a fruit the camera counts in that direction confirms the flag. Swept-area map of the part from the head orientation |

What changes when they are on (`python canne.py --imu mpu6050 --radar xm125`):
- **fruit level** from the height of the fruit (camera height + distance x tan(pitch + angle in the image)), not
  from how the wand is held (`methods.level = "imu-elevation"`);
- **`too_fast`** also when the head swings faster than 120 deg/s (motion blur);
- **coverage of a sweep** from the directions the camera passed over (`coverage: "imu-orientation"`), with a hint of
  the side left to sweep;
- **hidden fruit**: radar flags, a hint of where they are ("à droite"), and `sweep_result.radar` =
  {flags, confirmed by the camera, radar-only}. **No fruit is ever counted from the radar alone.**

Wiring: I2C on GPIO 2 (SDA) / GPIO 3 (SCL), 3.3 V; the XM125's WAKE_UP on GPIO 27. Enable I2C with
`sudo raspi-config` (Interface Options, I2C), then `pip install smbus2`. Options: `--imu-axes` (how the IMU is
mounted relative to the camera), `--hauteur-camera`, `--i2c-bus`, `--imu-adresse`, `--radar-adresse`,
`--radar-wake-gpio`. A missing or silent sensor is reported and the wand goes on without it.
Contract: `software/contract/data-contract.md` §11. Tests: `tests/test_sensors.py`.
