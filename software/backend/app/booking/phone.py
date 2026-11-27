"""Phone numbers: normalisation and one-time codes.

The phone number is how a grower is recognised (no password). A 6-digit code checks it:
  * PHONE_VERIFICATION=dev  the code is returned to the page (development and demos only);
  * PHONE_VERIFICATION=off  no code; the request is flagged and the team calls the grower back.
An SMS gateway plugs into `deliver_code` when one is chosen.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import PhoneCode

CODE_TTL = timedelta(minutes=10)
MAX_ATTEMPTS = 5
MAX_CODES_PER_HOUR = 3


class PhoneError(ValueError):
    pass


def normalize(raw: str) -> str:
    """'22 123 456', '0021622123456', '+216 22 123 456' -> '+21622123456'. Other countries: +<8-15 digits>."""
    s = re.sub(r"[\s.\-()]", "", raw or "")
    if s.startswith("00"):
        s = "+" + s[2:]
    if re.fullmatch(r"\d{8}", s):
        s = "+216" + s
    if s.startswith("+216"):
        if not re.fullmatch(r"\+216[2-9]\d{7}", s):
            raise PhoneError("Numéro tunisien invalide : 8 chiffres attendus.")
        return s
    if not re.fullmatch(r"\+\d{8,15}", s):
        raise PhoneError("Numéro de téléphone invalide.")
    return s


def mode() -> str:
    m = get_settings().phone_verification
    if m == "dev" and get_settings().is_production:
        return "off"                       # never show codes in production
    return m


def _hash(phone: str, code: str) -> str:
    return hmac.new(get_settings().jwt_secret.encode(), f"{phone}:{code}".encode(), hashlib.sha256).hexdigest()


def deliver_code(phone: str, code: str) -> None:
    """Send the code by SMS. No gateway yet: in `dev` mode the code is returned to the page instead."""
    return None


def start(db: Session, raw_phone: str) -> dict:
    phone = normalize(raw_phone)
    if mode() == "off":
        return {"phone": phone, "mode": "off"}
    since = datetime.now(timezone.utc) - timedelta(hours=1)
    recent = db.scalar(select(func.count()).select_from(PhoneCode).where(PhoneCode.phone == phone, PhoneCode.created_at >= since)) or 0
    if recent >= MAX_CODES_PER_HOUR:
        raise PhoneError("Trop de codes demandés. Réessayez dans une heure.")
    code = f"{secrets.randbelow(10**6):06d}"
    db.add(PhoneCode(phone=phone, code_hash=_hash(phone, code), expires_at=datetime.now(timezone.utc) + CODE_TTL))
    db.commit()
    deliver_code(phone, code)
    out = {"phone": phone, "mode": mode()}
    if mode() == "dev":
        out["dev_code"] = code
    return out


def verify(db: Session, raw_phone: str, code: str) -> str:
    """Returns a proof token to send with the request."""
    phone = normalize(raw_phone)
    pc = db.scalars(select(PhoneCode).where(PhoneCode.phone == phone, PhoneCode.verified_token.is_(None))
                    .order_by(PhoneCode.created_at.desc())).first()
    now = datetime.now(timezone.utc)
    if pc is None or _aware(pc.expires_at) < now:
        raise PhoneError("Code expiré : demandez un nouveau code.")
    if pc.attempts >= MAX_ATTEMPTS:
        raise PhoneError("Trop d'essais : demandez un nouveau code.")
    pc.attempts += 1
    if not hmac.compare_digest(pc.code_hash, _hash(phone, (code or "").strip())):
        db.commit()
        raise PhoneError("Code incorrect.")
    pc.verified_token = secrets.token_urlsafe(24)
    db.commit()
    return pc.verified_token


def consume_proof(db: Session, phone: str, proof: str | None) -> bool:
    """True when `proof` was issued for this phone and not used yet (it is then used)."""
    if not proof:
        return False
    pc = db.scalar(select(PhoneCode).where(PhoneCode.verified_token == proof))
    if pc is None or pc.phone != phone or pc.used or _aware(pc.expires_at) + timedelta(hours=2) < datetime.now(timezone.utc):
        return False
    pc.used = True
    return True


def _aware(d: datetime) -> datetime:
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)      # SQLite returns naive datetimes
