"""Back-office: grower requests, tours and the message outbox. Admins only."""
from __future__ import annotations

import uuid
from datetime import date
from urllib.parse import quote as urlquote

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..booking import messages, service, slots
from ..booking.service import RequestError
from ..db import get_db
from ..models import OutboxMessage, RequestStatus, Role, ServiceRequest, Tour, User, now
from ..schemas import RejectIn, RequestCreated, RequestIn, ScheduleIn, TeamConsentIn, TourIn, TourOut
from ..security import require

router = APIRouter(prefix="/admin", tags=["back-office: requests"], dependencies=[Depends(require(Role.admin))])


def _fail(e: RequestError):
    raise HTTPException(e.status_code, str(e))


def _get(db: Session, request_id: uuid.UUID) -> ServiceRequest:
    req = db.get(ServiceRequest, request_id)
    if req is None:
        raise HTTPException(404, "Request not found")
    return req


def _row(req: ServiceRequest) -> dict:
    """One line of the requests table."""
    v = next((v for v in req.visits if v.status.value in ("planned", "in_progress")), None)
    return {
        "id": str(req.id), "ref": req.ref, "status": req.status.value, "channel": req.channel,
        "created_at": req.created_at, "customer": req.customer.name, "phone": req.customer.phone,
        "phone_verified": req.customer.phone_verified_at is not None, "lang": req.customer.lang,
        "village": req.orchards[0].village if req.orchards else req.customer.village,
        "orchards": len(req.orchards), "trees": sum(o.trees_declared for o in req.orchards),
        "area_ha": round(sum(o.area_ha or 0 for o in req.orchards), 2) or None,
        "purpose": req.purpose, "deadline": req.deadline,
        "wished_day": req.wished_day, "wished_period": req.wished_period,
        "tour": req.tour.area if req.tour else None, "price_estimate_dt": req.price_estimate_dt,
        "duration_min": req.duration_min,
        "scheduled_for": v.scheduled_for if v else None, "operator_id": str(v.operator_id) if v and v.operator_id else None,
    }


@router.get("/requests")
def list_requests(status: RequestStatus | None = None, db: Session = Depends(get_db)):
    q = select(ServiceRequest).order_by(ServiceRequest.created_at.desc())
    if status:
        q = q.where(ServiceRequest.status == status)
    return [_row(r) for r in db.scalars(q).all()]


@router.get("/requests/{request_id}")
def get_request(request_id: uuid.UUID, db: Session = Depends(get_db)):
    req = _get(db, request_id)
    users = {u.id: u.full_name for u in db.scalars(select(User)).all()}
    o0 = req.orchards[0] if req.orchards else None
    return {
        **_row(req),
        "track_url": messages.track_url(req), "notes": req.notes, "team_note": req.team_note,
        "someone_present": req.someone_present, "harvest_month": req.harvest_month,
        "owner": {"name": req.owner_name, "phone": req.owner_phone} if req.owner_name else None,
        "consents": [{"given_by": c.given_by, "method": c.method, "given_at": c.given_at} for c in req.consents],
        "orchards_detail": [{"id": str(o.id), "code": o.code, "name": o.name, "village": o.village, "variety": o.variety,
                             "trees": o.trees_declared, "area_ha": o.area_ha, "lat": o.lat, "lon": o.lon,
                             "outline": o.polygon, "declared": o.declared, "access_note": o.access_note,
                             "layout_status": o.layout_status.value} for o in req.orchards],
        "visits": [{"id": str(v.id), "orchard_id": str(v.orchard_id), "day": v.scheduled_for, "period": v.period,
                    "status": v.status.value, "operator": users.get(v.operator_id), "price_dt": v.price_dt}
                   for v in req.visits],
        "days": slots.offer_days(db, o0.lat, o0.lon, req.deadline) if o0 and req.status.value in ("submitted", "scheduled") else [],
    }


@router.post("/requests", response_model=RequestCreated, status_code=201)
def create_by_phone(body: RequestIn, db: Session = Depends(get_db)):
    """A request taken on the phone or from a coop list: no phone code, consent recorded as a call."""
    try:
        req = service.create_request(db, body, channel="phone")
    except RequestError as e:
        _fail(e)
    return RequestCreated(ref=req.ref, status=req.status, track_url=f"/suivi/{req.track_token}",
                          price_estimate_dt=req.price_estimate_dt)


@router.post("/requests/{request_id}/schedule")
def schedule(request_id: uuid.UUID, body: ScheduleIn, db: Session = Depends(get_db)):
    op = db.get(User, body.operator_id)
    if op is None:
        raise HTTPException(422, "Unknown operator")
    try:
        service.schedule(db, _get(db, request_id), day=body.day, operator=op, period=body.period, prices=body.prices)
    except RequestError as e:
        _fail(e)
    return get_request(request_id, db)


@router.post("/requests/{request_id}/consent")
def record_consent(request_id: uuid.UUID, body: TeamConsentIn, db: Session = Depends(get_db)):
    """The owner agreed on the phone or on site."""
    try:
        service.give_owner_consent(db, _get(db, request_id), body.given_by, method=body.method)
    except RequestError as e:
        _fail(e)
    return get_request(request_id, db)


@router.post("/requests/{request_id}/reject")
def reject(request_id: uuid.UUID, body: RejectIn, db: Session = Depends(get_db)):
    try:
        service.reject(db, _get(db, request_id), body.reason)
    except RequestError as e:
        _fail(e)
    return get_request(request_id, db)


# ---------------------------------------------------------------- tours
@router.get("/tours")
def list_tours(db: Session = Depends(get_db)):
    users = {u.id: u.full_name for u in db.scalars(select(User)).all()}
    return [{**TourOut.model_validate(t).model_dump(mode="json"), "operator": users.get(t.operator_id),
             "booked": slots.tour_load(db, t)}
            for t in db.scalars(select(Tour).where(Tour.day >= date.today()).order_by(Tour.day)).all()]


@router.post("/tours", response_model=TourOut, status_code=201)
def create_tour(body: TourIn, db: Session = Depends(get_db)):
    t = Tour(**body.model_dump())
    db.add(t)
    db.commit()
    db.refresh(t)
    return t


@router.delete("/tours/{tour_id}", status_code=204)
def delete_tour(tour_id: uuid.UUID, db: Session = Depends(get_db)):
    t = db.get(Tour, tour_id)
    if t is None:
        raise HTTPException(404, "Tour not found")
    if slots.tour_load(db, t):
        raise HTTPException(409, "Requests are booked on this tour: move them first")
    db.delete(t)
    db.commit()


# ---------------------------------------------------------------- outbox
@router.get("/messages")
def outbox(pending: bool = True, db: Session = Depends(get_db)):
    q = select(OutboxMessage).order_by(OutboxMessage.created_at.desc())
    if pending:
        q = q.where(OutboxMessage.sent_at.is_(None))
    refs = {r.id: r.ref for r in db.scalars(select(ServiceRequest)).all()}
    return [{"id": str(m.id), "ref": refs.get(m.request_id), "kind": m.kind, "to": m.to_phone, "body": m.body,
             "created_at": m.created_at, "sent_at": m.sent_at,
             "whatsapp": f"https://wa.me/{m.to_phone.lstrip('+')}?text={urlquote(m.body)}"} for m in db.scalars(q).all()]


@router.post("/messages/{message_id}/sent", status_code=204)
def mark_sent(message_id: uuid.UUID, db: Session = Depends(get_db)):
    m = db.get(OutboxMessage, message_id)
    if m is None:
        raise HTTPException(404, "Message not found")
    m.sent_at = m.sent_at or now()
    db.commit()

