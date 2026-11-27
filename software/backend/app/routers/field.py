"""Endpoints used by the operator app in the field."""
from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..models import Orchard, Role, User, Visit, VisitStatus
from ..geo import layout as orchard_layout
from ..schemas import LayoutIn, OrchardPlan, OutlineIn, ReportCreated, ReportSummary, VisitOut
from ..security import require
from ..photos import photo_response, store_photo
from ..services import SessionRejected, ingest_session
from ..vision.analyzer import PhotoError

router = APIRouter(tags=["field app"])
operator_only = require(Role.operator)


@router.get("/operator/visits", response_model=list[VisitOut])
def my_visits(on: date | None = None, user: User = Depends(operator_only), db: Session = Depends(get_db)):
    q = select(Visit).where(Visit.operator_id == user.id,
                            Visit.status.in_([VisitStatus.planned, VisitStatus.in_progress]))
    if on:
        q = q.where(Visit.scheduled_for == on)
    return db.scalars(q.order_by(Visit.scheduled_for)).all()


@router.post("/operator/visits/{visit_id}/start", response_model=VisitOut)
def start_visit(visit_id: uuid.UUID, user: User = Depends(operator_only), db: Session = Depends(get_db)):
    v = db.get(Visit, visit_id)
    if v is None or v.operator_id != user.id:
        raise HTTPException(404, "Visit not found")
    if not v.owner_consent:
        raise HTTPException(409, "The owner's consent is not recorded: do not enter the orchard")
    if v.status not in (VisitStatus.planned, VisitStatus.in_progress):
        raise HTTPException(409, f"Visit is {v.status.value}")
    v.status = VisitStatus.in_progress
    db.commit()
    db.refresh(v)
    return v


def _assigned_orchard(db: Session, code: str, user: User) -> Orchard:
    o = db.scalar(select(Orchard).where(Orchard.code == code))
    assigned = o is not None and db.scalar(select(Visit.id).where(Visit.orchard_id == o.id, Visit.operator_id == user.id))
    if not assigned:
        raise HTTPException(404, "Orchard not found")
    return o


@router.get("/operator/orchards/{code}/plan", response_model=OrchardPlan)
def orchard_plan(code: str, user: User = Depends(operator_only), db: Session = Depends(get_db)):
    return _assigned_orchard(db, code, user)


# ---------------------------------------------------------------- orchard layout, checked on site (app/geo)
@router.post("/operator/orchards/{code}/row-hint")
def row_hint(code: str, body: OutlineIn, user: User = Depends(operator_only), db: Session = Depends(get_db)):
    """Row direction and spacings proposed for the outline (satellite imagery, else the outline's long side)."""
    _assigned_orchard(db, code, user)
    try:
        return orchard_layout.row_hint([p.model_dump() for p in body.outline], get_settings().imagery_tile_url)
    except orchard_layout.OutlineError as e:
        raise HTTPException(422, str(e))


@router.post("/operator/orchards/{code}/layout/preview")
def layout_preview(code: str, body: LayoutIn, user: User = Depends(operator_only), db: Session = Depends(get_db)):
    """The tree grid for these settings, not saved: the app redraws it after each change."""
    o = _assigned_orchard(db, code, user)
    try:
        return orchard_layout.preview(o, body)
    except (orchard_layout.OutlineError, orchard_layout.LayoutError) as e:
        raise HTTPException(422, str(e))


@router.put("/operator/orchards/{code}/layout", response_model=OrchardPlan)
def layout_save(code: str, body: LayoutIn, user: User = Depends(operator_only), db: Session = Depends(get_db)):
    """Saves the checked outline and grid as a new revision; returns the updated plan for the route planner."""
    o = _assigned_orchard(db, code, user)
    try:
        orchard_layout.save(db, o, body, user)
    except (orchard_layout.OutlineError, orchard_layout.LayoutError) as e:
        raise HTTPException(422, str(e))
    db.refresh(o)
    return o


@router.post("/operator/orchards/{code}/orthophoto", status_code=201,
             responses={422: {"description": "Not a PNG/JPEG, bad bounds, or the image does not cover the orchard"}})
async def upload_orthophoto(code: str, file: UploadFile = File(..., description="PNG or JPEG, north up"),
                            north: float = Form(...), south: float = Form(...), east: float = Form(...),
                            west: float = Form(...), user: User = Depends(operator_only),
                            db: Session = Depends(get_db)):
    """Drone orthophoto of the orchard (an authorised source, see app/geo/canopy.py). Once stored, the layout
    previews analyse it instead of the satellite tiles (`crowns.source = "orthophoto"`)."""
    from ..geo.canopy import OrthophotoError, store_orthophoto
    o = _assigned_orchard(db, code, user)
    s = get_settings()
    point = (o.lat, o.lon) if o.lat is not None and o.lon is not None else None
    try:
        return store_orthophoto(s.media_dir, o.code, await file.read(), north, south, east, west,
                                max_mb=s.max_orthophoto_mb, orchard_point=point)
    except OrthophotoError as e:
        raise HTTPException(422, str(e))


@router.post("/sessions", response_model=ReportCreated, status_code=201,
             responses={409: {"description": "Already uploaded with different content"},
                        422: {"description": "Bundle does not follow the contract or cannot be estimated"}})
def upload_session(bundle: dict = Body(..., description="Session bundle, contract v1.0 or v1.1"),
                   user: User = Depends(operator_only), db: Session = Depends(get_db)):
    try:
        report = ingest_session(db, bundle, user)
    except SessionRejected as e:
        raise HTTPException(e.status_code, {"message": "Session rejected", "errors": e.errors})
    base = get_settings().public_verify_url.rstrip("/")
    summary = ReportSummary.model_validate(report, from_attributes=True)
    return ReportCreated(**summary.model_dump(), share_token=report.share_token,
                         share_url=f"{base}/r/{report.share_token}")


@router.post("/operator/photos", status_code=201,
             responses={422: {"description": "Not a usable photo, or missing sweep part"}})
async def upload_photo(file: UploadFile = File(..., description="JPEG, PNG or WebP"),
                       session_id: str = Form(...), kind: str = Form(..., description="tree | sweep"),
                       variety: str = Form(""), face: str = Form(""), level: str = Form(""),
                       walk_count_part: int = Form(0),
                       user: User = Depends(operator_only), db: Session = Depends(get_db)):
    """One photo per tree (kind=tree) or per drawn part (kind=sweep). The analyser returns the contract
    fields for `tree_observed` / `sweep_result` and a copy of the photo with the detections drawn."""
    raw = await file.read()
    try:
        p, a = store_photo(db, user, raw, session_id=session_id, kind=kind, variety=variety, face=face, level=level,
                           walk_count_part=walk_count_part)
    except PhotoError as e:
        raise HTTPException(422, str(e))
    return photo_response(p, a)
