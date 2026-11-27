"""Reports for logged-in users, public share links, and verification."""
from __future__ import annotations

import json
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..models import Customer, GroundTruth, Orchard, Report, Role, TreePhoto, User, WandSession
from ..pdf_report import attached_report, build_report_pdf
from ..photos import media_path
from ..schemas import GroundTruthIn, ReportSummary, VerifyCheckIn
from ..sealing import canonical_json, check_signature, normalise_code, public_key_b64, public_key_pem, sha256_hex
from ..security import current_user
from .access import ensure_report_access

router = APIRouter(tags=["reports"])


def report_document(r: Report) -> dict:
    base = get_settings().public_verify_url.rstrip("/")
    doc = json.loads(r.canonical)
    doc["seal"] = {"algorithm": "Ed25519 over SHA-256-identified canonical JSON", "sha256": r.sha256,
                   "signature": r.signature, "key_id": r.key_id, "verify_code": r.verify_code,
                   "verify_url": f"{base}/v/{r.verify_code.replace('-', '')[2:]}", "revoked": r.revoked}
    return doc


@router.get("/reports", response_model=list[ReportSummary])
def list_reports(user: User = Depends(current_user), db: Session = Depends(get_db)):
    q = select(Report).order_by(Report.issued_at.desc())
    if user.role == Role.operator:
        q = q.join(WandSession, WandSession.id == Report.session_id).where(WandSession.operator_id == user.id)
    elif user.role == Role.coop_manager:
        q = (q.join(Orchard, Orchard.id == Report.orchard_id).join(Customer, Customer.id == Orchard.customer_id)
             .where(Customer.coop_id == user.coop_id))
    return db.scalars(q).all()


@router.get("/reports/{report_code}")
def get_report(report_code: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    r = ensure_report_access(db, user, db.scalar(select(Report).where(Report.report_code == report_code)))
    return report_document(r)


@router.post("/reports/{report_code}/ground-truth", status_code=201)
def add_ground_truth(report_code: str, body: GroundTruthIn, user: User = Depends(current_user),
                     db: Session = Depends(get_db)):
    r = ensure_report_access(db, user, db.scalar(select(Report).where(Report.report_code == report_code)))
    if user.role != Role.admin:
        raise HTTPException(403, "Only the Ghalogram team records the weighed harvest")
    db.add(GroundTruth(report_id=r.id, **body.model_dump()))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "The weighed harvest is already recorded for this report")
    return {"report_code": r.report_code, "error_pct": round(100 * (r.kg - body.harvested_kg) / body.harvested_kg, 1),
            "inside_range": r.kg_low <= body.harvested_kg <= r.kg_high}


# ---------------------------------------------------------------- public

@router.get("/public/reports/{share_token}", tags=["public"])
def shared_report(share_token: str, db: Session = Depends(get_db)):
    r = db.scalar(select(Report).where(Report.share_token == share_token))
    if r is None or r.revoked:
        raise HTTPException(404, "This link is not valid")
    return report_document(r)


@router.get("/public/reports/{share_token}/photos/{photo_id}", tags=["public"],
            responses={200: {"content": {"image/jpeg": {}}}})
def shared_report_photo(share_token: str, photo_id: uuid.UUID, original: bool = False, db: Session = Depends(get_db)):
    """A photo sealed into a shared report: with the detections drawn (default) or the original."""
    r = db.scalar(select(Report).where(Report.share_token == share_token))
    p = db.get(TreePhoto, photo_id)
    if r is None or r.revoked or p is None or p.report_id != r.id:
        raise HTTPException(404, "Photo not found")
    path = media_path(p.id, annotated=not original)
    if not path.exists():
        raise HTTPException(404, "Photo file missing")
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "public, max-age=86400"})


@router.get("/public/reports/{share_token}/pdf", tags=["public"], responses={200: {"content": {"application/pdf": {}}}})
def shared_report_pdf(share_token: str, db: Session = Depends(get_db)):
    """The report as a PDF, with the signed report attached inside (it can be checked on /v)."""
    r = db.scalar(select(Report).where(Report.share_token == share_token))
    if r is None or r.revoked:
        raise HTTPException(404, "This link is not valid")
    doc = report_document(r)
    photos = []
    sweeps_first = sorted(doc.get("photos", []), key=lambda p: p["kind"] != "sweep")
    for ref in sweeps_first[:2] + [p for p in doc.get("photos", []) if p["kind"] == "tree"][:6]:
        try:
            path = media_path(uuid.UUID(ref["photo_id"]), annotated=True)
        except ValueError:
            continue
        if path.exists():
            photos.append((ref, path.read_bytes()))
    pdf = build_report_pdf(doc, photos)
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="Ghalogram-{r.report_code}.pdf"'})


@router.get("/verify/key", tags=["public"])
def verify_key():
    return {"key_id": get_settings().signing_key_id, "algorithm": "Ed25519",
            "public_key_b64": public_key_b64(), "public_key_pem": public_key_pem()}


@router.get("/verify/{code}", tags=["public"])
def verify_code(code: str, db: Session = Depends(get_db)):
    """What anyone can see with only the code: enough to recognise the report, not its full content."""
    r = db.scalar(select(Report).where(Report.verify_code == normalise_code(code)))
    if r is None:
        raise HTTPException(404, "Code not found")
    o = db.get(Orchard, r.orchard_id)
    return {"verify_code": r.verify_code, "report_code": r.report_code, "issued_at": r.issued_at,
            "orchard": {"code": o.code, "variety": o.variety, "village": o.village, "trees": o.trees_declared},
            "estimate": {"kg": r.kg, "kg_low": r.kg_low, "kg_high": r.kg_high, "grade": r.grade},
            "sha256": r.sha256, "key_id": r.key_id, "revoked": r.revoked}


def _check(r: Report, canonical: str) -> dict:
    sha = sha256_hex(canonical)
    matches = sha == r.sha256
    return {"authentic": matches and not r.revoked and check_signature(canonical, r.signature),
            "matches_registered": matches, "revoked": r.revoked, "verify_code": r.verify_code,
            "registered_sha256": r.sha256, "file_sha256": sha}


@router.post("/verify/{code}/check", tags=["public"])
def verify_file(code: str, body: VerifyCheckIn, db: Session = Depends(get_db)):
    """Check that a report file someone holds is exactly the one we sealed under this code."""
    r = db.scalar(select(Report).where(Report.verify_code == normalise_code(code)))
    if r is None:
        raise HTTPException(404, "Code not found")
    if body.canonical is not None:
        canonical = body.canonical
    elif body.report is not None:
        canonical = canonical_json({k: v for k, v in body.report.items() if k != "seal"})
    else:
        raise HTTPException(422, "Send `canonical` or `report`")
    return _check(r, canonical)


@router.post("/verify/file", tags=["public"])
async def verify_uploaded_file(file: UploadFile = File(..., description="Ghalogram PDF or report JSON"),
                               db: Session = Depends(get_db)):
    """Check a report someone received: the Ghalogram PDF (its attached signed report) or the JSON file."""
    raw = await file.read()
    report = attached_report(raw) if raw[:5] == b"%PDF-" else None
    if report is None:
        try:
            report = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            report = None
    if not isinstance(report, dict) or not isinstance(report.get("seal"), dict):
        raise HTTPException(422, "This file is not a Ghalogram report (PDF or JSON)")
    r = db.scalar(select(Report).where(Report.verify_code == normalise_code(str(report["seal"].get("verify_code", "")))))
    if r is None:
        raise HTTPException(404, "Code not found")
    return _check(r, canonical_json({k: v for k, v in report.items() if k != "seal"}))
