# Ghalogram data contract — v1.1

v1.1 only adds optional fields and one optional message (see §10); every message still carries `v: "1.0"` on the wire,
so a v1.0 receiver keeps working (unknown fields and types are ignored).

This is the agreement between the **wand** (hardware + AI, edge computer) and the **software** (operator app, backend, reports).
If both sides respect it, each team can work alone: the app is built on mock data today and runs on the real wand later without changes.

Machine-readable version: [`wand-messages.schema.json`](wand-messages.schema.json).
Examples: `../mock/out/session_*.ndjson` (stream) and `../mock/out/bundle_*.json` (uploaded bundle), produced by `../mock/generate_session.py`.

---

## 1. Data path

```
 Wand (Raspberry Pi 5)                Operator phone (app)                 Backend
 ─────────────────────               ──────────────────────               ─────────
 camera · radar · IMU  ──BLE msgs──▶  live UI, route, stop guidance ──HTTPS──▶  estimator, signing,
 detector · tracker    ◀──BLE msgs──  GPS fixes, session plan              reports, dashboards
 3D spot files ───────(Wi-Fi Direct / USB after the walk)──▶ phone ──▶ object storage
```

- **BLE** carries only small JSON messages (counts, histograms, statuses). One message must fit in **≤ 2 KB** of UTF-8 JSON; the wand splits it with the `chunk` field if needed.
- **3D spot files** (point clouds, a few MB each) never go over BLE. The wand stores them and sends a reference (`pointcloud` object with file name, size, SHA-256). The phone pulls them after the walk.
- **Raw images stay on the wand**, except the frames kept for training (see §7).

### 1.1 BLE transport

The wand is the GATT server and advertises the Ghalogram service with a local name `GH-W-<serial>` (e.g. `GH-W-0042`).

| Characteristic | UUID | Properties | Content |
|---|---|---|---|
| Service | `6a1f0001-8e2b-4c39-9d7a-47484c4f0001` | — | — |
| RX (phone → wand) | `6a1f0002-8e2b-4c39-9d7a-47484c4f0001` | write with response | NDJSON bytes from the phone |
| TX (wand → phone) | `6a1f0003-8e2b-4c39-9d7a-47484c4f0001` | notify | NDJSON bytes from the wand |
| INFO | `6a1f0004-8e2b-4c39-9d7a-47484c4f0001` | read | one JSON object: `{serial, firmware, model_versions{detector, tracker}, protocol: "1.0"}` |

- Both directions are a **byte stream of NDJSON**: every message is one line of UTF-8 JSON ended by `
`. A packet may carry part of a line or several lines; the receiver buffers bytes and splits on `
`. With this framing the `chunk` field is not needed over BLE.
- The phone asks for an MTU of 247 and writes packets of at most MTU − 3 bytes; the wand does the same for notifications.
- After a disconnection the phone reconnects on its own and keeps the session; the wand keeps its message log and answers `resend_request`.

## 2. Common rules

| Rule | Value |
|---|---|
| Encoding | UTF-8 JSON, one message per line in logs (NDJSON) |
| Units | metres, millimetres for fruit, seconds, degrees, % as 0–100 |
| Time | `t_ms`: ms since `session_start` (monotonic wand clock). The phone keeps the wall-clock time of `session_start`. |
| Coordinates | WGS84 decimal degrees (`lat`, `lon`), `acc_m` = GPS accuracy |
| IDs | `session_id`: UUID made by the phone. `tree_id`: integer, wand-local, increasing in walk order. `stop_id`: integer. |
| Versioning | every message has `v: "1.0"`. Minor version = new optional fields only. Major = breaking. |
| Ordering | `seq` increases by 1 per sender; the receiver detects gaps and asks for a resend (`resend_request`). |
| Unknown fields | ignored by the receiver (forward compatibility) |

Envelope, present in every message:

```json
{ "v": "1.0", "type": "tree_observed", "session_id": "3f6c…", "seq": 42, "t_ms": 183200 }
```

## 3. Phone → wand messages

| type | When | Key fields |
|---|---|---|
| `session_start` | operator presses Start | `species`, `variety`, `orchard_id`, `route` (list of row sections with expected tree count), `stop_policy` (see §5), `seed` |
| `gps_fix` | every 1 s while walking | `lat`, `lon`, `acc_m`, `speed_mps`, `heading_deg` |
| `control` | operator action | `action`: `pause` · `resume` · `skip_stop` · `end` · `user_sweep` (operator-chosen tree, kept out of the estimate) |
| `resend_request` | gap in `seq` | `from_seq`, `to_seq` |

## 4. Wand → phone messages

### `status` — every 2 s
`battery_pct`, `temp_c`, `mode` (`idle` · `walk` · `stop` · `sync`), `fps`, `warnings[]` from `too_fast`, `blur`, `low_light`, `radar_off`, `storage_low`, `overheat`.

### `tree_observed` — once per tree, right after the wand passes it
| Field | Meaning | Who uses it |
|---|---|---|
| `tree_id`, `row_id`, `section_id`, `side` (`left`/`right` of the walker) | identity | map, estimator |
| `gps` {`lat`,`lon`,`acc_m`} | tree position (trunk estimate) | tree map |
| `walk_count` | fruits counted on this tree while walking (one count per fruit after tracking) | estimator (the *x* variable) |
| `parts` | walk count per tree part, 6 parts: `{alley,row} × {low,mid,high}` | ratio per part |
| `diam_hist` | fruit diameters, 5 mm bins from 40 to 110 mm (14 counts) | size grades, weight |
| `canopy` {`height_m`,`width_m`,`volume_m3`} | canopy size from depth | quality checks, future models |
| `quality` {`blur_ratio`,`speed_mps`,`frames`,`occlusion_est`} | how good the view was | quality score |

### `stop_request` — when the draw says "stop at this tree"
`stop_id`, `tree_id`, `part` (`face`+`level`), `pi_tree` (probability that this tree was drawn), `pi_part` (probability of this part given the tree), `draw_u` (the uniform random number used, for audit).
**The probabilities are the heart of the trust model. They must be exact and logged, never rounded.**

### `sweep_progress` — every 0.5–2 s during a sweep
`stop_id`, `coverage_pct`, `fruits_found`, `radar_flags_open` (hidden fruit flagged but not yet confirmed).

### `sweep_result` — when the part is fully covered
| Field | Meaning |
|---|---|
| `stop_id`, `tree_id`, `part` | link to the stop |
| `close_count` | fruits found at close range (camera, after 3D merge) — the *y* variable |
| `walk_count_part` | walk count of the same part, copied for safety |
| `diameters_mm[]` | every fruit measured at close range |
| `ripeness` {`green`,`turning`,`ripe`} | counts by colour class under LED light |
| `damage` {`count`,`types`{`scar`,`rot`,`pest`,`sunburn`}} | visible damage |
| `radar` {`flags`,`confirmed`,`radar_only`} | radar flags, how many the camera then confirmed, how many stayed radar-only (not counted) |
| `coverage_pct`, `duration_s`, `fan_used` | sweep quality |
| `pointcloud` {`file`,`points`,`bytes`,`sha256`} | 3D view of the spot, pulled after the walk |

### `session_summary` — after `control: end`
Totals for cross-checking: `trees_observed`, `stops_done`, `stops_skipped`, `fruits_walk_total`, `files[]` (all point-cloud references).

## 5. Stop draw policy (shared definition)

The draw runs **on the wand** (it knows the count first and the operator cannot influence it). The phone sends the parameters, the wand logs every draw.

```
pi_tree = clamp( base_rate * walk_count / mean_walk_count_so_far , pi_min , pi_max )
u ~ Uniform(0,1) from a PRNG seeded with `seed` + tree_id   → stop if u < pi_tree
part drawn uniformly among the 6 parts                      → pi_part = 1/6
```

Default `stop_policy`: `base_rate 0.18`, `pi_min 0.03`, `pi_max 0.6`, `target_rel_halfwidth 0.08` (the app stops asking for stops when the 90 % range is within ±8 %), `max_stops 30`.
Seeding makes every draw **reproducible**: anyone with the bundle can re-run the draw and check that the stops were not chosen by hand.

## 6. Uploaded session bundle (phone → backend)

One JSON file per session (schema `SessionBundle`):

```
{ bundle_version, session_id, visit_id (optional: the planned visit this session answers),
  orchard {id, owner_ref, species, variety, polygon, trees_declared,
  zones[]}, operator_id, wand {serial, firmware, model_versions{detector, tracker}},
  started_at, ended_at, route, stop_policy, seed,
  messages[]  ← the full ordered message log (both directions); each message gets an extra
                `from: "wand" | "phone"` field when it is logged,
  files[]     ← point-cloud references }
```

The backend recomputes everything from `messages[]`. The phone's live estimate is only a preview.

## 7. Data kept for improving the service

| Data | Why | Consent |
|---|---|---|
| ~20 frames per stop (JPEG) | retrain the detector on Tunisian orchards | operator ticks "training data" with the owner's agreement |
| Weighed harvest after the sale (`ground_truth`: kg, date, how weighed) | accuracy KPI, recalibrate size→weight and the missed-fruit share | owner, rewarded with a discount |
| Real sale price (`sale_outcome`) | fair-price reference | owner, optional |
| Operator timings | pricing, scheduling | internal |

## 8. What the backend adds (not the wand's job)

Size→weight tables per variety · missed-fruit correction per species · market prices · picking cost per kg · weather · Sentinel-2 zones · the estimator · the signature and verification code · the report.

## 9. Photo per tree (phone camera)

The operator can measure without the wand: **one photo per tree** along the drawn route, analysed by the server's detection model. The session keeps exactly the messages of §4, so the estimator, the seal and the reports are the same.

1. For each tree, the phone sends the photo to `POST /operator/photos` (multipart: `file`, `session_id`, `kind=tree`, `variety`). The server stores the photo, runs the model and answers the `tree_observed` fields (`walk_count`, `parts`, `diam_hist`, `canopy`, `quality`) plus a copy of the photo with the detections drawn.
2. The phone builds `tree_observed` from that answer (`row_id`, `section_id`, `side` from the route; `gps` from the phone, or the tree's satellite position when the fix is worse than 8 m) and adds `photo: {id, sha256}`.
3. The phone runs the stop draw of §5 itself (`seed` + `tree_id`, same formula) and logs `stop_request`.
4. For a drawn tree, the operator takes a close photo of the drawn part: `kind=sweep` with `face`, `level` and `walk_count_part`. The answer gives the `sweep_result` fields; the phone logs `sweep_result` with its `photo` reference.
5. At upload, the server checks every `photo` reference belongs to this session and operator and that its SHA-256 matches. The photos are linked to the report; their ids and SHA-256 are part of the **sealed** report (`photos[]`), and the client report shows them (`GET /public/reports/{share_token}/photos/{photo_id}`, `?original=true` for the untouched photo).

Until the detection model is delivered, the server uses a demo analyser (`model: "demo-random-v0"`, `backend/app/vision/analyzer.py`): plausible figures derived from the photo's hash, same photo → same result. The real model replaces it with the same output.

## 10. v1.1 additions (all optional, backward compatible)

### 10.1 One-sided sections (route)
A v1.1 route section is **one row of trees, walked once, seen from one side**. The operator never walks a section twice.

| Field | Meaning |
|---|---|
| `row_id` | the **tree row** of the section (0-based) — the row the camera looks at |
| `alley_id` | the alley the operator walks in; alley `a` runs between rows `a` and `a + 1`, so `alley_id` is `row_id` or `row_id - 1`. Rows are numbered left to right when walking towards growing tree index (`backend/app/geo/grid.py`): with `direction +1`, row `a` is on the walker's left and row `a + 1` on the right; `direction -1` swaps them |
| `side` | `left` · `right`: where the camera points, seen by the walker |
| `first_tree_idx` | index in the row (0-based) of the first tree, in walking order |
| `direction` | `+1` the tree index grows while walking, `-1` it decreases |
| `trees_expected` | trees of the section (one row) |
| `reserve` | `true`: kept aside, walked only if activated by `route_update` (§10.2); default `false` |
| `start`, `end` | GPS of the walker beside the first and the last tree |

A section without `side` is a v1.0 two-sided section (both rows of the alley, trees alternate right/left).

### 10.2 `route_update` (phone → wand, new optional message)
Sent when the phone activates reserve sections because the trees of a zone differ more than planned (adaptive sampling).
Fields: `activate` (list of `section_id`), `zone_id`, `reason` (`heterogeneity`), `cv` (coefficient of variation of the walk counts of the zone), `threshold`.
The rule depends only on the spread of the counts, never on their level, and the message is logged, so the decision can be audited.
The wand appends the activated sections to its walking order.

### 10.3 Wand button (informative)
One push button on the handle (the Enter key of a keyboard does the same on a test bench):
* **long press** (≥ 1.5 s): start the next section · end the current section early;
* **short press while walking**: "the trunk of a tree is in front of the camera now". Clicks mark trunks; a tree's fruit is the fruit seen
  closer in time to its click than to the neighbours' clicks (boundary half-way between two clicks). `tree_observed` of a tree is sent at the next click (or at the end of the section);
* **short press after a `stop_request`**: start the close sweep; a second short press ends it (`sweep_result`).

### 10.4 New optional fields
| Message | Field | Meaning |
|---|---|---|
| `status` | `section_id`, `trees_in_section`, `step` | where the wand is: `step` = `wait_section` · `walking` · `wait_sweep` · `sweeping` · `done` |
| `status` | warning `tree_skipped` | the walker moved more than 1.7 × the tree spacing without a click |
| `tree_observed` | `tree_idx` | index of the tree in its row (matches the orchard plan) |
| `tree_observed` | `click_t_ms` | time of the trunk click |
| `tree_observed` | `methods` | how figures were obtained, e.g. `{"diameter": "bbox-fixed-distance", "face": "time-from-trunk"}` |
| `stop_request` | `draw_method` | `sha256-v1` (§10.5) |
| `sweep_result` | `methods` | e.g. `{"diameter": "bbox-fixed-distance", "coverage": "time", "ripeness": "hue"}` |

`pointcloud` is left out of `sweep_result` when the wand has no depth camera.

### 10.5 Draw method `sha256-v1` (reproducible in any language)
```
h        = SHA-256( UTF-8 "ghalogram-draw-v1:<seed>:<tree_id>" )
u        = ( first 8 bytes of h, big-endian, as an unsigned integer >> 11 ) / 2^53      (exact double in 0..1)
k        = ( bytes 8..11 of h, big-endian, unsigned ) mod 6
part     = faces[k div 3] + levels[k mod 3]     faces = [alley, row], levels = [low, mid, high]
pi_tree  = clamp( base_rate * walk_count / mean_walk_so_far , pi_min , pi_max )    mean over the trees observed so far, this one included
stop if u < pi_tree and fewer than max_stops stops were drawn                  pi_part = 1/6
```
`pi_tree`, `pi_part` and `draw_u` are sent as computed (no rounding). The backend re-runs the draw for every tree of the bundle and reports the result in the quality checks.

## 11. Head sensors: IMU and 60 GHz radar (wand v0.4.0, all optional, backward compatible)

The Phase 2.1 sensing head adds an IMU and a 60 GHz radar to the camera. The wand program supports both
(`wand_pi/ghalo_wand/imu.py`, `radar.py`, `fusion.py`; `--imu mpu6050`, `--radar xm125`). They are off on the
current prototype, and every field below is then absent or keeps its v1.1 value.

| Message | Field | Meaning |
|---|---|---|
| INFO | `sensors[]` | sensors actually working: `camera`, `imu`, `radar` |
| `status` | `sensors` {`imu`, `radar`} | health: `true` / `false`; radar `"veille"` (sleeping) outside sweeps |
| `status` | warning `too_fast` | also raised when the head turns faster than 120 deg/s on average over 1 s (IMU) |
| `status` | warning `radar_off` | the radar does not answer during a sweep |
| `tree_observed` | `methods.level` | `imu-elevation` (height of the fruit from the camera pitch), `image-third` (position in the image), or `mixed` |
| `sweep_progress` | `radar_flags_open` | radar flags not yet confirmed by the camera (was always 0) |
| `sweep_progress` | `radar_hint` {`d_yaw_deg`,`d_elev_deg`,`range_m`,`text`} | where the closest open flag is from where the head points, e.g. `"à droite"` |
| `sweep_progress` | `sweep_hint` | the least swept side of the part (IMU), e.g. `"plus haut"` |
| `sweep_result` | `radar` {`flags`,`confirmed`,`radar_only`} | real values (were 0) |
| `sweep_result` | `methods.coverage` | `imu-orientation` (swept-area map) instead of `time` |
| `sweep_result` | `methods.radar` | `xm125-behind-leaf-wall` (`-range-only` when no IMU pose placed the echoes) |

**Rules.** A radar flag is an echo between 5 and 50 cm behind the closest echo (the leaf wall), at most 10 dB
weaker, seen in at least 2 radar frames at the same place (8 cm). A fruit counted by the camera during the
sweep, within 12 deg of a flag, confirms it. **`close_count` is always the camera's count: radar flags are never
counted** (Phase 2.1 design rule); `radar_only` measures what the radar would add, to be checked in the field trial.
