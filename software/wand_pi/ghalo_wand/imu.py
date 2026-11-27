"""Inertial measurement unit of the sensing head (Phase 2.1, Table I: "IMU - motion and orientation of the head").

What the wand does with it:
* while walking: the camera's elevation (pitch) gives each fruit its height on the tree, so its level
  (low / mid / high) no longer depends on how the operator holds the wand; turning the head too fast
  (motion blur) raises the `too_fast` warning;
* at a stop: the orientation of the head maps the part already swept (fusion.SweepCoverage) and places the
  radar echoes in space, so the camera can confirm them (fusion.HiddenFruitMap).

Sensor: an InvenSense MPU-6050 on the Pi's I2C bus (3.3 V, SDA = GPIO 2, SCL = GPIO 3, address 0x68), read at
100 Hz in its own thread. Any 6-axis IMU fits: only `read()` -> (accel m/s^2, gyro rad/s) changes.

Axes. Everything is expressed in the CAMERA frame (OpenCV convention): x to the right of the image, y down,
z forward along the optical axis. `mount` says how the sensor is fixed in the head, e.g. "+x+y+z" (same axes)
or "-y+x+z" (camera x = - sensor y, camera y = sensor x, camera z = sensor z).

Orientation filter (complementary filter, no magnetometer):
  u = the "up" direction seen from the head (unit vector, camera frame).
  gyro:   du/dt = -w x u           (a direction fixed in the world, seen from a rotating body)
  accel:  at rest the accelerometer measures +g upwards, so u is pulled towards a/|a| with gain `k_acc`
          (only when |a| is close to g: the operator's own accelerations are not mistaken for gravity).
  pitch = asin(u.z)               elevation of the optical axis above the horizon (+ = looking up)
  roll  = atan2(u.x, -u.y)        + = right side of the image raised
  yaw   = integral of -(w.u) dt   heading change around the vertical (+ = turned right). With no magnetometer
          the yaw drifts slowly (gyro bias): it is only used RELATIVE to the start of a sweep (~40 s), never
          as a compass heading.
The gyro bias is measured during the first `calib_s` seconds (the wand must be still) and refined whenever the
head stays still.
"""
import math
import threading
import time
from bisect import bisect_left
from collections import deque
from dataclasses import dataclass
from typing import Callable

G = 9.80665


@dataclass(frozen=True)
class Pose:
    t: float
    yaw_deg: float      # relative heading, + = right (drifts slowly: use differences over seconds only)
    pitch_deg: float    # elevation of the optical axis, + = up
    roll_deg: float     # + = right side of the image up
    rate_dps: float     # angular speed |w| in degrees per second


# ---------------------------------------------------------------------- small vector helpers (pure Python)
def _norm(v):
    return math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])


def _unit(v):
    n = _norm(v)
    return (v[0] / n, v[1] / n, v[2] / n) if n > 0 else (0.0, -1.0, 0.0)


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def parse_mount(mount: str) -> list[tuple[int, int]]:
    """'+x+y+z' -> [(sign, sensor axis index)] for camera x, y, z."""
    s = mount.replace(" ", "").lower()
    if len(s) != 6:
        raise ValueError(f"mount '{mount}': expected 3 signed axes like +x+y+z")
    out = []
    for i in range(0, 6, 2):
        sign, axis = s[i], s[i + 1]
        if sign not in "+-" or axis not in "xyz":
            raise ValueError(f"mount '{mount}': bad axis '{sign}{axis}'")
        out.append((1 if sign == "+" else -1, "xyz".index(axis)))
    if sorted(a for _, a in out) != [0, 1, 2]:
        raise ValueError(f"mount '{mount}': each sensor axis must be used once")
    return out


def remap(v, mount):
    return tuple(sign * v[axis] for sign, axis in mount)


# ---------------------------------------------------------------------- orientation filter
class OrientationFilter:
    """Complementary filter: gravity direction from gyro + accelerometer, relative yaw from the gyro."""

    def __init__(self, k_acc: float = 0.02, acc_tolerance: float = 0.15, calib_s: float = 2.0,
                 still_dps: float = 2.0, bias_gain: float = 0.01):
        self.k_acc, self.acc_tol = k_acc, acc_tolerance
        self.calib_s, self.still_rad = calib_s, math.radians(still_dps)
        self.bias_gain = bias_gain
        self.up = None                     # set from the first accelerometer sample
        self.yaw = 0.0                     # radians, relative
        self.bias = [0.0, 0.0, 0.0]
        self._calib: list = []
        self._t0 = self._last_t = None
        self.calibrated = calib_s <= 0

    def update(self, t: float, acc, gyro) -> Pose:
        if self._t0 is None:
            self._t0 = self._last_t = t
            self.up = _unit(acc)
        dt = min(max(t - self._last_t, 0.0), 0.1)       # a gap (thread late, sensor glitch) is not integrated
        self._last_t = t
        a_n = _norm(acc)
        at_rest_like = abs(a_n - G) < self.acc_tol * G

        if not self.calibrated:                           # first seconds: wand still -> gyro bias
            self._calib.append(gyro)
            self.up = _unit(acc)
            if t - self._t0 >= self.calib_s:
                n = len(self._calib)
                self.bias = [sum(g[i] for g in self._calib) / n for i in range(3)]
                self.calibrated = True
            return self._pose(t, (0.0, 0.0, 0.0))

        w = (gyro[0] - self.bias[0], gyro[1] - self.bias[1], gyro[2] - self.bias[2])
        if at_rest_like and _norm(w) < self.still_rad:     # still: refine the bias slowly
            self.bias = [b + self.bias_gain * (g - b) for b, g in zip(self.bias, gyro)]
        # gyro: rotate the up vector, integrate the heading around it
        c = _cross(w, self.up)
        up = (self.up[0] - c[0] * dt, self.up[1] - c[1] * dt, self.up[2] - c[2] * dt)
        self.yaw += -_dot(w, self.up) * dt
        # accelerometer: pull towards the measured gravity when it is trustworthy
        if at_rest_like:
            a_u = _unit(acc)
            up = tuple((1 - self.k_acc) * up[i] + self.k_acc * a_u[i] for i in range(3))
        self.up = _unit(up)
        return self._pose(t, w)

    def _pose(self, t, w) -> Pose:
        u = self.up
        return Pose(t=t, yaw_deg=math.degrees(self.yaw),
                    pitch_deg=math.degrees(math.asin(max(-1.0, min(1.0, u[2])))),
                    roll_deg=math.degrees(math.atan2(u[0], -u[1])),
                    rate_dps=math.degrees(_norm(w)))


# ---------------------------------------------------------------------- sensor driver
class Mpu6050:
    """InvenSense MPU-6050 over I2C (register map rev. 4.2). `bus` has write(addr, bytes) and
    write_read(addr, bytes, n) (see radar.SmbusI2C); tests give a fake bus."""
    ADDRESS = 0x68
    WHO_AM_I, PWR_MGMT_1, SMPLRT_DIV, CONFIG, GYRO_CONFIG, ACCEL_CONFIG, ACCEL_XOUT_H = \
        0x75, 0x6B, 0x19, 0x1A, 0x1B, 0x1C, 0x3B
    ACC_LSB_PER_G = 8192.0          # +-4 g
    GYRO_LSB_PER_DPS = 65.5         # +-500 deg/s

    def __init__(self, bus, address: int = ADDRESS):
        self.bus, self.address = bus, address

    def _w(self, reg, value):
        self.bus.write(self.address, bytes([reg, value]))

    def open(self):
        who = self.bus.write_read(self.address, bytes([self.WHO_AM_I]), 1)[0]
        if who not in (0x68, 0x70, 0x72, 0x98):     # MPU-6050 / 6500 / 9250 family
            raise OSError(f"IMU: unexpected WHO_AM_I 0x{who:02x} at 0x{self.address:02x}")
        self._w(self.PWR_MGMT_1, 0x01)              # wake up, clock from the X gyro PLL
        self._w(self.CONFIG, 0x03)                  # digital low-pass ~44 Hz (vibrations of the walk)
        self._w(self.SMPLRT_DIV, 9)                 # 1 kHz / (1 + 9) = 100 Hz
        self._w(self.GYRO_CONFIG, 0x08)             # +-500 deg/s
        self._w(self.ACCEL_CONFIG, 0x08)            # +-4 g

    def read(self):
        """(accel m/s^2, gyro rad/s) in the SENSOR frame."""
        raw = self.bus.write_read(self.address, bytes([self.ACCEL_XOUT_H]), 14)

        def s16(i):
            v = (raw[i] << 8) | raw[i + 1]
            return v - 65536 if v & 0x8000 else v
        acc = tuple(s16(i) / self.ACC_LSB_PER_G * G for i in (0, 2, 4))
        gyro = tuple(math.radians(s16(i) / self.GYRO_LSB_PER_DPS) for i in (8, 10, 12))
        return acc, gyro


# ---------------------------------------------------------------------- tracker (thread + history)
class ImuTracker:
    """Reads the sensor in its own thread, runs the filter, keeps the last `keep_s` seconds of poses.
    Times are on `clock` (the session's clock: time.monotonic on the wand, like the camera frames)."""

    def __init__(self, sensor, mount: str = "+x+y+z", rate_hz: float = 100.0, keep_s: float = 60.0,
                 clock: Callable[[], float] = time.monotonic, on_event: Callable[[str], None] = lambda t: None,
                 filt: OrientationFilter | None = None):
        self.sensor, self.mount = sensor, parse_mount(mount)
        self.period, self.keep_s = 1.0 / rate_hz, keep_s
        self.clock, self._event = clock, on_event
        self.filter = filt or OrientationFilter()
        self._poses: deque = deque()
        self._times: deque = deque()
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = None
        self.errors = 0

    # ---- feeding (thread on the wand, direct calls in tests)
    def feed(self, t: float, acc_sensor, gyro_sensor) -> Pose:
        pose = self.filter.update(t, remap(acc_sensor, self.mount), remap(gyro_sensor, self.mount))
        with self._lock:
            self._poses.append(pose)
            self._times.append(t)
            while self._times and self._times[0] < t - self.keep_s:
                self._times.popleft()
                self._poses.popleft()
        return pose

    def start(self):
        self.sensor.open()
        self._thread = threading.Thread(target=self._run, name="imu", daemon=True)
        self._thread.start()
        self._event(f"IMU prête : immobilisez la canne {self.filter.calib_s:.0f} s (mesure du biais du gyroscope)")

    def stop(self):
        self._stop.set()

    def _run(self):
        nxt = time.monotonic()
        while not self._stop.is_set():
            try:
                acc, gyro = self.sensor.read()
                self.feed(self.clock(), acc, gyro)
            except OSError as e:                     # loose wire, bus error: counted, said once in a while
                self.errors += 1
                if self.errors in (1, 10, 100) or self.errors % 1000 == 0:
                    self._event(f"IMU : erreur de lecture ({e}), {self.errors} erreur(s)")
                time.sleep(0.05)
            nxt += self.period
            time.sleep(max(0.0, nxt - time.monotonic()))
            if time.monotonic() - nxt > 1.0:          # far behind (CPU busy): do not try to catch up
                nxt = time.monotonic()

    # ---- queries
    @property
    def ok(self) -> bool:
        """Calibrated and fresh (a pose less than 0.5 s old)."""
        with self._lock:
            last = self._times[-1] if self._times else None
        return last is not None and self.filter.calibrated and self.clock() - last < 0.5

    def pose_at(self, t: float) -> Pose | None:
        """The pose closest in time to t (None if there is none within 0.2 s)."""
        with self._lock:
            if not self._times:
                return None
            i = bisect_left(self._times, t)
            cands = [j for j in (i - 1, i) if 0 <= j < len(self._times)]
            j = min(cands, key=lambda k: abs(self._times[k] - t))
            pose = self._poses[j]
        if abs(pose.t - t) > 0.2 or not self.filter.calibrated:
            return None
        return pose

    def angular_speed_dps(self, t0: float, t1: float) -> float | None:
        """Mean angular speed between t0 and t1 (None without data)."""
        with self._lock:
            rates = [p.rate_dps for p, t in zip(self._poses, self._times) if t0 <= t <= t1]
        return sum(rates) / len(rates) if rates else None
