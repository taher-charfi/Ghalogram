"""Live view (Wi-Fi): served images and state; nothing drawn while nobody watches."""
import json
import time
import urllib.request

import numpy as np
import pytest

from ghalo_wand.preview import LivePreview
from ghalo_wand.vision import Vision


class FakeCamera:
    live = True

    def open(self):
        pass

    def read(self):
        f = np.zeros((480, 640, 3), np.uint8)
        f[200:260, 300:360] = (0, 140, 255)
        return int(time.monotonic() * 1000), f

    def close(self):
        pass


class FakeDetector:
    def open(self):
        pass

    def track(self, frame):
        return [(7, 330.0, 230.0, 60.0, 60.0, 0.9)]


def test_nothing_drawn_while_unwatched():
    pv = LivePreview(0)
    pv.update(np.zeros((10, 10, 3), np.uint8), [], counting=True)   # would need cv2 if it drew anything
    assert pv.status()["age_s"] is None


def test_served_images_and_state():
    pytest.importorskip("cv2")
    pv = LivePreview(18099, state=lambda: "marche", fps=lambda: 3.0, on_event=lambda t: None)
    pv.start()
    counting = {"on": False}
    v = Vision(FakeCamera(), FakeDetector(), lambda o: None, gate=lambda: counting["on"], on_event=lambda t: None,
               preview=pv)
    v.start()

    def get(path):
        return urllib.request.urlopen(f"http://127.0.0.1:18099{path}", timeout=3)

    try:
        get("/etat.json").read()                       # someone watches from now on
        time.sleep(0.8)
        s = json.loads(get("/etat.json").read())
        assert s["counting"] is False and s["in_view"] == 1 and s["age_s"] is not None
        counting["on"] = True
        time.sleep(0.4)
        s = json.loads(get("/etat.json").read())
        assert s["counting"] is True and s["state"] == "marche"
        r = get("/image.jpg")
        assert r.headers["Content-Type"] == "image/jpeg" and r.read()[:2] == b"\xff\xd8"
    finally:
        v.stop()
        pv.stop()
