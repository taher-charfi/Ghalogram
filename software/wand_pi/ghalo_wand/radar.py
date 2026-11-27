"""60 GHz radar of the sensing head (Phase 2.1, sections II-C and II-F: "flags fruit hidden behind leaves").

Why a radar: fruit are full of water and reflect 60 GHz waves strongly, while thin leaves let part of them
through. At a stop, an echo FARTHER than the leaf wall the camera sees marks a fruit likely hidden behind the
leaves. The wand flags it (fusion.HiddenFruitMap) and guides the operator to sweep there (with the fan). The design
rule is kept everywhere: **the radar flags and guides, no fruit is ever counted from the radar alone**; the
camera confirms (or not) each flag, and radar-only flags are reported separately (`sweep_result.radar`).

Module: Acconeer **XM125** (A121 pulsed coherent radar, 60 GHz) running Acconeer's "I2C distance detector"
application. Wiring to the Pi: 3.3 V, GND, SDA (GPIO 2), SCL (GPIO 3), WAKE_UP to a GPIO held high while the
radar is used (default GPIO 27), I2C address 0x52.

I2C protocol of that application: a 16-bit register address (big-endian), then 32-bit values (big-endian).
  write: [addr_hi, addr_lo, b3, b2, b1, b0]          read: write [addr_hi, addr_lo], then read 4 bytes
Registers used (Acconeer "XM125 distance detector, I2C register map"; check them against the map shipped with
the firmware version flashed on the module):
  0x0003 DETECTOR_STATUS   bit 31 = busy, bits 16-27 = errors
  0x0010 DISTANCE_RESULT   bits 0-3 number of peaks, bit 8 near start edge, bit 9 calibration needed,
                           bit 10 measure error, bits 16-31 temperature (signed, deg C)
  0x0011..0x001A           PEAK0..9_DISTANCE (mm)
  0x001B..0x0024           PEAK0..9_STRENGTH (signed, 1000 x dB)
  0x0040 START (mm)  0x0041 END (mm)  0x0047 PEAK_SORTING (0 = closest first)  0x004B REFLECTOR_SHAPE (1 = generic)
  0x004A THRESHOLD_SENSITIVITY (0-1000)
  0x0100 COMMAND           1 = apply configuration and calibrate, 2 = measure distance, 5 = recalibrate
The radar measures only at stops (Table I: "-" while walking), when the session enables it: less power and heat.
"""
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Callable


@dataclass(frozen=True)
class RadarFrame:
    t: float
    peaks: list = field(default_factory=list)     # [(range_m, strength_db)], closest first
    temp_c: float | None = None
    near_edge: bool = False                       # an object closer than the measured range start


class SmbusI2C:
    """The Pi's I2C bus through smbus2 (pip install smbus2). Same small interface as the test fakes."""

    def __init__(self, bus_no: int = 1):
        from smbus2 import SMBus, i2c_msg
        self._bus, self._msg = SMBus(bus_no), i2c_msg

    def write(self, addr: int, data: bytes):
        self._bus.i2c_rdwr(self._msg.write(addr, list(data)))

    def write_read(self, addr: int, data: bytes, n: int) -> bytes:
        w, r = self._msg.write(addr, list(data)), self._msg.read(addr, n)
        self._bus.i2c_rdwr(w, r)
        return bytes(list(r))


class Xm125:
    ADDRESS = 0x52
    REG_STATUS, REG_RESULT, REG_PEAK0_DIST, REG_PEAK0_STRENGTH = 0x0003, 0x0010, 0x0011, 0x001B
    REG_START, REG_END, REG_PEAK_SORTING, REG_SENSITIVITY, REG_REFLECTOR, REG_COMMAND = \
        0x0040, 0x0041, 0x0047, 0x004A, 0x004B, 0x0100
    CMD_APPLY_AND_CALIBRATE, CMD_MEASURE, CMD_RECALIBRATE = 1, 2, 5
    BUSY = 1 << 31
    ERROR_MASK = 0x0FFF0000
    MAX_PEAKS = 10

    def __init__(self, bus, address: int = ADDRESS, start_m: float = 0.15, end_m: float = 1.2,
                 sensitivity: int = 500, wake: Callable[[bool], None] | None = None, sleep=time.sleep):
        self.bus, self.address = bus, address
        self.start_m, self.end_m, self.sensitivity = start_m, end_m, sensitivity
        self._wake = wake or (lambda on: None)
        self._sleep = sleep

    # ---- registers
    def write_reg(self, reg: int, value: int):
        self.bus.write(self.address, reg.to_bytes(2, "big") + (value & 0xFFFFFFFF).to_bytes(4, "big"))

    def read_reg(self, reg: int, signed: bool = False) -> int:
        return int.from_bytes(self.bus.write_read(self.address, reg.to_bytes(2, "big"), 4), "big", signed=signed)

    def _wait_ready(self, timeout_s: float = 2.0):
        t_end = time.monotonic() + timeout_s
        while True:
            st = self.read_reg(self.REG_STATUS)
            if st & self.ERROR_MASK:
                raise OSError(f"radar: detector error, status 0x{st:08x}")
            if not st & self.BUSY:
                return
            if time.monotonic() > t_end:
                raise OSError("radar: busy for too long")
            self._sleep(0.002)

    # ---- use
    def open(self):
        """Wakes the module, sets the close-range configuration (a stop: 15 cm to 1.2 m) and calibrates."""
        self._wake(True)
        self._sleep(0.05)
        self.write_reg(self.REG_START, round(self.start_m * 1000))
        self.write_reg(self.REG_END, round(self.end_m * 1000))
        self.write_reg(self.REG_PEAK_SORTING, 0)                 # closest first: peak 0 = the leaf wall
        self.write_reg(self.REG_REFLECTOR, 1)                    # generic reflectors (not a flat surface)
        self.write_reg(self.REG_SENSITIVITY, self.sensitivity)
        self.write_reg(self.REG_COMMAND, self.CMD_APPLY_AND_CALIBRATE)
        self._wait_ready()

    def close(self):
        self._wake(False)

    def measure(self, t: float) -> RadarFrame:
        self.write_reg(self.REG_COMMAND, self.CMD_MEASURE)
        self._wait_ready()
        res = self.read_reg(self.REG_RESULT)
        if res & (1 << 10):
            raise OSError("radar: measure error")
        if res & (1 << 9):                                       # temperature changed a lot: recalibrate
            self.write_reg(self.REG_COMMAND, self.CMD_RECALIBRATE)
            self._wait_ready()
        n = min(res & 0xF, self.MAX_PEAKS)
        temp = (res >> 16) & 0xFFFF
        temp = temp - 65536 if temp & 0x8000 else temp
        peaks = [(self.read_reg(self.REG_PEAK0_DIST + i) / 1000.0,
                  self.read_reg(self.REG_PEAK0_STRENGTH + i, signed=True) / 1000.0) for i in range(n)]
        return RadarFrame(t=t, peaks=sorted(peaks), temp_c=float(temp), near_edge=bool(res & (1 << 8)))


class RadarReader:
    """Measures in its own thread while enabled (stops only); keeps the last frames for the session."""

    def __init__(self, radar, rate_hz: float = 15.0, clock: Callable[[], float] = time.monotonic,
                 on_event: Callable[[str], None] = lambda t: None, keep: int = 2000):
        self.radar, self.period, self.clock, self._event = radar, 1.0 / rate_hz, clock, on_event
        self._frames: deque = deque(maxlen=keep)
        self._lock = threading.Lock()
        self._enabled = threading.Event()
        self._stop = threading.Event()
        self._opened = False
        self._last_ok: float | None = None
        self.errors = 0

    @property
    def enabled(self) -> bool:
        return self._enabled.is_set()

    def enable(self, on: bool):
        (self._enabled.set if on else self._enabled.clear)()

    @property
    def ok(self) -> bool:
        """A frame less than 2 s old (meaningful only while enabled)."""
        return self._last_ok is not None and self.clock() - self._last_ok < 2.0

    def add(self, frame: RadarFrame):
        with self._lock:
            self._frames.append(frame)
        self._last_ok = frame.t

    def frames_since(self, t: float) -> list[RadarFrame]:
        with self._lock:
            return [f for f in self._frames if f.t > t]

    def start(self):
        threading.Thread(target=self._run, name="radar", daemon=True).start()

    def stop(self):
        self._stop.set()
        self._enabled.set()

    def _run(self):
        while not self._stop.is_set():
            if not self._enabled.wait(timeout=0.5):
                if self._opened:                        # disabled: let the module sleep
                    self._opened = False
                    self._safe(self.radar.close)
                continue
            try:
                if not self._opened:
                    self.radar.open()
                    self._opened = True
                self.add(self.radar.measure(self.clock()))
            except OSError as e:
                self.errors += 1
                self._opened = False
                if self.errors in (1, 10, 100) or self.errors % 1000 == 0:
                    self._event(f"radar : {e} ({self.errors} erreur(s))")
                time.sleep(0.2)
            time.sleep(self.period)

    @staticmethod
    def _safe(fn):
        try:
            fn()
        except OSError:
            pass


def gpio_wake(pin: int) -> Callable[[bool], None]:
    """WAKE_UP line of the XM125 on a Pi GPIO (gpiozero)."""
    from gpiozero import OutputDevice
    dev = OutputDevice(pin, initial_value=False)
    return lambda on: dev.on() if on else dev.off()
