"""Wand program, steps A-C: framing and session behaviour (runs on a PC, no Bluetooth needed).

Steps D-F are tested in test_counting.py and test_session_flow.py.

    python -m pytest wand_pi/tests
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ghalo_wand.protocol import NdjsonDecoder, packets  # noqa: E402
from ghalo_wand.session import WandSession  # noqa: E402

SID = "3f6c1a2e-0000-4000-8000-000000000001"


def start_msg(seq=0, sid=SID):
    return {"v": "1.0", "type": "session_start", "session_id": sid, "seq": seq, "t_ms": 0,
            "orchard_id": "GH-TEST", "species": "citrus", "variety": "Maltaise demi-sanguine", "seed": 7,
            "route": [{"section_id": 1, "row_id": 1, "trees_expected": 12}],
            "stop_policy": {"base_rate": .18, "pi_min": .03, "pi_max": .6}}


def control(action, seq):
    return {"v": "1.0", "type": "control", "action": action, "session_id": SID, "seq": seq, "t_ms": 0}


class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


def make(tmp_path=None):
    out, clock = [], Clock()
    s = WandSession(out.append, clock=clock, temp=lambda: 51.2, battery=lambda: 100.0, log_dir=tmp_path)
    return s, out, clock


# ---------------------------------------------------------------- framing (same as the phone)
def test_packets_rebuild_the_message_whatever_the_cut():
    m = {"v": "1.0", "type": "status", "warnings": [], "note": "é" * 300}
    for size in (20, 64, 180, 244):
        d = NdjsonDecoder()
        got = [x for p in packets(m, size) for x in d.feed(p)]
        assert got == [m]
        assert all(len(p) <= size for p in packets(m, size))


def test_several_messages_in_one_packet_and_garbage_skipped():
    d = NdjsonDecoder()
    raw = b'{"a":1}\n{"b":2}\nnot json\n{"c"'
    assert d.feed(raw) == [{"a": 1}, {"b": 2}]
    assert d.feed(b':3}\n') == [{"c": 3}]
    assert d.errors == ["not json"]


# ---------------------------------------------------------------- session
def test_status_before_a_session_has_no_seq():
    s, out, _ = make()
    s.tick()
    st = out[-1]
    assert st["type"] == "status" and "seq" not in st and "session_id" not in st
    assert st["mode"] == "idle" and st["battery_pct"] == 100.0 and st["temp_c"] == 51.2


def test_session_start_then_status_every_tick(tmp_path):
    s, out, clock = make(tmp_path)
    s.handle(start_msg())
    # v1.1 (steps D-E): after session_start the wand waits for the long press that starts the first section,
    # so the mode is "idle" (step wait_section) until then, "walk" afterwards
    assert s.active and s.mode == "idle" and s.step == "wait_section" and s.plan["orchard_id"] == "GH-TEST"
    first = out[-1]
    assert first["type"] == "status" and first["seq"] == 0 and first["session_id"] == SID and first["t_ms"] == 0
    s.press("long")
    clock.t += 2
    s.tick()
    assert out[-1]["seq"] == 1 and out[-1]["t_ms"] == 2000 and out[-1]["mode"] == "walk"
    lines = (tmp_path / f"{SID}.ndjson").read_text(encoding="utf-8").splitlines()
    assert [json.loads(x)["from"] for x in lines] == ["phone", "wand", "wand"]


def test_pause_resume_and_gps():
    s, out, _ = make()
    s.handle(start_msg())
    s.press("long")                             # start the section: walking
    s.handle(control("pause", 1))
    assert s.mode == "idle"
    s.handle(control("resume", 2))
    assert s.mode == "walk"
    s.handle({"v": "1.0", "type": "gps_fix", "session_id": SID, "seq": 3, "t_ms": 0,
              "lat": 36.6, "lon": 10.6, "acc_m": 3.5, "speed_mps": .6, "heading_deg": 90})
    assert s.last_gps == {"lat": 36.6, "lon": 10.6, "acc_m": 3.5, "speed_mps": .6, "heading_deg": 90}


def test_resend_sends_the_same_messages_again():
    s, out, clock = make()
    s.handle(start_msg())
    for _ in range(4):
        clock.t += 2
        s.tick()
    before = len(out)
    s.handle({"v": "1.0", "type": "resend_request", "session_id": SID, "seq": 1, "t_ms": 0, "from_seq": 1, "to_seq": 3})
    again = out[before:]
    assert [m["seq"] for m in again] == [1, 2, 3]
    assert again == [m for m in s.log if 1 <= m["seq"] <= 3]


def test_end_sends_the_summary_and_back_to_idle():
    s, out, _ = make()
    s.handle(start_msg())
    s.handle(control("end", 1))
    summ = out[-1]
    assert summ["type"] == "session_summary" and summ["session_id"] == SID
    assert summ["trees_observed"] == 0 and summ["stops_done"] == 0 and summ["fruits_walk_total"] == 0
    assert not s.active and s.mode == "idle"


def test_reconnection_does_not_restart_the_session():
    s, out, clock = make()
    s.handle(start_msg())
    clock.t += 2
    s.tick()
    s.handle(start_msg())                       # the phone sends it again after a reconnection
    assert s._seq == 2 and len(s.log) == 2


def test_messages_of_another_session_are_ignored():
    s, out, _ = make()
    s.handle(start_msg())
    n = len(out)
    other = control("end", 1)
    other["session_id"] = "another"
    s.handle(other)
    assert s.active and len(out) == n


def test_late_session_start_is_announced_then_joined():
    # the phone started its session while the wand was away: GPS arrives first, session_start later
    events, out = [], []
    s = WandSession(out.append, temp=lambda: 50.0, battery=lambda: 100.0, on_event=events.append)
    gps = {"v": "1.0", "type": "gps_fix", "session_id": SID, "seq": 30, "t_ms": 0, "lat": 36.9, "lon": 10.2}
    s.handle(gps)
    s.handle({**gps, "seq": 31})
    assert not s.active and out == []
    assert sum("session_start" in e for e in events) == 1          # said once, not every second
    s.handle(start_msg(seq=32))
    s.handle({**gps, "seq": 33})
    assert s.active and s.step == "wait_section" and s.last_gps["lat"] == 36.9
    assert out[-1]["type"] == "status" and out[-1]["session_id"] == SID


def test_broken_line_before_session_start_keeps_the_session_start():
    # the link dropped in the middle of a gps_fix; after reconnecting, session_start comes glued behind it
    d = NdjsonDecoder()
    cut = json.dumps({"v": "1.0", "type": "gps_fix", "lat": 36.9})[:25].encode()
    whole = (json.dumps(start_msg(seq=3)) + "\n").encode()
    got = d.feed(cut) + d.feed(whole)
    assert [m["type"] for m in got] == ["session_start"]
    assert got[0]["route"][0]["trees_expected"] == 12 and len(d.errors) == 1
