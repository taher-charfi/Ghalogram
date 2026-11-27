"""Automatic button presses for the video simulation (--video file --clics-auto N).

Lets the whole pipeline run without an orchard and without anyone at the button: detection -> trees -> draws
-> sweeps -> summary. Everything is timed on the VIDEO clock, so the same video gives the same messages.

Script, driven by the session's step:
* wait_section: long press (start the next section) `gap_s` after the previous one ended;
* walking: a trunk click every `period_s` (the first one half a period after the start); once the section has
  its `trees_expected` clicks, a long press half a period after the last click ends it (that sends the last tree);
* wait_sweep: short press at once (start the close sweep);
* sweeping: short press after `sweep_s` of video (end the sweep). The video simply goes on during the
  "sweep": those few seconds are counted as the close count of the drawn part. It shows the flow, not a real
  close count.
"""


class AutoClicker:
    def __init__(self, period_s: float = 4.0, sweep_s: float = 6.0, gap_s: float = 1.0):
        self.period_s, self.sweep_s, self.gap_s = period_s, sweep_s, gap_s
        self._next_click: float | None = None
        self._section_at: float | None = None
        self._sweep_end: float | None = None
        self._prev_step = None

    def presses(self, t: float, step: str, clicks: int, trees_expected: int) -> list[str]:
        """Presses to make at video time `t` (seconds), given where the session is."""
        out = []
        entering = step != self._prev_step
        self._prev_step = step
        if step == "wait_section":
            if self._section_at is None:
                self._section_at = t + (self.gap_s if entering else 0)
            if t >= self._section_at:
                self._section_at = None
                self._next_click = t + self.period_s / 2
                out.append("long")
        elif step == "walking":
            if entering and self._next_click is not None and self._next_click < t:
                self._next_click = t + self.period_s / 2          # back from a stop: resume the rhythm
            if self._next_click is None:
                self._next_click = t + self.period_s / 2
            if t >= self._next_click:
                if clicks >= trees_expected:
                    out.append("long")
                    self._next_click = None
                else:
                    out.append("short")
                    self._next_click = t + (self.period_s if clicks + 1 < trees_expected else self.period_s / 2)
        elif step == "wait_sweep":
            out.append("short")
            self._sweep_end = t + self.sweep_s
        elif step == "sweeping":
            if self._sweep_end is None:
                self._sweep_end = t + self.sweep_s
            if t >= self._sweep_end:
                self._sweep_end = None
                out.append("short")
        return out
