"""IMU and radar of the Phase 2.1 sensing head: drivers on fake I2C buses, orientation filter, fruit level from the
elevation, swept-area map, radar flags confirmed by the camera, and the whole sweep through WandSession
(messages checked against the contract schema)."""
import math

from conftest import assert_valid
from test_session_flow import START, Rig, section

from ghalo_wand.counting import CountConfig, SectionCounter, level_from_elevation, pixel_angles
from ghalo_wand.fusion import FusionConfig, HiddenFruitMap, SweepCoverage, angle_between, side_word
from ghalo_wand.imu import G, ImuTracker, Mpu6050, OrientationFilter, Pose, parse_mount
from ghalo_wand.radar import RadarFrame, RadarReader, Xm125


def pose(t=0.0, yaw=0.0, pitch=0.0, roll=0.0, rate=0.0):
    return Pose(t, yaw, pitch, roll, rate)


# ---------------------------------------------------------------------- IMU
class FakeMpuBus:
    """MPU-6050 registers: WHO_AM_I and a 14-byte burst from ACCEL_XOUT_H."""

    def __init__(self, acc_raw=(0, 0, 8192), gyro_raw=(0, 0, 655)):
        self.writes, self.acc_raw, self.gyro_raw = [], acc_raw, gyro_raw

    def write(self, addr, data):
        self.writes.append((addr, bytes(data)))

    def write_read(self, addr, data, n):
        if data[0] == Mpu6050.WHO_AM_I:
            return bytes([0x68])
        vals = list(self.acc_raw) + [0] + list(self.gyro_raw)
        return b"".join((v & 0xFFFF).to_bytes(2, "big") for v in vals)


def test_mpu6050_setup_and_scaling():
    bus = FakeMpuBus()
    imu = Mpu6050(bus)
    imu.open()
    assert (0x68, bytes([Mpu6050.SMPLRT_DIV, 9])) in bus.writes          # 100 Hz
    acc, gyro = imu.read()
    assert math.isclose(acc[2], G, rel_tol=1e-6)                          # 8192 LSB = 1 g at +-4 g
    assert math.isclose(math.degrees(gyro[2]), 10.0, rel_tol=1e-3)        # 655 LSB = 10 deg/s at +-500 deg/s


def test_mount_remaps_axes():
    m = parse_mount("-y+x+z")
    from ghalo_wand.imu import remap
    assert remap((1, 2, 3), m) == (-2, 1, 3)


def still(t, pitch_deg):
    """Accelerometer at rest with the camera looking `pitch_deg` above the horizon (camera frame x right, y down,
    z forward): 'up' = (0, -cos p, sin p)."""
    p = math.radians(pitch_deg)
    return (0.0, -G * math.cos(p), G * math.sin(p))


def test_filter_pitch_from_gravity_and_yaw_from_gyro():
    f = OrientationFilter(calib_s=1.0)
    t = 0.0
    for _ in range(110):                                  # 1.1 s still: gyro bias measured
        f.update(t, still(t, 0), (0.0, 0.0, 0.0))
        t += 0.01
    assert f.calibrated
    for _ in range(300):                                  # looks 30 deg up, still
        f.update(t, still(t, 30), (0.0, 0.0, 0.0))
        t += 0.01
    p = f.update(t, still(t, 30), (0.0, 0.0, 0.0))
    assert abs(p.pitch_deg - 30) < 1.5 and abs(p.roll_deg) < 1
    # level again, then turn right at 45 deg/s for 1 s: rotation about world "down" = +y of a level camera
    f2 = OrientationFilter(calib_s=0)
    t = 0.0
    for _ in range(100):
        f2.update(t, still(t, 0), (0.0, math.radians(45), 0.0))
        t += 0.01
    p = f2.update(t, still(t, 0), (0.0, 0.0, 0.0))
    assert abs(p.yaw_deg - 45) < 2 and abs(p.pitch_deg) < 1


def test_tracker_history_and_angular_speed(clock):
    tr = ImuTracker(sensor=None, clock=clock, filt=OrientationFilter(calib_s=0))
    for i in range(50):
        clock.t = 100 + i * 0.01
        tr.feed(clock.t, still(clock.t, 10), (0.0, math.radians(200), 0.0))
    assert tr.ok
    assert abs(tr.pose_at(100.25).t - 100.25) < 0.006
    assert tr.angular_speed_dps(100.0, 100.5) > 150
    assert tr.pose_at(50.0) is None                       # no pose that long ago


def test_level_from_elevation_and_counter_uses_the_imu():
    cfg = CountConfig()                                    # camera at 1.2 m, fruit 1.6 m away
    assert level_from_elevation(0, 1.6, cfg) == "mid"      # 1.2 m
    assert level_from_elevation(25, 1.6, cfg) == "high"    # 1.2 + 1.6 tan 25 = 1.95 m
    assert level_from_elevation(-10, 1.6, cfg) == "low"    # 0.92 m
    # the same box at the top of the image: "high" by image thirds, but the head looks down 30 deg -> low
    c = SectionCounter(cfg)
    c.click(0.0)
    for k in range(3):
        c.add_frame(0.5 + k * 0.3, 640, 480, [(7, 320, 60, 20, 20, 0.9, 15.0)], pose=pose(pitch=-30))
    tree = c.close()
    assert tree.parts["alley_low"] == 1 and tree.level_method == "imu-elevation"
    c2 = SectionCounter(cfg)
    c2.click(0.0)
    for k in range(3):
        c2.add_frame(0.5 + k * 0.3, 640, 480, [(7, 320, 60, 20, 20, 0.9, 15.0)])
    assert c2.close().parts["alley_high"] == 1


def test_pixel_angles_match_the_camera_field_of_view():
    dx, dy = pixel_angles(640, 0, 640, 480)                # top-right corner of the IMX219 image
    assert 30 < dx < 32 and 23 < dy < 25                   # ~62 x 49 deg field of view


# ---------------------------------------------------------------------- coverage
def test_sweep_coverage_grows_with_the_sweep_and_gives_a_hint():
    cov = SweepCoverage()
    cov.add(pose(yaw=0, pitch=0))
    assert 0 < cov.pct < 20
    for yaw in range(-40, 1, 2):                           # sweep only the left half, three heights
        for pitch in (-20, 0, 20):
            cov.add(pose(yaw=yaw, pitch=pitch))
    assert 40 <= cov.pct <= 70 and cov.hint() == "à droite"
    for yaw in range(0, 41, 2):
        for pitch in (-20, 0, 20):
            cov.add(pose(yaw=yaw, pitch=pitch))
    assert cov.pct == 100.0 and cov.hint() is None


# ---------------------------------------------------------------------- radar
class FakeXm125Bus:
    """XM125 distance detector registers: 16-bit address, 32-bit big-endian values."""

    def __init__(self, peaks, temp=31):
        self.regs = {0x0003: 0}
        self.peaks, self.temp, self.commands = peaks, temp, []

    def write(self, addr, data):
        reg, val = int.from_bytes(data[:2], "big"), int.from_bytes(data[2:6], "big")
        self.regs[reg] = val
        if reg == Xm125.REG_COMMAND:
            self.commands.append(val)
            if val == Xm125.CMD_MEASURE:
                self.regs[0x0010] = (self.temp << 16) | len(self.peaks)
                for i, (r, s) in enumerate(self.peaks):
                    self.regs[0x0011 + i] = round(r * 1000)
                    self.regs[0x001B + i] = round(s * 1000) & 0xFFFFFFFF

    def write_read(self, addr, data, n):
        return self.regs.get(int.from_bytes(data, "big"), 0).to_bytes(4, "big")


def test_xm125_configures_and_reads_peaks():
    bus = FakeXm125Bus([(0.32, -20.0), (0.47, -27.5)])
    r = Xm125(bus, sleep=lambda s: None)
    r.open()
    assert bus.regs[Xm125.REG_START] == 150 and bus.regs[Xm125.REG_END] == 1200
    assert bus.commands == [Xm125.CMD_APPLY_AND_CALIBRATE]
    f = r.measure(5.0)
    assert f.peaks == [(0.32, -20.0), (0.47, -27.5)] and f.temp_c == 31.0 and f.t == 5.0


def test_radar_reader_keeps_frames_and_health(clock):
    rr = RadarReader(radar=None, clock=clock)
    assert not rr.ok
    rr.add(RadarFrame(clock.t, [(0.3, -20)]))
    assert rr.ok and len(rr.frames_since(clock.t - 1)) == 1
    clock.t += 3
    assert not rr.ok                                       # nothing for 3 s


def test_hidden_fruit_flag_confirmed_by_the_camera_and_radar_only():
    m = HiddenFruitMap(FusionConfig())
    # leaf wall at 0.35 m; behind it, an echo at 0.50 m when the head looks 10 deg right, another at 0.60 m
    # when it looks 20 deg left and up. Each seen twice -> two flags.
    for t in (1.0, 1.1):
        m.add_radar(RadarFrame(t, [(0.35, -18.0), (0.50, -24.0)]), pose(t, yaw=10, pitch=0))
        m.add_radar(RadarFrame(t + .5, [(0.33, -18.0), (0.60, -26.0)]), pose(t + .5, yaw=-20, pitch=15))
    # an echo much weaker than the wall and one far behind are not candidates
    m.add_radar(RadarFrame(3.0, [(0.35, -18.0), (0.55, -45.0), (1.0, -20.0)]), pose(3.0, yaw=-40))
    assert m.summary() == {"flags": 2, "confirmed": 0, "radar_only": 2} and m.open_flags == 2
    hint = m.hint(pose(4.0, yaw=0, pitch=0))
    assert hint["text"] == "à droite" and hint["range_m"] == 0.5
    # the fan uncovers the first one: the camera sees a fruit there on 3 frames
    for _ in range(3):
        m.add_fruit(42, (11.0, 1.0))
    m.add_fruit(43, (-19.0, 14.0))                         # one frame only: not a counted fruit, no confirmation
    assert m.summary() == {"flags": 2, "confirmed": 1, "radar_only": 1}


def test_direction_helpers():
    assert abs(angle_between((0, 0), (90, 0)) - 90) < 1e-9
    assert side_word(20, 2) == "à droite" and side_word(1, -20) == "plus bas" and side_word(2, 1) == "droit devant"


# ---------------------------------------------------------------------- whole sweep through the session
class FakeImu:
    def __init__(self, clock):
        self.clock, self.yaw, self.pitch, self.rate, self.ok = clock, 0.0, 0.0, 10.0, True

    def pose_at(self, t):
        return Pose(t, self.yaw, self.pitch, 0.0, self.rate)

    def angular_speed_dps(self, t0, t1):
        return self.rate


class FakeRadar:
    def __init__(self):
        self.enabled, self.frames, self.ok = False, [], True

    def enable(self, on):
        self.enabled = on

    def frames_since(self, t):
        return [f for f in self.frames if f.t > t]


def test_session_sweep_with_imu_and_radar(clock):
    imu, radar = FakeImu(clock), FakeRadar()
    r = Rig(clock, [section(1, n=3)], imu=imu, radar=radar)
    r.s.press("long")
    r.phone("gps_fix", **START, speed_mps=0.5, heading_deg=90)
    r.visible = [(1, 100)]
    r.run(1.0)
    r.s.press("short")                                     # trunk 1
    r.visible = []
    r.run(4.0)
    r.s.press("short")                                     # trunk 2: tree 0 sent, drawn (seed) -> stop
    tree0 = r.of("tree_observed")[0]
    assert tree0["methods"]["level"] == "imu-elevation"
    assert r.s.step == "wait_sweep" and not radar.enabled
    r.s.press("short")                                     # sweep starts: radar on
    assert radar.enabled
    t0 = clock.t
    for k in range(40):                                    # 10 s: the head swings left-right, up-down
        imu.yaw, imu.pitch = -40 + 2 * k, (-20, 0, 20)[k % 3]
        r.visible = []
        if 4 <= k <= 9:                                    # looking at yaw -30, level
            imu.yaw, imu.pitch = -30.0, 0.0
        if k in (4, 5):                                    # the radar sees an echo 18 cm behind the leaf wall
            radar.frames.append(RadarFrame(clock.t + 0.1, [(0.32, -18.0), (0.50, -24.0)]))
        if 7 <= k <= 9:                                    # the fan uncovers it: the camera sees a fruit there
            r.visible = [(9, 240)]
        r.run(0.25)
    progress = r.of("sweep_progress")
    assert any(p["radar_flags_open"] == 1 for p in progress)
    r.s.press("short")                                     # end of the sweep: radar off
    res = r.of("sweep_result")[0]
    assert not radar.enabled
    assert res["radar"] == {"flags": 1, "confirmed": 1, "radar_only": 0}
    assert res["close_count"] == 1                         # the camera's count; flags are never counted
    assert res["methods"]["coverage"] == "imu-orientation" and res["methods"]["radar"] == "xm125-behind-leaf-wall"
    assert 0 < res["coverage_pct"] <= 100 and clock.t - t0 >= 10
    assert_valid(r.out)


def test_radar_off_and_too_fast_warnings(clock):
    imu, radar = FakeImu(clock), FakeRadar()
    r = Rig(clock, [section(1, n=3)], imu=imu, radar=radar)
    r.s.press("long")
    imu.rate = 300.0                                       # swinging the head: too fast even when walking slowly
    assert "too_fast" in r.s.warnings()
    imu.rate = 10.0
    r.s.press("short")
    r.run(4.0)
    r.s.press("short")                                     # stop drawn
    r.s.press("short")                                     # sweep
    radar.ok = False
    r.run(3.0)
    assert "radar_off" in r.s.warnings()
    st = r.s.status_body()
    assert st["sensors"] == {"imu": True, "radar": False}
    assert_valid(r.out)
