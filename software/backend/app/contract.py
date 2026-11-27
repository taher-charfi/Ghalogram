"""Validation of uploaded session bundles against the data contract (contract/wand-messages.schema.json).

Contract v1.1 only adds optional fields and the phone message `route_update`; the wire version and the
bundle version stay "1.0", so v1.0 and v1.1 bundles are both accepted."""
from __future__ import annotations

import json
from functools import lru_cache

from jsonschema import Draft202012Validator

from .config import CONTRACT_SCHEMA

SUPPORTED_BUNDLE_VERSIONS = {"1.0"}
MAX_ERRORS = 20


@lru_cache
def _validators():
    schema = json.loads(CONTRACT_SCHEMA.read_text(encoding="utf-8"))
    by_type = {}
    for name in schema["$defs"]:
        sub = {"$schema": schema["$schema"], "$defs": schema["$defs"], "$ref": f"#/$defs/{name}"}
        by_type[name] = Draft202012Validator(sub)
    return by_type


def validate_bundle(bundle: dict) -> list[str]:
    """Return a list of human-readable problems; empty means the bundle follows the contract."""
    errors: list[str] = []
    if bundle.get("bundle_version") not in SUPPORTED_BUNDLE_VERSIONS:
        errors.append(f"unsupported bundle_version {bundle.get('bundle_version')!r}")
    for key in ("session_id", "orchard", "route", "messages"):
        if key not in bundle:
            errors.append(f"missing field '{key}'")
    if errors:
        return errors
    orch = bundle["orchard"]
    for key in ("id", "variety", "trees_declared", "zones"):
        if key not in orch:
            errors.append(f"orchard: missing field '{key}'")
    validators = _validators()
    message_types = {"session_start", "gps_fix", "control", "resend_request", "status", "tree_observed",
                     "stop_request", "sweep_progress", "sweep_result", "session_summary",
                     "route_update"}                                   # v1.1 (contract §10.2)
    for i, m in enumerate(bundle["messages"]):
        t = m.get("type")
        if t not in message_types:
            errors.append(f"messages[{i}]: unknown type {t!r}")
        else:
            for e in validators[t].iter_errors(m):
                path = ".".join(str(p) for p in e.absolute_path) or "(message)"
                errors.append(f"messages[{i}] {t} {path}: {e.message}")
                break
        if m.get("session_id") not in (None, bundle["session_id"]):
            errors.append(f"messages[{i}]: session_id does not match the bundle")
        if len(errors) >= MAX_ERRORS:
            errors.append("… more errors not shown")
            break
    return errors
