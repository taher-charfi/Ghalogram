"""What the wand knows about itself: temperature, battery."""
from pathlib import Path

OVERHEAT_C = 80.0      # the Pi 4 slows itself down above ~80 °C


def cpu_temp_c() -> float | None:
    try:
        return int(Path("/sys/class/thermal/thermal_zone0/temp").read_text()) / 1000
    except (OSError, ValueError):
        return None      # not a Pi (PC tests)


def battery_pct() -> float:
    """No battery gauge on the prototype yet (mains or power bank without data line): reported as full.
    Replace with the gauge reading (e.g. an INA219 on I2C) when the wand gets one."""
    return 100.0
