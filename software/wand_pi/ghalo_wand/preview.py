"""Live view of the wand camera over Wi-Fi (debug and demonstration aid, not part of the measurement).

Bluetooth carries a few kB/s: far too little for images. So the wand also serves a small web page on its Wi-Fi
address (port 8080 by default):

  /            page for a browser: the live image and the state, refreshed by itself
  /image.jpg   the last annotated image (the phone app fetches it ~4 times a second)
  /flux.mjpg   the same as a continuous MJPEG stream (browsers, VLC)
  /etat.json   {"counting", "state", "fps", "in_view", "age_s", "blurred", "foliage", "tree_in_view", + live}
  /labo/index.json        the lab captures (result.json of each, newest first, without the long lists)
  /labo/<capture>/<file>  one file of a capture (images, videos, result.json, keyframes/…)

foliage = share of the image that is green leaves (excess green 2G-R-B on a sub-sampled image). The camera
"faces a tree" when foliage >= 20 % or an orange is in view: a rough sign that the operator films the row and
not the sky or the ground. `live` adds what the session knows (tree number in the section, fruits seen on the
tree in front since the last trunk click, fruits found in the current sweep).

Each image shows what the detector sees: one box per orange with its track number, a banner telling whether the
wand is COUNTING (walking or sweeping: frames go to the counter) or WAITING (camera on, nothing counted), the
processing rate and the number of oranges in view.

Cost on the Pi: an image is drawn and JPEG-encoded only while someone is watching (a request in the last 3 s),
at 640 px wide, quality 70: a few ms per frame. Nobody watching = no cost.
"""
import json
import mimetypes
import socket
from pathlib import Path
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable

WATCH_TIMEOUT_S = 3.0
OUT_WIDTH = 640
FOLIAGE_MIN = 0.20

PAGE = """<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Canne Ghalogram - vue directe</title>
<style>body{margin:0;background:#0d1a12;color:#eee;font-family:sans-serif;text-align:center}
img{width:100%;max-width:960px;display:block;margin:0 auto}#e{padding:10px;font-size:18px}
.on{color:#7CFC7C}.off{color:#bbb}.bad{color:#ff7b7b}</style></head><body>
<div id="e">connexion…</div><img src="/flux.mjpg" alt="caméra">
<script>
async function tick(){try{const r=await fetch('/etat.json',{cache:'no-store'});const s=await r.json();
const e=document.getElementById('e');
if(s.age_s===null||s.age_s>3){e.className='bad';e.textContent='Pas d\\'image de la caméra';}
else{e.className=s.counting?'on':'off';e.textContent=(s.counting?'● COMPTAGE':'○ EN ATTENTE')+' · '+s.state+
' · '+s.in_view+' orange(s) à l\\'image · '+s.fps.toFixed(1)+' img/s'+(s.blurred?' · FLOU':'');}}
catch(x){document.getElementById('e').textContent='canne injoignable';}}
setInterval(tick,1000);tick();
</script></body></html>"""


def wifi_address() -> str | None:
    """The address other devices on the Wi-Fi use to reach the Pi (no packet is sent)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        return None if ip.startswith("127.") else ip
    except OSError:
        return None
    finally:
        s.close()


def foliage_share(frame) -> float:
    """Share of green-leaf pixels (excess green > 20) on a 1/8 sub-sampled B, G, R image."""
    import numpy as np
    s = frame[::8, ::8].astype(np.int16)
    exg = 2 * s[..., 1] - s[..., 0] - s[..., 2]
    return float((exg > 20).mean())


def annotate(frame, tracks, counting: bool, state: str, fps: float, blurred: bool):
    """Copy of the frame, resized to OUT_WIDTH, with the boxes and the banner. tracks: (id, cx, cy, w, h, conf, …)."""
    import cv2
    h0, w0 = frame.shape[:2]
    k = OUT_WIDTH / w0 if w0 > OUT_WIDTH else 1.0
    img = cv2.resize(frame, (int(w0 * k), int(h0 * k))) if k != 1.0 else frame.copy()
    box_col = (255, 255, 0) if counting else (210, 210, 210)            # B, G, R: cyan stands out on leaves
    for t in tracks or []:
        tid, cx, cy, w, h, conf = t[:6]
        x0, y0 = int((cx - w / 2) * k), int((cy - h / 2) * k)
        x1, y1 = int((cx + w / 2) * k), int((cy + h / 2) * k)
        cv2.rectangle(img, (x0, y0), (x1, y1), box_col, 2)
        label = f"#{tid}" if tid is not None else f"{conf:.2f}"
        cv2.putText(img, label, (x0, max(12, y0 - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, box_col, 1, cv2.LINE_AA)
    bar = (40, 140, 40) if counting else (90, 90, 90)
    cv2.rectangle(img, (0, 0), (img.shape[1], 26), bar, -1)
    text = (f"{'COMPTAGE' if counting else 'EN ATTENTE'} | {state} | {len(tracks or [])} a l'image | {fps:.1f} img/s"
            + (" | FLOU" if blurred else ""))
    cv2.putText(img, text, (8, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
    return img


class LivePreview:
    """Holds the last annotated JPEG and serves it. `update` is called from the vision thread."""

    def __init__(self, port: int, state: Callable[[], str] = lambda: "", fps: Callable[[], float] = lambda: 0.0,
                 on_event: Callable[[str], None] = print, live: Callable[[], dict] = dict, files_root=None):
        self.port, self._state, self._fps, self._event = port, state, fps, on_event
        self._live = live
        self.files_root = Path(files_root).resolve() if files_root else None
        self._jpeg: bytes | None = None
        self._info = {"counting": False, "state": "", "fps": 0.0, "in_view": 0, "blurred": False, "foliage": 0.0,
                      "tree_in_view": False}
        self._t_last: float | None = None
        self._t_watch = 0.0
        self._cond = threading.Condition()
        self._server: ThreadingHTTPServer | None = None

    # ------------------------------------------------------------ from the vision thread
    def watched(self) -> bool:
        return time.monotonic() - self._t_watch < WATCH_TIMEOUT_S

    def update(self, frame, tracks, counting: bool, blurred: bool = False):
        if not self.watched():
            return
        import cv2
        state, fps = self._state(), self._fps()
        foliage = foliage_share(frame)
        img = annotate(frame, tracks, counting, state, fps, blurred)
        ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 70])
        if not ok:
            return
        with self._cond:
            self._jpeg = buf.tobytes()
            n = len(tracks or [])
            self._info = {"counting": counting, "state": state, "fps": round(fps, 1), "in_view": n,
                          "blurred": bool(blurred), "foliage": round(foliage, 2),
                          "tree_in_view": foliage >= FOLIAGE_MIN or n > 0}
            self._t_last = time.monotonic()
            self._cond.notify_all()

    # ------------------------------------------------------------ HTTP
    def status(self) -> dict:
        with self._cond:
            age = None if self._t_last is None else round(time.monotonic() - self._t_last, 1)
            info = {**self._info, "age_s": age}
        try:
            info.update(self._live())
        except Exception:                                # session changing under us: skip this time
            pass
        return info

    def lab_index(self) -> list:
        out = []
        if self.files_root and self.files_root.is_dir():
            for d in sorted(self.files_root.iterdir(), reverse=True):
                f = d / "result.json"
                if f.is_file():
                    try:
                        r = json.loads(f.read_text(encoding="utf-8"))
                    except (OSError, ValueError):
                        continue
                    out.append({k: v for k, v in r.items() if k not in ("diameters_mm", "boxes")})
        return out

    def lab_file(self, rel: str) -> Path | None:
        """A file under files_root, or None (also for any path that would leave the folder)."""
        if not self.files_root:
            return None
        f = (self.files_root / rel).resolve()
        if self.files_root not in f.parents or not f.is_file():
            return None
        return f

    def url(self) -> str | None:
        ip = wifi_address()
        return f"http://{ip}:{self.port}" if ip else None

    def start(self):
        preview = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):                 # quiet: the wand terminal is for the session
                pass

            def _send(self, code, ctype, body: bytes):
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Cache-Control", "no-store")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                path = self.path.split("?")[0]
                preview._t_watch = time.monotonic()
                if path == "/":
                    self._send(200, "text/html; charset=utf-8", PAGE.encode("utf-8"))
                elif path == "/etat.json":
                    self._send(200, "application/json", json.dumps(preview.status()).encode("utf-8"))
                elif path == "/image.jpg":
                    with preview._cond:
                        jpeg = preview._jpeg
                    if jpeg is None:
                        self._send(503, "text/plain; charset=utf-8", "pas encore d'image".encode("utf-8"))
                    else:
                        self._send(200, "image/jpeg", jpeg)
                elif path == "/flux.mjpg":
                    self._stream()
                elif path == "/labo/index.json":
                    self._send(200, "application/json", json.dumps(preview.lab_index(), ensure_ascii=False).encode("utf-8"))
                elif path.startswith("/labo/"):
                    from urllib.parse import unquote
                    f = preview.lab_file(unquote(path[len("/labo/"):]))
                    if f is None:
                        self._send(404, "text/plain", b"not found")
                    else:
                        ctype = mimetypes.guess_type(f.name)[0] or ("application/x-ndjson" if f.suffix == ".jsonl"
                                                                    else "application/octet-stream")
                        self._send(200, ctype, f.read_bytes())
                else:
                    self._send(404, "text/plain", b"not found")

            def _stream(self):
                self.send_response(200)
                self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                last = None
                try:
                    while True:
                        preview._t_watch = time.monotonic()
                        with preview._cond:
                            preview._cond.wait_for(lambda: preview._jpeg is not last, timeout=1.0)
                            jpeg = preview._jpeg
                        if jpeg is None or jpeg is last:
                            continue
                        last = jpeg
                        self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                                         + str(len(jpeg)).encode() + b"\r\n\r\n" + jpeg + b"\r\n")
                except (BrokenPipeError, ConnectionResetError, OSError):
                    pass                                 # the viewer went away

        try:
            self._server = ThreadingHTTPServer(("0.0.0.0", self.port), Handler)
        except OSError as e:
            self._event(f"vue directe indisponible (port {self.port} : {e})")
            return
        self._server.daemon_threads = True
        threading.Thread(target=self._server.serve_forever, name="vue-directe", daemon=True).start()
        url = self.url()
        self._event(f"vue directe : {url or f'http://<adresse du Pi>:{self.port}'} (navigateur ou application)")

    def stop(self):
        if self._server:
            self._server.shutdown()
