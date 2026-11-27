"""Shared test helpers: import path, the contract schema validators, a fake clock and a session factory."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

SCHEMA = ROOT.parent / "contract" / "wand-messages.schema.json"
WAND_TYPES = {"status", "tree_observed", "stop_request", "sweep_progress", "sweep_result", "session_summary"}


def _validators():
    from jsonschema import Draft202012Validator
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    return {name: Draft202012Validator({"$schema": schema["$schema"], "$defs": schema["$defs"],
                                        "$ref": f"#/$defs/{name}"}) for name in schema["$defs"]}


VALIDATORS = _validators()


def assert_valid(messages):
    """Every session message the wand sent follows contract/wand-messages.schema.json."""
    for m in messages:
        if m.get("type") == "status" and "seq" not in m:
            continue                              # status before a session: outside the session envelope
        assert m["type"] in WAND_TYPES, m["type"]
        errors = [f"{'.'.join(map(str, e.absolute_path))}: {e.message}" for e in VALIDATORS[m["type"]].iter_errors(m)]
        assert not errors, (m, errors)
        assert len(json.dumps(m, separators=(",", ":")).encode()) <= 2048, "message over 2 KB"


class Clock:
    def __init__(self, t=100.0):
        self.t = t

    def __call__(self):
        return self.t


@pytest.fixture
def clock():
    return Clock()
