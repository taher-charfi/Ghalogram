"""BLE transport of the data contract (contract §1.1), wand side.

Same constants and framing as the phone (field_app/lib/wand/ble_protocol.dart):
both directions are a byte stream of NDJSON, one JSON object per line ended by "\n".
A BLE packet may carry part of a line or several lines: the receiver buffers and splits on "\n".
"""
import json

SERVICE_UUID = "6a1f0001-8e2b-4c39-9d7a-47484c4f0001"
RX_UUID = "6a1f0002-8e2b-4c39-9d7a-47484c4f0001"     # phone -> wand, write with response
TX_UUID = "6a1f0003-8e2b-4c39-9d7a-47484c4f0001"     # wand -> phone, notify
INFO_UUID = "6a1f0004-8e2b-4c39-9d7a-47484c4f0001"   # read: {serial, firmware, model_versions, protocol}

NAME_PREFIX = "GH-W"
PROTOCOL = "1.0"
MAX_LINE = 16 * 1024          # a message is <= 2 KB (contract §1); anything longer is garbage


def encode(message: dict) -> bytes:
    """One message as one NDJSON line."""
    return (json.dumps(message, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")


def packets(message: dict, size: int) -> list[bytes]:
    """The message cut into BLE packets of at most `size` bytes (newline included)."""
    raw = encode(message)
    return [raw[i:i + size] for i in range(0, len(raw), size)]


class NdjsonDecoder:
    """Rebuilds whole messages from BLE packets of any size."""

    def __init__(self):
        self._buf = bytearray()
        self.errors: list[str] = []          # lines that were not a JSON object (kept for the log)

    def feed(self, packet: bytes) -> list[dict]:
        out = []
        for b in packet:
            if b != 0x0A:
                self._buf.append(b)
                continue
            line = self._buf.decode("utf-8", errors="replace").strip()
            self._buf.clear()
            if not line:
                continue
            try:
                m = json.loads(line)
            except ValueError:
                # Usually the start of a message cut by a lost link, glued in front of the next whole
                # message: keep that next message (it begins at a later '{"'), drop only the broken part.
                self.errors.append(line)
                m = _last_whole_object(line)
                if m is None:
                    continue
            if isinstance(m, dict):
                out.append(m)
            else:
                self.errors.append(line)
        if len(self._buf) > MAX_LINE:
            self._buf.clear()
        return out

    def reset(self):
        self._buf.clear()


def _last_whole_object(line: str) -> dict | None:
    """The first complete JSON object found in `line` after a broken beginning, or None."""
    start = line.find('{"', 1)
    while start != -1:
        try:
            m = json.loads(line[start:])
            if isinstance(m, dict):
                return m
        except ValueError:
            pass
        start = line.find('{"', start + 1)
    return None
