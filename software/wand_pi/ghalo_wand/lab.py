"""Lab mode of the wand: tests the orange model alone, outside any Ghalogram visit (app « Ghalogram Labo »).

Three kinds of capture, chosen from the phone; the handle button triggers them:

  photo  one short press = one image: oranges counted on it (detection only, no tracking)
  video  short press = start, short press = stop: oranges counted once each over the clip (tracking)
  tree   same as video, for a sweep around a WHOLE tree: oranges of the tree and their weight

A long press during a recording cancels it (nothing is saved).

Every capture is saved on the Pi in ~/ghalo/labo/<capture_id>/ and described by result.json:
  raw.jpg / annotated.jpg (photo) or raw.mp4 / annotated.mp4 + frames.jsonl (video, tree);
  keyframes/*.jpg + keyframes/*.txt: images with the model's boxes in YOLO format (class 0 = orange),
  ready to be corrected in a labelling tool (CVAT, Label Studio, Roboflow) and added to the training set.
result.json holds the context typed on the phone (orchard, tree, face, light, tags), the model settings, the
count, the diameters and the weight, and later the ground truth (the count made by hand, the weighed kg)
sent by the phone: the model's error is computed from it (labo_bilan.py on the PC).

Weight: diameter_mm = box_px x distance / focal_px (no depth sensor: the distance is the one set on the phone),
weight_g = a x d^b with the variety's (a, b) (backend reference values). Both are approximate until
calibrated: comparing with weighed fruit is one of the purposes of the lab.

In a video, count = fruits tracked on >= min_frames frames. Going around a tree, the tracker can lose a fruit
and find it again under a new number: the count can then be too high. `max_in_frame` (the most oranges seen on
one image) is a lower bound; the truth is in between. Both are saved, so the error of each can be measured.

Threads: handle/press/tick run on the asyncio loop; on_frame runs in the vision thread. A lock protects the
shared state; files are written in the vision thread (one frame at a time, a few ms).
"""
import json
import shutil
import threading
import time
from datetime import datetime
from pathlib import Path
from statistics import median
from typing import Callable

from .counting import diameter_mm

MODES = ("photo", "video", "tree")
MODE_TEXT = {"photo": "photo", "video": "video", "tree": "arbre entier"}
DEFAULT_DISTANCE = {"photo": 0.5, "video": 0.5, "tree": 1.0}
VARIETIES = {  # same values as backend/app/estimation/reference.py (illustrative until calibrated)
    "Maltaise demi-sanguine": (5.25e-4, 3.0),
    "Thomson navel": (5.0e-4, 3.0),
    "Clementine": (5.6e-4, 3.0),
}
KEYFRAME_EVERY_S = 2.0
LAB_VERSION = "labo-1.0"


def weight_g(d_mm: float, a: float, b: float) -> float:
    return a * d_mm ** b


def yolo_lines(boxes, w: int, h: int) -> str:
    """YOLO labels (class cx cy w h, normalised) of boxes (id, cx, cy, bw, bh, conf, ...)."""
    out = []
    for b in boxes:
        _, cx, cy, bw, bh = b[:5]
        out.append(f"0 {cx / w:.6f} {cy / h:.6f} {bw / w:.6f} {bh / h:.6f}")
    return "\n".join(out) + ("\n" if out else "")


class LabMode:
    def __init__(self, root: Path, send: Callable[[dict], None], on_event: Callable[[str], None] = print,
                 clock: Callable[[], float] = time.monotonic, model_info: dict | None = None, min_frames: int = 2,
                 fps: Callable[[], float] = lambda: 0.0):
        self.root = Path(root)
        self._fps = fps
        self._send, self._event, self._clock = send, on_event, clock
        self.model_info = model_info or {}
        self.min_frames = min_frames
        self._lock = threading.Lock()
        self.active = False
        self.mode = "photo"
        self.settings: dict = {}
        self.recording = False
        self.photo_wanted = False
        self.reset_tracker = False           # read by the vision thread before the first frame of a recording
        self._rec: dict | None = None
        self._last_state = 0.0
        self.captures = 0

    # ------------------------------------------------------------------ from the phone (asyncio loop)
    def handle(self, m: dict) -> None:
        t = m.get("type")
        if t == "lab_start":
            mode = m.get("mode", "photo")
            if mode not in MODES:
                self._error(f"mode inconnu : {mode}")
                return
            with self._lock:
                if self.recording:
                    self._error("un enregistrement est en cours : arrêtez-le d'abord")
                    return
                variety = m.get("variety") or "Maltaise demi-sanguine"
                a, b = VARIETIES.get(variety, VARIETIES["Maltaise demi-sanguine"])
                self.active, self.mode = True, mode
                self.settings = {"distance_m": float(m.get("distance_m") or DEFAULT_DISTANCE[mode]),
                                 "variety": variety, "weight_a": float(m.get("weight_a") or a),
                                 "weight_b": float(m.get("weight_b") or b), "label": dict(m.get("label") or {})}
            self._event(f"LABO : mode {MODE_TEXT[mode]}, distance {self.settings['distance_m']} m, {variety}. "
                        + ("Appui court = une photo." if mode == "photo"
                           else "Appui court = début, appui court = fin, appui long = annuler."))
            self.send_state(force=True)
        elif t == "lab_trigger":
            self.press("short")
        elif t == "lab_cancel":
            self.press("long")
        elif t == "lab_truth":
            self._save_truth(m)
        elif t == "lab_end":
            with self._lock:
                if self.recording:
                    self._finish(cancel=True)
                self.active = False
                self.photo_wanted = False
            self._event("LABO terminé")
            self.send_state(force=True)
        else:
            self._error(f"message labo inconnu : {t}")

    def press(self, kind: str) -> None:
        if not self.active:
            return
        with self._lock:
            if kind == "long":
                if self.recording:
                    self._finish(cancel=True)
                    self._event("enregistrement annulé")
                return
            if self.mode == "photo":
                self.photo_wanted = True
                self._event("photo demandée")
            elif not self.recording:
                self._begin()
            else:
                self._finish(cancel=False)
        self.send_state(force=True)

    def stop_for_session(self) -> None:
        """A Ghalogram visit starts: the lab gives the camera and the button back."""
        if self.active:
            with self._lock:
                if self.recording:
                    self._finish(cancel=True)
                self.active = False
                self.photo_wanted = False
            self._event("LABO arrêté : une visite Ghalogram commence")

    # ------------------------------------------------------------------ state
    @property
    def wants_frames(self) -> bool:
        return self.active and (self.recording or self.photo_wanted)

    def state_text(self) -> str:
        if not self.active:
            return ""
        if self.recording and self._rec:
            return f"labo {MODE_TEXT[self.mode]} : enregistrement {self._clock() - self._rec['t0']:.0f} s"
        return f"labo {MODE_TEXT[self.mode]} : pret"

    def live(self) -> dict:
        r = self._rec
        if not (self.recording and r):
            return {}
        return {"lab_count": self._count(r), "lab_elapsed_s": round(self._clock() - r["t0"], 1)}

    def send_state(self, force: bool = False) -> None:
        now = self._clock()
        if not force and now - self._last_state < 1.0:
            return
        self._last_state = now
        body = {"active": self.active, "mode": self.mode, "recording": self.recording,
                "photo_pending": self.photo_wanted, "captures": self.captures, **self.live()}
        if self.active:
            body["distance_m"] = self.settings.get("distance_m")
        self._msg("lab_state", **body)

    def tick(self) -> None:
        if self.active:
            self.send_state()

    # ------------------------------------------------------------------ frames (vision thread)
    def on_frame(self, frame, obs, detect: Callable | None = None) -> None:
        """One processed frame. `detect(frame)` gives detection-only boxes (used for photos)."""
        import cv2
        from .preview import annotate
        with self._lock:
            if not self.active:
                return
            if self.photo_wanted:
                self.photo_wanted = False
                boxes = detect(frame) if detect else list(obs.tracks)
                self._save_photo(frame, boxes, obs)
                return
            r = self._rec
            if not (self.recording and r):
                return
            t = self._clock() - r["t0"]
            h, w = frame.shape[:2]
            if r["raw"] is None:
                fps = max(1.0, r.get("fps_hint") or 3.0)
                four = cv2.VideoWriter_fourcc(*"mp4v")
                r["raw"] = cv2.VideoWriter(str(r["dir"] / "raw.mp4"), four, fps, (w, h))
                r["ann"] = cv2.VideoWriter(str(r["dir"] / "annotated.mp4"), four, fps, (min(w, 640), int(h * min(w, 640) / w)))
                r["size"] = (w, h)
            r["raw"].write(frame)
            ann = annotate(frame, obs.tracks, True, f"labo {MODE_TEXT[self.mode]} {t:.0f} s", 0.0, obs.blurred)
            if (ann.shape[1], ann.shape[0]) != (min(w, 640), int(h * min(w, 640) / w)):
                ann = cv2.resize(ann, (min(w, 640), int(h * min(w, 640) / w)))
            r["ann"].write(ann)
            r["frames"] += 1
            r["blurred"] += 1 if obs.blurred else 0
            r["max_in_frame"] = max(r["max_in_frame"], len(obs.tracks))
            for tr in obs.tracks:
                tid, cx, cy, bw, bh, conf = tr[:6]
                if tid is None:
                    continue
                s = r["tracks"].setdefault(tid, {"frames": 0, "sizes": [], "conf": []})
                s["frames"] += 1
                s["sizes"].append(max(bw, bh))
                s["conf"].append(conf)
            r["log"].write(json.dumps({"t_s": round(t, 3), "blurred": obs.blurred,
                                       "boxes": [[tr[0], round(tr[1], 1), round(tr[2], 1), round(tr[3], 1),
                                                  round(tr[4], 1), round(tr[5], 3)] for tr in obs.tracks]}) + "\n")
            if t - r["last_key"] >= KEYFRAME_EVERY_S:
                r["last_key"] = t
                k = r["keys"]
                r["keys"] += 1
                cv2.imwrite(str(r["dir"] / "keyframes" / f"{k:04d}.jpg"), frame, [cv2.IMWRITE_JPEG_QUALITY, 92])
                (r["dir"] / "keyframes" / f"{k:04d}.txt").write_text(yolo_lines(obs.tracks, w, h))

    # ------------------------------------------------------------------ captures
    def _new_dir(self) -> tuple[str, Path]:
        cid = f"{datetime.now():%Y%m%d-%H%M%S}_{self.mode}"
        d = self.root / cid
        n = 2
        while d.exists():
            d = self.root / f"{cid}-{n}"
            n += 1
        d.mkdir(parents=True)
        return d.name, d

    def _base(self, cid: str) -> dict:
        s = self.settings
        return {"lab_version": LAB_VERSION, "capture_id": cid, "mode": self.mode,
                "created_at": datetime.now().isoformat(timespec="seconds"),
                "label": s.get("label", {}), "distance_m": s.get("distance_m"), "variety": s.get("variety"),
                "weight_model": {"a": s.get("weight_a"), "b": s.get("weight_b"), "formula": "g = a * d_mm^b"},
                "model": self.model_info, "min_frames": self.min_frames}

    def _weights(self, sizes_px: list[float], frame_w: int) -> dict:
        s = self.settings
        diams = [diameter_mm(px, s["distance_m"], frame_w) for px in sizes_px]
        grams = [weight_g(d, s["weight_a"], s["weight_b"]) for d in diams]
        return {"diameters_mm": [round(d, 1) for d in diams],
                "mean_diameter_mm": round(sum(diams) / len(diams), 1) if diams else None,
                "mean_weight_g": round(sum(grams) / len(grams), 1) if grams else None,
                "weight_kg": round(sum(grams) / 1000, 3)}

    def _save_photo(self, frame, boxes, obs) -> None:
        import cv2
        from .preview import annotate
        cid, d = self._new_dir()
        h, w = frame.shape[:2]
        cv2.imwrite(str(d / "raw.jpg"), frame, [cv2.IMWRITE_JPEG_QUALITY, 95])
        cv2.imwrite(str(d / "annotated.jpg"), annotate(frame, boxes, True, "labo photo", 0.0, obs.blurred),
                    [cv2.IMWRITE_JPEG_QUALITY, 85])
        (d / "raw.txt").write_text(yolo_lines(boxes, w, h))
        res = {**self._base(cid), "image": {"w": w, "h": h, "blurred": bool(obs.blurred)},
               "count": len(boxes), "boxes": [[round(v, 1) for v in b[1:5]] + [round(b[5], 3)] for b in boxes],
               **self._weights([max(b[3], b[4]) for b in boxes], w),
               "files": ["raw.jpg", "annotated.jpg", "raw.txt"], "ground_truth": None}
        self._write(d, res)
        self._event(f"photo {cid} : {res['count']} oranges, {res['weight_kg']} kg")
        self._result(res)

    def _begin(self) -> None:
        cid, d = self._new_dir()
        (d / "keyframes").mkdir()
        self._rec = {"cid": cid, "dir": d, "t0": self._clock(), "frames": 0, "blurred": 0, "max_in_frame": 0,
                     "tracks": {}, "raw": None, "ann": None, "size": None, "keys": 0, "last_key": -KEYFRAME_EVERY_S,
                     "log": open(d / "frames.jsonl", "w", encoding="utf-8"), "fps_hint": self._fps() or 3.0}
        self.recording = True
        self.reset_tracker = True
        self._event(f"enregistrement {MODE_TEXT[self.mode]} commencé ({cid})")

    def _count(self, r: dict) -> int:
        return sum(1 for s in r["tracks"].values() if s["frames"] >= self.min_frames)

    def _finish(self, cancel: bool) -> None:
        r, self._rec = self._rec, None
        self.recording = False
        if r is None:
            return
        for k in ("raw", "ann"):
            if r[k] is not None:
                r[k].release()
        r["log"].close()
        if cancel:
            shutil.rmtree(r["dir"], ignore_errors=True)
            return
        dur = self._clock() - r["t0"]
        kept = [s for s in r["tracks"].values() if s["frames"] >= self.min_frames]
        w = r["size"][0] if r["size"] else 640
        res = {**self._base(r["cid"]), "duration_s": round(dur, 1), "frames": r["frames"],
               "fps": round(r["frames"] / dur, 2) if dur > 0 else 0,
               "blur_ratio": round(r["blurred"] / r["frames"], 3) if r["frames"] else None,
               "count": len(kept), "max_in_frame": r["max_in_frame"], "tracks_total": len(r["tracks"]),
               **self._weights([median(s["sizes"]) for s in kept], w),
               "files": sorted(str(f.relative_to(r["dir"])).replace("\\", "/") for f in r["dir"].rglob("*") if f.is_file()),
               "ground_truth": None}
        self._write(r["dir"], res)
        self.captures += 1
        self._event(f"{MODE_TEXT[self.mode]} {r['cid']} : {res['count']} oranges ({res['max_in_frame']} au plus sur une "
                    f"image), {res['weight_kg']} kg, {dur:.0f} s")
        self._result(res)

    def _write(self, d: Path, res: dict) -> None:
        (d / "result.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")

    def _result(self, res: dict) -> None:
        if res["mode"] == "photo":
            self.captures += 1
        small = {k: v for k, v in res.items() if k not in ("diameters_mm", "boxes", "files", "model", "weight_model")}
        self._msg("lab_result", **small)

    def _save_truth(self, m: dict) -> None:
        cid = str(m.get("capture_id", ""))
        d = self.root / cid
        if not cid or "/" in cid or ".." in cid or not (d / "result.json").exists():
            self._error(f"capture inconnue : {cid}")
            return
        res = json.loads((d / "result.json").read_text(encoding="utf-8"))
        res["ground_truth"] = {k: m[k] for k in ("count", "weight_kg", "fruit_weighed", "notes", "tags") if k in m}
        res["ground_truth"]["entered_at"] = datetime.now().isoformat(timespec="seconds")
        if m.get("label"):
            res["label"] = {**res.get("label", {}), **m["label"]}
        self._write(d, res)
        self._event(f"vérité terrain enregistrée pour {cid} : {res['ground_truth'].get('count')} oranges")
        self._msg("lab_truth_saved", capture_id=cid)

    # ------------------------------------------------------------------ messages
    def _msg(self, mtype: str, **body) -> None:
        self._send({"v": "1.0", "type": mtype, "t_ms": int(self._clock() * 1000), **body})

    def _error(self, text: str) -> None:
        self._event(f"LABO : {text}")
        self._msg("lab_error", message=text)
