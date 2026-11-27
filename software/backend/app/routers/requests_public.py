"""Public endpoints of the grower's request (no login). Pages: /demande, /suivi/{token}, /accord/{token}.

The private links (`track_token`, `consent_token`) are long random strings: whoever holds the link sees
the request, like the report share links.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..booking import phone as phones, service
from ..booking.service import RequestError
from ..config import get_settings
from ..db import get_db
from ..models import ServiceRequest
from ..schemas import (AppointmentIn, OwnerConsentIn, PhoneStartIn, PhoneVerifyIn, QuoteIn, RequestCreated, RequestIn)

router = APIRouter(prefix="/public/requests", tags=["grower request (public)"])


def _fail(e: Exception):
    code = getattr(e, "status_code", 422)
    raise HTTPException(code, str(e))


@router.get("/config")
def request_config():
    """What the page needs before the grower starts: varieties, imagery, phone check mode."""
    from ..estimation.reference import VARIETIES
    s = get_settings()
    return {"varieties": list(VARIETIES), "phone_verification": phones.mode(), "imagery_tile_url": s.imagery_tile_url,
            "lead_days": s.booking_lead_days, "horizon_days": s.booking_horizon_days,
            "center": {"lat": 36.62, "lon": 10.60, "zoom": 11}}          # Cap Bon


@router.post("/phone/start")
def phone_start(body: PhoneStartIn, db: Session = Depends(get_db)):
    try:
        return phones.start(db, body.phone)
    except phones.PhoneError as e:
        _fail(e)


@router.post("/phone/verify")
def phone_verify(body: PhoneVerifyIn, db: Session = Depends(get_db)):
    try:
        return {"phone_proof": phones.verify(db, body.phone, body.code)}
    except phones.PhoneError as e:
        _fail(e)


@router.post("/quote")
def quote(body: QuoteIn, db: Session = Depends(get_db)):
    """Estimated price, duration and the days offered, before the grower sends anything."""
    first = body.orchards[0].location
    try:
        return service.quote(db, body.orchards, first.lat, first.lon, body.deadline)
    except RequestError as e:
        _fail(e)


@router.post("", response_model=RequestCreated, status_code=201)
def create(body: RequestIn, db: Session = Depends(get_db)):
    try:
        req = service.create_request(db, body)
    except RequestError as e:
        _fail(e)
    return RequestCreated(ref=req.ref, status=req.status, track_url=f"/suivi/{req.track_token}",
                          price_estimate_dt=req.price_estimate_dt)


def _by_track(db: Session, token: str) -> ServiceRequest:
    req = db.scalar(select(ServiceRequest).where(ServiceRequest.track_token == token))
    if req is None:
        raise HTTPException(404, "Demande introuvable")
    return req


@router.get("/track/{token}")
def track(token: str, db: Session = Depends(get_db)):
    return service.public_view(db, _by_track(db, token))


@router.post("/track/{token}/cancel")
def cancel(token: str, db: Session = Depends(get_db)):
    try:
        req = service.cancel_by_grower(db, _by_track(db, token))
    except RequestError as e:
        _fail(e)
    return service.public_view(db, req)


@router.post("/track/{token}/move")
def move(token: str, body: AppointmentIn, db: Session = Depends(get_db)):
    try:
        req = service.move_by_grower(db, _by_track(db, token), body)
    except RequestError as e:
        _fail(e)
    return service.public_view(db, req)


@router.get("/track/{token}/days")
def days(token: str, db: Session = Depends(get_db)):
    from ..booking.slots import offer_days
    req = _by_track(db, token)
    o = req.orchards[0]
    return offer_days(db, o.lat, o.lon, req.deadline)


def _by_consent(db: Session, token: str) -> ServiceRequest:
    req = db.scalar(select(ServiceRequest).where(ServiceRequest.consent_token == token))
    if req is None:
        raise HTTPException(404, "Ce lien n'est plus valable")
    return req


@router.get("/consent/{token}")
def consent_view(token: str, db: Session = Depends(get_db)):
    """What the owner sees before agreeing: who asks, which orchards, what the operator will do."""
    req = _by_consent(db, token)
    return {"ref": req.ref, "requester": req.customer.name, "owner": req.owner_name,
            "wished_day": req.wished_day, "orchards": [{"name": o.name, "village": o.village, "variety": o.variety,
                                                        "lat": o.lat, "lon": o.lon, "outline": o.polygon}
                                                       for o in req.orchards]}


@router.post("/consent/{token}")
def consent_answer(token: str, body: OwnerConsentIn, db: Session = Depends(get_db)):
    req = _by_consent(db, token)
    try:
        if body.accept:
            if len(body.name.strip()) < 2:
                raise RequestError("Écrivez votre nom pour donner votre accord.")
            service.give_owner_consent(db, req, body.name)
        else:
            service.refuse_owner_consent(db, req)
    except RequestError as e:
        _fail(e)
    return {"ref": req.ref, "status": req.status.value}

