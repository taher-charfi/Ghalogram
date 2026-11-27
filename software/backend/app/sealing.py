"""Report sealing with Ed25519.

The report body is serialised canonically (sorted keys, no spaces, UTF-8). The SHA-256 of those exact
bytes is the report's fingerprint; the server signs the bytes with its private Ed25519 key. Anyone can
check a report with the public key, and the server keeps a registry (the reports table) of every
fingerprint it issued, so a file that was edited, or never issued, is detected.
"""
from __future__ import annotations

import base64
import hashlib
import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from .config import get_settings


def canonical_json(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def sha256_hex(data: str | bytes) -> str:
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def verify_code_from_sha(sha: str) -> str:
    code = base64.b32encode(bytes.fromhex(sha)[:5]).decode()      # 40 bits -> 8 base32 characters
    return f"GH-{code[:4]}-{code[4:8]}"


def normalise_code(code: str) -> str:
    c = "".join(ch for ch in code.upper() if ch.isalnum())
    if c.startswith("GH"):
        c = c[2:]
    return f"GH-{c[:4]}-{c[4:8]}" if len(c) == 8 else code.upper()


def load_or_create_key(path: Path, allow_create: bool) -> Ed25519PrivateKey:
    if path.exists():
        key = serialization.load_pem_private_key(path.read_bytes(), password=None)
        if not isinstance(key, Ed25519PrivateKey):
            raise RuntimeError(f"{path} is not an Ed25519 private key")
        return key
    if not allow_create:
        raise RuntimeError(f"signing key not found at {path}; create it with `python -m app.cli create-signing-key`")
    key = Ed25519PrivateKey.generate()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                       serialization.NoEncryption()))
    return key


@lru_cache
def signing_key() -> Ed25519PrivateKey:
    s = get_settings()
    return load_or_create_key(s.signing_key_path, allow_create=not s.is_production)


def public_key_b64(key: Ed25519PublicKey | None = None) -> str:
    key = key or signing_key().public_key()
    raw = key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return base64.b64encode(raw).decode()


def public_key_pem() -> str:
    return signing_key().public_key().public_bytes(serialization.Encoding.PEM,
                                                   serialization.PublicFormat.SubjectPublicKeyInfo).decode()


@dataclass
class Seal:
    canonical: str
    sha256: str
    signature: str     # base64
    key_id: str
    verify_code: str


def seal(body: dict) -> Seal:
    canonical = canonical_json(body)
    sig = signing_key().sign(canonical.encode("utf-8"))
    sha = sha256_hex(canonical)
    return Seal(canonical=canonical, sha256=sha, signature=base64.b64encode(sig).decode(),
                key_id=get_settings().signing_key_id, verify_code=verify_code_from_sha(sha))


def check_signature(canonical: str, signature_b64: str, public_key_b64_: str | None = None) -> bool:
    pub = (Ed25519PublicKey.from_public_bytes(base64.b64decode(public_key_b64_)) if public_key_b64_
           else signing_key().public_key())
    try:
        pub.verify(base64.b64decode(signature_b64), canonical.encode("utf-8"))
        return True
    except (InvalidSignature, ValueError):
        return False
