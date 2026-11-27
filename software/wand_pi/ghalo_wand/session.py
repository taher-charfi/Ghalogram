"""The wand's side of a session (data contract §2 to §5 and §10).

It receives the phone's messages (session_start, gps_fix, control, resend_request, route_update), the button
presses ("short" / "long") and the vision observations, keeps the session state, and produces the wand's
messages with the common envelope {v, type, session_id, seq, t_ms}. Every message sent during a session is
kept in `log`, so a gap seen by the phone can be filled (resend_request), and the whole log is written to disk.

Steps of the walk (`step` in the status):
  wait_section --long press--> walking --short press = trunk click--> ... --long press / auto end--> wait_section
  walking --a tree is drawn--> wait_sweep --short--> sweeping --short--> back to walking (or wait_section)
  no section left --> done

The last tree of a section (tree k is sent at click k+1) is sent when the section ends:
  * the operator long-presses (ends the section, even early), or
  * automatically, once the section has its `trees_expected` clicks and AUTO_CLOSE_S of walking went by
    without a new click, or
  * the session ends (control: end).
A long press while a section is open always ends it; the next long press starts the next section.

Counting uses a "walk clock" that only runs while walking (not paused, no stop pending): standing at a stop
or pausing does not widen the gap between two clicks, so the half-way boundaries stay meaningful.
The module has no hardware dependency: tests drive it with a fake clock, fake observations and presses.

Optional sensors of the Phase 2.1 sensing head (off on the current prototype; see imu.py, radar.py, fusion.py):
  imu    (imu.ImuTracker): fruit level from the camera's elevation; `too_fast` when the head turns too fast;
         at a stop, the swept-area map gives coverage_pct ("imu-orientation" instead of "time")
  radar  (radar.RadarReader): measures only during a sweep; echoes behind the leaf wall become flags
         (sweep_progress.radar_flags_open, a hint of where to sweep, sweep_result.radar). Flags are never
         counted: close_count stays the camera's count. `radar_off` when it does not answer during a sweep.
"""
import json
import time
from collections import deque
from pathlib import Path
from typing import Callable

from . import system
from .counting import CountConfig, SectionCounter, SweepCounter, ray
from .draw import decide
from .fusion import FusionConfig, HiddenFruitMap, SweepCoverage
from .route import Route, Section, distance_m

STATUS_PERIOD_S = 2.0
PROGRESS_PERIOD_S = 1.0
AUTO_CLOSE_S = 4.0              # after the last expected click, this much walking without a click ends the section
GPS_GOOD_M = 8.0                # a phone fix better than this is used as the tree position
TOO_FAST_MPS = 1.0
SKIP_FACTOR = 1.7               # tree_skipped: walked more than 1.7 x the tree spacing without a click
BLUR_WARN_RATIO = 0.5           # blur warning: more than half of the last frames blurred
LOW_LIGHT_GRAY = 40.0           # low_light warning: mean grey level (0-255) of the last frames under this
RECENT_S = 2.0                  # window of frames used for the blur / low_light warnings
IMU_FAST_DPS = 120.0            # too_fast: the head turned faster than this on average over the last second
METHODS_TREE = {"diameter": "bbox-fixed-distance", "face": "time-from-trunk"}
METHODS_SWEEP = {"diameter": "bbox-fixed-distance", "coverage": "time", "ripeness": "hue"}


class WandSession:
    def __init__(self, send: Callable[[dict], None], *, log_dir: Path | None = None,
                 clock: Callable[[], float] = time.monotonic,
                 fps: Callable[[], float] = lambda: 0.0,
                 temp: Callable[[], float | None] = system.cpu_temp_c,
                 battery: Callable[[], float] = system.battery_pct,
                 on_event: Callable[[str], None] = lambda text: None,
                 count_cfg: CountConfig | None = None,
                 sweep_target_s: float = 40.0,
                 auto_close_s: float = AUTO_CLOSE_S,
                 imu=None, radar=None, fusion_cfg: FusionConfig | None = None):
        self._send = send
        self._clock = clock
        self._fps, self._temp, self._battery = fps, temp, battery
        self._event = on_event                  # short human-readable lines for the console
        self.log_dir = log_dir
        self.cfg = count_cfg or CountConfig()
        self.sweep_target_s = sweep_target_s
        self.auto_close_s = auto_close_s
        self.imu, self.radar = imu, radar
        self.fusion_cfg = fusion_cfg or FusionConfig(min_frames=self.cfg.min_frames)

        self.session_id: str | None = None
        self.active = False                     # between session_start and control:end
        self.paused = False
        self.plan: dict = {}                    # orchard_id, species, variety, route, stop_policy, seed
        self.last_gps: dict | None = None
        self.log: list[dict] = []               # every wand message of the session, in seq order
        self._t0 = clock()
        self._seq = 0
        self._phone_seq: int | None = None
        self._unknown_sessions: set[str] = set()   # sessions seen without their session_start (warned once)
        self._reset_walk()

    def _reset_walk(self):
        self.trees_observed = 0
        self.stops_done = 0
        self.stops_skipped = 0
        self.fruits_walk_total = 0
        self.route = Route([])
        self.section: Section | None = None
        self.counter: SectionCounter | None = None
        self._clicks: list[tuple[int, dict | None, float]] = []   # per click: (t_ms, gps fix, walk time)
        self._ref_pos: dict | None = None       # where the walker was at the last click (tree_skipped)
        self._next_tree_id = 0
        self._next_stop_id = 0
        self._stops_drawn = 0
        self._walks: list[int] = []
        self.trees: dict[int, dict] = {}        # tree_id -> tree_observed body
        self.pending: dict | None = None        # stop waiting for its sweep: {stop_id, tree_id, part, user_chosen}
        self.sweep: SweepCounter | None = None
        self.hidden: HiddenFruitMap | None = None   # radar flags of the current sweep
        self.cover: SweepCoverage | None = None     # swept-area map of the current sweep (IMU)
        self._radar_t = float("-inf")               # time of the last radar frame used
        self._sweep_t0 = 0.0
        self._last_progress = 0.0
        self._walk_acc = 0.0                    # walk clock: seconds walked so far in the section ...
        self._walk_since: float | None = None   # ... plus (now - this) while walking
        self._recent: deque = deque()           # (t, blurred, mean_gray) of the last frames
        self._skipped_warned = False

    # ------------------------------------------------------------------ time and envelope
    def t_ms(self) -> int:
        return int((self._clock() - self._t0) * 1000)

    def emit(self, mtype: str, **body) -> dict:
        """Sends one wand message of the session (envelope added, kept in the log)."""
        m = {"v": "1.0", "type": mtype, "session_id": self.session_id, "seq": self._seq, "t_ms": self.t_ms(), **body}
        self._seq += 1
        self.log.append(m)
        self._write_log({**m, "from": "wand"})
        self._send(m)
        return m

    # ------------------------------------------------------------------ where the wand is
    @property
    def step(self) -> str:
        if self.pending is not None:
            return "sweeping" if self.sweep is not None else "wait_sweep"
        if self.section is not None:
            return "walking"
        return "done" if self.active and self.route.remaining == 0 else "wait_section"

    @property
    def mode(self) -> str:
        if not self.active or self.paused:
            return "idle"
        st = self.step
        return "walk" if st == "walking" else "stop" if st in ("wait_sweep", "sweeping") else "idle"

    @property
    def walking(self) -> bool:
        return self.active and not self.paused and self.step == "walking"

    @property
    def wants_frames(self) -> bool:
        """True when vision results are used (the video source waits otherwise)."""
        return self.active and not self.paused and self.step in ("walking", "sweeping")

    def _sync_walk_clock(self):
        """Starts or stops the walk clock to match the state (called after every state change)."""
        now = self._clock()
        if self.walking and self._walk_since is None:
            self._walk_since = now
        elif not self.walking and self._walk_since is not None:
            self._walk_acc += now - self._walk_since
            self._walk_since = None

    def walk_time(self, t: float | None = None) -> float | None:
        """Walk-clock time of the source time `t` (default now); None when not walking at that time."""
        if self._walk_since is None:
            return None
        t = self._clock() if t is None else t
        if t < self._walk_since:
            return None                                 # captured before walking resumed
        return self._walk_acc + (t - self._walk_since)

    # ------------------------------------------------------------------ optional sensors
    def _pose(self, t: float | None = None):
        """IMU pose at time t (default now), or None without a working IMU."""
        if self.imu is None or not self.imu.ok:
            return None
        return self.imu.pose_at(self._clock() if t is None else t)

    def _radar_enable(self, on: bool):
        if self.radar is not None:
            self.radar.enable(on)

    def sensors(self) -> dict:
        out = {}
        if self.imu is not None:
            out["imu"] = bool(self.imu.ok)
        if self.radar is not None:
            out["radar"] = bool(self.radar.ok) if self.radar.enabled else "veille"
        return out

    # ------------------------------------------------------------------ status (every 2 s)
    def warnings(self) -> list[str]:
        temp = self._temp()
        w = []
        if temp is not None and temp >= system.OVERHEAT_C:
            w.append("overheat")
        if not self.active:
            return w
        g = self.last_gps or {}
        now = self._clock()
        fast = self.walking and float(g.get("speed_mps") or 0) > TOO_FAST_MPS
        if not fast and self.mode != "idle" and self._pose(now) is not None:
            rate = self.imu.angular_speed_dps(now - 1.0, now)
            fast = rate is not None and rate > IMU_FAST_DPS        # head swung fast: blurred, missed fruit
        if fast:
            w.append("too_fast")
        if (self.radar is not None and self.sweep is not None and now - self._sweep_t0 > 2.0
                and not self.radar.ok):
            w.append("radar_off")
        recent = [r for r in self._recent if r[0] >= now - RECENT_S]
        if recent and self.mode != "idle":
            if sum(1 for r in recent if r[1]) / len(recent) > BLUR_WARN_RATIO:
                w.append("blur")
            if sum(r[2] for r in recent) / len(recent) < LOW_LIGHT_GRAY:
                w.append("low_light")
        if self.walking and self._is_tree_skipped():
            w.append("tree_skipped")
        return w

    def _is_tree_skipped(self) -> bool:
        spacing = self.section.spacing_m() if self.section else None
        here = self._good_fix()
        if not spacing or not self._ref_pos or not here:
            return False
        return distance_m(self._ref_pos, here) > SKIP_FACTOR * spacing

    def status_body(self) -> dict:
        temp = self._temp()
        body = {"battery_pct": round(self._battery(), 1), "mode": self.mode, "fps": round(self._fps(), 1),
                "warnings": self.warnings()}
        if temp is not None:
            body["temp_c"] = round(temp, 1)
        if self.imu is not None or self.radar is not None:
            body["sensors"] = self.sensors()
        if self.active:
            body["section_id"] = self.section.section_id if self.section else None
            body["trees_in_section"] = len(self._clicks) if self.section else 0
            body["step"] = self.step
        return body

    def tick(self):
        """Called every STATUS_PERIOD_S by the main loop."""
        self.poll()
        if self.active:
            st = self.emit("status", **self.status_body())
            if "tree_skipped" in st["warnings"] and not self._skipped_warned:
                self._skipped_warned = True
                self._event("ATTENTION : arbre sauté ? (distance parcourue sans clic trop grande)")
        else:
            # Before a session there is no session_id: the status only feeds the app's wand screen
            # (battery, temperature). No seq, so the phone's gap tracking of the session is not disturbed.
            self._send({"v": "1.0", "type": "status", "t_ms": self.t_ms(), **self.status_body()})

    def poll(self):
        """Called often (main loop every ~0.25 s, and at each frame): sweep progress, automatic section end."""
        if not self.active or self.paused:
            return
        now = self._clock()
        self._take_radar()
        if self.sweep is not None and self.cover is not None:
            self.cover.add(self._pose(now))
        if self.sweep is not None and now - self._last_progress >= PROGRESS_PERIOD_S:
            self._last_progress = now
            body = {"stop_id": self.pending["stop_id"], "coverage_pct": self._coverage(),
                    "fruits_found": self.sweep.fruits_found,
                    "radar_flags_open": self.hidden.open_flags if self.hidden is not None else 0}
            hint = self.hidden.hint(self._pose(now)) if self.hidden is not None else None
            if hint:
                body["radar_hint"] = hint                    # optional (contract §11): where a hidden fruit is
            side = self.cover.hint() if self.cover is not None else None
            if side:
                body["sweep_hint"] = side                    # optional (contract §11): least swept side
            self.emit("sweep_progress", **body)
        if (self.walking and self._clicks and len(self._clicks) >= self.section.trees_expected
                and self.walk_time() - self._clicks[-1][2] >= self.auto_close_s):
            self._event(f"section {self.section.section_id} : {len(self._clicks)} arbres cliqués, fin automatique")
            self._end_section()
            self._sync_walk_clock()

    def _take_radar(self):
        """Radar frames measured since the last call go to the flag map of the sweep (with the IMU pose)."""
        if self.radar is None or self.hidden is None:
            return
        for fr in self.radar.frames_since(self._radar_t):
            self._radar_t = fr.t
            if fr.t >= self._sweep_t0:
                self.hidden.add_radar(fr, self._pose(fr.t))

    # ------------------------------------------------------------------ vision
    def on_observation(self, obs):
        """One processed frame (vision.Observation), on the session's time base."""
        if not self.active or self.paused:
            return
        t = obs.t_ms / 1000
        self._recent.append((t, obs.blurred, obs.mean_gray))
        while self._recent and self._recent[0][0] < t - RECENT_S:
            self._recent.popleft()
        pose = self._pose(t)
        if self.sweep is not None:
            if t >= self._sweep_t0:
                self.sweep.add_frame(t, obs.frame_w, obs.frame_h, obs.tracks, obs.blurred, pose)
                if self.cover is not None:
                    self.cover.add(pose)
                if self.hidden is not None and pose is not None:
                    for (tid, cx, cy, *_rest) in obs.tracks:
                        if tid is not None:
                            self.hidden.add_fruit(tid, ray(pose, cx, cy, obs.frame_w, obs.frame_h))
        elif self.walking and self.counter is not None:
            wt = self.walk_time(t)
            if wt is not None:
                self.counter.add_frame(wt, obs.frame_w, obs.frame_h, obs.tracks, obs.blurred, pose)
        self.poll()

    # ------------------------------------------------------------------ button
    def press(self, kind: str):
        """'short' or 'long' from the handle button or the keyboard (contract §10.3)."""
        if not self.active:
            self._event("appui ignoré : pas de session (démarrez la séance sur le téléphone)")
            return
        if self.paused:
            self._event("appui ignoré : session en pause")
            return
        if kind == "long":
            if self.pending is not None:
                self._event("appui long refusé : un arrêt est en cours (terminez le balayage, "
                            "ou passez l'arrêt sur le téléphone)")
            elif self.section is not None:
                self._end_section()
            else:
                self._start_section()
        elif kind == "short":
            if self.pending is not None and self.sweep is None:
                self._event("arrêt en attente : pas de clic de tronc, cet appui lance le balayage")
                self._start_sweep()
            elif self.sweep is not None:
                self._end_sweep()
            elif self.section is not None:
                self._click()
            else:
                self._event("appui court ignoré : appui long pour commencer la section suivante"
                            if self.route.remaining else "appui court ignoré : parcours terminé")
        self._sync_walk_clock()

    def _start_section(self):
        s = self.route.take_next()
        if s is None:
            self._event("parcours terminé : plus de section à marcher")
            return
        self.section, self.counter = s, SectionCounter(self.cfg)
        self._clicks = []
        self._walk_acc, self._walk_since = 0.0, None
        self._ref_pos = self._good_fix() or s.start
        self._skipped_warned = False
        old = " (section v1.0 sans côté : traitée comme un seul rang)" if s.v10 else ""
        self._event(f"SECTION {s.section_id} : rang {s.row_id}, côté {s.side}, {s.trees_expected} arbres "
                    f"à partir de l'arbre {s.first_tree_idx}{old}. Appui court à chaque tronc.")

    def _click(self):
        wt = self.walk_time()
        fix = self._good_fix()
        self._clicks.append((self.t_ms(), fix or (dict(self.last_gps) if self.last_gps else None), wt))
        self._ref_pos = fix or self._ref_pos
        self._skipped_warned = False
        n, exp = len(self._clicks), self.section.trees_expected
        self._event(f"tronc {n}/{exp}" + (" (plus que prévu)" if n > exp else ""))
        tree = self.counter.click(wt)
        if tree is not None:
            self._emit_tree(tree)

    def _end_section(self):
        s, tree = self.section, self.counter.close()
        n = len(self._clicks)
        if tree is not None:
            self._emit_tree(tree)
        if n == 0:
            self._event(f"section {s.section_id} terminée sans aucun clic : aucun arbre envoyé")
        elif n < s.trees_expected:
            self._event(f"section {s.section_id} terminée avant la fin : {n}/{s.trees_expected} arbres")
        else:
            self._event(f"section {s.section_id} terminée : {n} arbres")
        self.section, self.counter = None, None
        self._walk_since = None
        self._after_stop()

    def _after_stop(self):
        if self.section is None and self.pending is None and self.route.remaining == 0:
            self._event("parcours terminé : toutes les sections sont faites")

    # ------------------------------------------------------------------ trees and draw
    def _good_fix(self) -> dict | None:
        g = self.last_gps
        if g and "lat" in g and "lon" in g and float(g.get("acc_m", 99)) <= GPS_GOOD_M:
            return {"lat": g["lat"], "lon": g["lon"], "acc_m": float(g["acc_m"])}
        return None

    def _tree_gps(self, k: int, fix: dict | None) -> dict:
        """Phone fix at the click if precise; else the position planned between the section's start and end."""
        if fix and float(fix.get("acc_m", 99)) <= GPS_GOOD_M:
            return {"lat": fix["lat"], "lon": fix["lon"], "acc_m": float(fix["acc_m"])}
        planned = self.section.planned_position(k)
        if planned:
            return planned
        if fix and "lat" in fix:
            return {"lat": fix["lat"], "lon": fix["lon"], "acc_m": float(fix.get("acc_m", 99))}
        return {"lat": 0.0, "lon": 0.0, "acc_m": 100000.0}       # position unknown: said by the accuracy

    def _emit_tree(self, tc):
        s = self.section
        click_ms, fix, _ = self._clicks[tc.index]
        tid = self._next_tree_id
        self._next_tree_id += 1
        quality = {"frames": tc.frames, "blur_ratio": tc.blur_ratio}
        if tc.speed_mps is not None:
            quality["speed_mps"] = tc.speed_mps
        # canopy and occlusion_est are left out: no depth sensor, the wand would have to invent them
        body = {"tree_id": tid, "row_id": s.row_id, "section_id": s.section_id, "side": s.side,
                "click_t_ms": click_ms, "gps": self._tree_gps(tc.index, fix), "walk_count": tc.walk_count,
                "parts": tc.parts, "diam_hist": tc.diam_hist, "quality": quality,
                "methods": {**METHODS_TREE, "level": tc.level_method}}
        idx = s.tree_idx(tc.index)
        if idx >= 0:
            body["tree_idx"] = idx
        self.emit("tree_observed", **body)
        self.trees[tid] = body
        self.trees_observed += 1
        self.fruits_walk_total += tc.walk_count
        self._walks.append(tc.walk_count)
        self._event(f"arbre {tid} (rang {s.row_id}, n° {idx}) : {tc.walk_count} fruits")
        self._draw(tid, tc.walk_count)

    def _draw(self, tid: int, walk: int):
        d = decide(self.plan.get("stop_policy") or {}, int(self.plan.get("seed") or 0), tid, walk, self._walks,
                   self._stops_drawn)
        if d is None:
            return
        stop_id = self._next_stop_id
        self._next_stop_id += 1
        self._stops_drawn += 1
        self.emit("stop_request", stop_id=stop_id, **d)
        self.pending = {"stop_id": stop_id, "tree_id": tid, "part": d["part"], "user_chosen": False}
        p = d["part"]
        self._event(f"ARRÊT {stop_id} tiré : arbre {tid}, face {p['face']}, niveau {p['level']} "
                    f"(p = {d['pi_tree']:.3f}). Revenez à cet arbre, appui court pour commencer le balayage.")

    # ------------------------------------------------------------------ close sweep
    def _start_sweep(self):
        self.sweep = SweepCounter(self.cfg)
        self._sweep_t0 = self._last_progress = self._clock()
        self.cover = SweepCoverage() if self._pose() is not None else None
        if self.cover is not None:
            self.cover.add(self._pose())
        self.hidden = HiddenFruitMap(self.fusion_cfg) if self.radar is not None else None
        self._radar_enable(True)
        self._event(f"balayage de l'arrêt {self.pending['stop_id']} commencé : appui court pour terminer")

    def _coverage(self) -> float:
        if self.cover is not None:                   # IMU: share of the part's directions the camera passed over
            return self.cover.pct
        # no IMU: coverage is estimated from the sweep time against a target duration
        elapsed = self._clock() - self._sweep_t0
        return min(100.0, elapsed / self.sweep_target_s * 100) if self.sweep_target_s > 0 else 100.0

    def _end_sweep(self):
        p, r = self.pending, self.sweep.result()
        tree = self.trees.get(p["tree_id"], {})
        part_key = f"{p['part']['face']}_{p['part']['level']}"
        self._take_radar()
        cov = self._coverage()
        methods = dict(METHODS_SWEEP)
        if self.cover is not None:
            methods["coverage"] = "imu-orientation"
        radar = {"flags": 0, "confirmed": 0, "radar_only": 0}
        if self.hidden is not None:
            radar = self.hidden.summary()            # flags only: close_count stays the camera's count
            methods["radar"] = ("xm125-behind-leaf-wall" + ("" if self.hidden.localized else "-range-only")
                                if self.hidden.radar_frames else "no-radar-frames")
        self._radar_enable(False)
        # no `pointcloud`: the wand has no depth camera (contract §10.4)
        self.emit("sweep_result", stop_id=p["stop_id"], tree_id=p["tree_id"], part=p["part"],
                  close_count=r["close_count"], walk_count_part=int(tree.get("parts", {}).get(part_key, 0)),
                  diameters_mm=r["diameters_mm"], ripeness=r["ripeness"], damage={"count": 0, "types": {}},
                  radar=radar, coverage_pct=cov,
                  duration_s=round(self._clock() - self._sweep_t0, 1), fan_used=False,
                  user_chosen=p["user_chosen"], methods=methods)
        if not p["user_chosen"]:
            self.stops_done += 1
        extra = (f", radar : {radar['flags']} signal(s), {radar['confirmed']} confirmé(s) par la caméra"
                 if self.hidden is not None else "")
        self._event(f"balayage {p['stop_id']} terminé : {r['close_count']} fruits (couverture {cov:.0f} %){extra}")
        self.pending, self.sweep, self.hidden, self.cover = None, None, None, None
        self._after_stop()

    def _cancel_pending(self):
        if self.pending is not None and not self.pending["user_chosen"]:
            self.stops_skipped += 1
        if self.sweep is not None:
            self._radar_enable(False)
        self.pending, self.sweep, self.hidden, self.cover = None, None, None, None

    # ------------------------------------------------------------------ phone -> wand
    def handle(self, m: dict):
        mtype = m.get("type")
        if m.get("v") not in (None, "1.0"):
            self._event(f"version de protocole inconnue : {m.get('v')} (message ignoré)")
            return
        if mtype == "session_start":
            self._on_start(m)
            return
        if not self.active or m.get("session_id") not in (None, self.session_id):
            sid = m.get("session_id")
            if mtype != "gps_fix":
                self._event(f"{mtype} reçu hors session (ignoré)")
            elif sid and sid not in self._unknown_sessions:
                # said once per session: the phone runs a session whose session_start never reached us
                self._unknown_sessions.add(sid)
                self._event(f"le téléphone envoie la séance {sid[:8]}… mais son début (session_start) n'a pas "
                            "été reçu : les messages sont ignorés jusqu'à ce qu'il le renvoie")
            return
        self._check_phone_seq(m)
        self._write_log({**m, "from": "phone"})
        if mtype == "gps_fix":
            self.last_gps = {k: m[k] for k in ("lat", "lon", "acc_m", "speed_mps", "heading_deg") if k in m}
            if self.walking and self.counter is not None and m.get("speed_mps") is not None:
                self.counter.add_speed(self.walk_time(), float(m["speed_mps"]))
        elif mtype == "control":
            self._on_control(m)
        elif mtype == "resend_request":
            self._on_resend(int(m.get("from_seq", 0)), int(m.get("to_seq", -1)))
        elif mtype == "route_update":
            added = self.route.activate(m.get("activate") or [])
            self._event(f"parcours mis à jour : sections de réserve ajoutées {added or 'aucune'} "
                        f"(zone {m.get('zone_id')}, cv {m.get('cv')})")
        else:
            self._event(f"type de message inconnu : {mtype} (ignoré)")
        self._sync_walk_clock()

    def _on_start(self, m: dict):
        sid = m.get("session_id")
        if self.active and sid == self.session_id:
            self._event("session_start répété (reconnexion) : la session continue")
            return
        self.session_id = sid
        self.plan = {k: m.get(k) for k in ("orchard_id", "species", "variety", "route", "stop_policy", "seed")}
        self.active, self.paused = True, False
        self.log.clear()
        self._reset_walk()
        self.route = Route(self.plan["route"])
        self.last_gps = None
        self._t0 = self._clock()
        self._seq = 0
        self._phone_seq = None
        self._write_log({**m, "from": "phone"})
        walk = [self.route.sections[i] for i in self.route.order]
        n_res = len(self.route.sections) - len(walk)
        self._event(f"SESSION {sid} : verger {self.plan['orchard_id']}, {self.plan['variety']}, "
                    f"{len(walk)} sections, {sum(s.trees_expected for s in walk)} arbres"
                    + (f", {n_res} sections de réserve" if n_res else "")
                    + ". Appui long pour commencer la première section.")
        self.emit("status", **self.status_body())

    def _on_control(self, m: dict):
        action = m.get("action")
        self._event(f"commande : {action}")
        if action == "pause":
            self.paused = True
        elif action == "resume":
            self.paused = False
        elif action == "skip_stop":
            if self.pending is None:
                self._event("aucun arrêt en attente")
            else:
                self._event(f"arrêt {self.pending['stop_id']} passé")
                self._cancel_pending()
                self._after_stop()
        elif action == "end":
            self._end_session()
        elif action == "user_sweep":
            self._user_sweep(m)

    def _user_sweep(self, m: dict):
        """A sweep on a tree the operator chose (control: user_sweep). Same flow as a drawn stop (short press
        starts, short press ends), but no draw and no stop_request, and `user_chosen: true`, so the estimator
        keeps it out of the estimate. It takes its stop_id from the same counter as the drawn stops, so ids
        stay unique. Tree: `tree_id` of the control if known, else the last tree sent. Part: `part` of the
        control if given ({face, level}), else alley / mid."""
        if self.pending is not None:
            self._event("balayage libre refusé : un arrêt est déjà en cours")
            return
        tid = m.get("tree_id")
        if tid not in self.trees:
            tid = max(self.trees) if self.trees else None
        if tid is None:
            self._event("balayage libre refusé : aucun arbre observé pour l'instant")
            return
        part = m.get("part")
        if not (isinstance(part, dict) and part.get("face") in ("alley", "row")
                and part.get("level") in ("low", "mid", "high")):
            part = {"face": "alley", "level": "mid"}
        stop_id = self._next_stop_id
        self._next_stop_id += 1
        self.pending = {"stop_id": stop_id, "tree_id": tid, "part": {"face": part["face"], "level": part["level"]},
                        "user_chosen": True}
        self._event(f"balayage libre {stop_id} sur l'arbre {tid} ({part['face']}/{part['level']}) : "
                    "appui court pour commencer")

    def finish(self, why: str = "fin locale"):
        """Ends the session from the wand side (video simulation without a phone): same as control: end."""
        if self.active:
            self._event(f"fin de session demandée par la canne ({why})")
            self._end_session()

    def _end_session(self):
        self._cancel_pending()                        # a stop drawn but never swept counts as skipped
        if self.section is not None:
            self._end_section()                       # sends the last tree (its draw is logged too)
            self._cancel_pending()
        self.emit("session_summary", trees_observed=self.trees_observed, stops_done=self.stops_done,
                  stops_skipped=self.stops_skipped, fruits_walk_total=self.fruits_walk_total, files=[])
        self.active = False
        self._walk_since = None
        self._event(f"fin de session : {self.trees_observed} arbres, {self.fruits_walk_total} fruits, "
                    f"{self.stops_done} arrêts faits, {self.stops_skipped} passés — résumé envoyé")

    def _on_resend(self, first: int, last: int):
        again = [m for m in self.log if first <= m["seq"] <= last]
        self._event(f"le téléphone redemande les messages {first} à {last} : {len(again)} renvoyés")
        for m in again:
            self._send(m)

    def _check_phone_seq(self, m: dict):
        seq = m.get("seq")
        if not isinstance(seq, int):
            return
        if self._phone_seq is not None and seq > self._phone_seq + 1:
            self._event(f"messages du téléphone manquants : {self._phone_seq + 1} à {seq - 1}")
        if self._phone_seq is None or seq > self._phone_seq:
            self._phone_seq = seq

    # ------------------------------------------------------------------ record on disk
    def _write_log(self, m: dict):
        if not self.log_dir or not self.session_id:
            return
        self.log_dir.mkdir(parents=True, exist_ok=True)
        with open(self.log_dir / f"{self.session_id}.ndjson", "a", encoding="utf-8") as f:
            f.write(json.dumps(m, ensure_ascii=False) + "\n")
