"""Operator inputs: the push button on the handle and the keyboard (contract §10.3).

Both produce the same two events, "short" and "long" (>= 1.5 s), handed to the session.

* GpioButton: a push button between a GPIO pin (BCM numbering, default 17) and ground, internal pull-up.
  gpiozero calls us from its own thread; canne.py moves the events onto the asyncio loop.
  A hold fires "long" once while the button is still down; the release after a hold is not a short press.
* StdinReader: the keyboard on stdin (local keyboard, SSH or VNC terminal). Enter alone = short press,
  "l" + Enter = long press. In --console mode stdin also carries the phone's JSON messages: a line starting
  with "{" is JSON, anything else is a button command. When stdin is closed or absent (systemd service, no
  terminal) the reader just stops: the keyboard is unavailable, the wand goes on.
"""
import sys
import threading
from typing import Callable

HOLD_S = 1.5


class GpioButton:
    def __init__(self, pin: int, on_press: Callable[[str], None], on_event: Callable[[str], None] = print):
        self.pin, self.on_press, self._event = pin, on_press, on_event
        self._button = None
        self._held = False

    def start(self) -> bool:
        try:
            from gpiozero import Button  # preinstalled on Raspberry Pi OS
            b = Button(self.pin, pull_up=True, hold_time=HOLD_S, bounce_time=0.05)
        except Exception as e:                    # not a Pi, pin busy, no gpiozero: keyboard only
            self._event(f"bouton GPIO {self.pin} indisponible ({type(e).__name__}: {e}) : clavier seulement")
            return False
        b.when_pressed = self._pressed
        b.when_held = self._hold
        b.when_released = self._released
        self._button = b
        self._event(f"bouton prêt sur GPIO {self.pin} (court = tronc / balayage, long = section)")
        return True

    def _pressed(self):
        self._held = False

    def _hold(self):
        self._held = True
        self.on_press("long")

    def _released(self):
        if not self._held:
            self.on_press("short")
        self._held = False

    def close(self):
        if self._button:
            self._button.close()


def classify_line(line: str) -> tuple[str, object] | None:
    """('json', text) | ('button', 'short'|'long') | None for an unknown command."""
    s = line.strip()
    if s.startswith("{"):
        return "json", s
    if s == "":
        return "button", "short"
    if s.lower() in ("l", "long"):
        return "button", "long"
    return None


class StdinReader:
    def __init__(self, on_json: Callable[[str], None] | None, on_press: Callable[[str], None],
                 on_event: Callable[[str], None] = print, stream=None):
        self.on_json, self.on_press, self._event = on_json, on_press, on_event
        self.stream = stream

    def start(self):
        threading.Thread(target=self._run, name="stdin", daemon=True).start()

    def _run(self):
        stream = self.stream if self.stream is not None else sys.stdin
        if stream is None:
            self._event("pas de clavier (aucune entrée standard)")
            return
        try:
            for line in stream:
                kind = classify_line(line)
                if kind is None:
                    self._event(f"commande clavier inconnue : {line.strip()[:40]!r} "
                                "(Entrée = appui court, l + Entrée = appui long)")
                elif kind[0] == "json":
                    if self.on_json:
                        self.on_json(kind[1])
                    else:
                        self._event("message JSON au clavier ignoré (seulement en mode --console)")
                else:
                    self.on_press(kind[1])
        except (OSError, ValueError) as e:
            self._event(f"clavier indisponible ({type(e).__name__})")
            return
        self._event("fin de l'entrée clavier (stdin fermé) : clavier indisponible")
