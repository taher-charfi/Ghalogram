"""Tree photos: store the upload, run the analyser, link the photos to the report they end up in."""
from __future__ import annotations

import base64
import hashlib
import uuid
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import get_settings
from .models import TreePhoto, User
from .vision.analyzer import Analysis, PhotoError, analyze


def media_path(photo_id: uuid.UUID, annotated: bool) -> Path:
    return get_settings().media_dir / f"{photo_id}{'.ann' if annotated else ''}.jpg"


def store_photo(db: Session, operator: User, raw: bytes, *, session_id: str, kind: str, variety: str,
                face: str = "", level: str = "", walk_count_part: int = 0) -> tuple[TreePhoto, Analysis]:
    s = get_settings()
    if len(raw) > s.max_photo_mb * 1024 * 1024:
        raise PhotoError(f"the photo is larger than {s.max_photo_mb:g} MB")
    try:
        uuid.UUID(session_id)
    except ValueError:
        raise PhotoError("session_id is not a UUID")
    a = analyze(raw, hashlib.sha256(raw).hexdigest(), kind, variety, face, level, walk_count_part)
    p = TreePhoto(session_id=session_id, operator_id=operator.id, kind=kind,
                  sha256=hashlib.sha256(a.original_jpeg).hexdigest(),
                  annotated_sha256=hashlib.sha256(a.annotated_jpeg).hexdigest(),
                  width=a.width, height=a.height, model=a.data["model"], analysis=a.data)
    db.add(p)
    db.flush()
    s.media_dir.mkdir(parents=True, exist_ok=True)
    media_path(p.id, False).write_bytes(a.original_jpeg)
    media_path(p.id, True).write_bytes(a.annotated_jpeg)
    db.commit()
    return p, a


def photo_response(p: TreePhoto, a: Analysis) -> dict:
    return {"photo_id": str(p.id), "sha256": p.sha256, "kind": p.kind, "model": p.model, "analysis": a.data,
            "annotated_jpeg_b64": base64.b64encode(a.annotated_jpeg).decode()}


def photo_refs(bundle: dict) -> list[str]:
    """Photo ids referenced by the session's messages (tree_observed / sweep_result `photo.id`)."""
    out = []
    for m in bundle.get("messages", []):
        ref = m.get("photo")
        if isinstance(ref, dict) and ref.get("id"):
            out.append(str(ref["id"]))
    return out


def check_photo_refs(db: Session, bundle: dict, operator: User) -> list[str]:
    """Errors for photo references that are unknown, foreign, or altered."""
    errors = []
    for m in bundle.get("messages", []):
        ref = m.get("photo")
        if not isinstance(ref, dict):
            continue
        try:
            p = db.get(TreePhoto, uuid.UUID(str(ref.get("id"))))
        except ValueError:
            p = None
        if p is None or p.operator_id != operator.id or p.session_id != bundle.get("session_id"):
            errors.append(f"photo {ref.get('id')} was not uploaded for this session")
        elif ref.get("sha256") and ref["sha256"] != p.sha256:
            errors.append(f"photo {ref.get('id')} does not match the uploaded file")
    return errors


def link_photos(db: Session, bundle: dict, report_id: uuid.UUID) -> None:
    ids = [uuid.UUID(i) for i in photo_refs(bundle)]
    if ids:
        for p in db.scalars(select(TreePhoto).where(TreePhoto.id.in_(ids))):
            p.report_id = report_id
