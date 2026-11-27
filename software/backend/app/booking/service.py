"""Life of a grower's request. Every state change is done here, so the routers stay thin."""
from __future__ import annotations

import secrets
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..geo.plane import OutlineError, check_outline, ring_to_json
from ..models import (Consent, Customer, CustomerKind, LayoutStatus, Orchard, OrchardLayout, Report, RequestStatus,
                      Role, ServiceRequest, Tour, User, Visit, VisitStatus)
from . import messages, phone as phones, pricing, slots

OPEN = (RequestStatus.awaiting_consent, RequestStatus.submitted, RequestStatus.scheduled)
_REF_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"   # no 0/O, 1/I/L: read over the phone


class RequestError(ValueError):
    """Refused; the message is shown to the grower or the team (French)."""

    def __init__(self, message: str, status_code: int = 422):
        super().__init__(message)
        self.status_code = status_code


# ---------------------------------------------------------------- orchards declared by the grower
def declared_area(o) -> tuple[float | None, object | None]:
    """(area in ha, checked outline) when the grower drew the outline; (None, None) otherwise."""
    if not o.outline:
        return None, None
    try:
        out = check_outline([{"lat": p.lat, "lon": p.lon} for p in o.outline])
    except OutlineError as e:
        raise RequestError(f"Contour du verger « {o.name or o.variety} » : {e}")
    return round(out.area_ha, 2), out


def quote(db: Session, orchards: list, lat: float, lon: float, deadline: date | None) -> dict:
    items = []
    for o in orchards:
        area, _ = declared_area(o)
        a = pricing.area_guess(area, o.trees)
        items.append({"area_ha": round(a, 2), "area_from": "outline" if area else "trees",
                      "price_regular_dt": pricing.price_dt(a), "price_tour_dt": pricing.price_dt(a, tour=True),
                      "duration_min": pricing.duration_min(a)})
    return {
        "orchards": items,
        "total_regular_dt": sum(i["price_regular_dt"] for i in items),
        "total_tour_dt": sum(i["price_tour_dt"] for i in items),
        "duration_min": sum(i["duration_min"] for i in items),
        "days": slots.offer_days(db, lat, lon, deadline),
    }


def next_orchard_code(db: Session) -> str:
    n = db.query(Orchard).count() + 1
    while db.scalar(select(Orchard.id).where(Orchard.code == f"ORC-{n:04d}")):
        n += 1
    return f"ORC-{n:04d}"


def _new_ref(db: Session) -> str:
    while True:
        ref = "GH-D-" + "".join(secrets.choice(_REF_ALPHABET) for _ in range(4))
        if not db.scalar(select(ServiceRequest.id).where(ServiceRequest.ref == ref)):
            return ref


def _customer(db: Session, r, phone: str) -> Customer:
    c = db.scalar(select(Customer).where(Customer.phone == phone))
    if c is None:
        c = Customer(kind=CustomerKind(r.kind), name=r.name.strip(), phone=phone, village=r.village.strip(), lang=r.lang)
        db.add(c)
        db.flush()
    else:
        c.lang = r.lang
        if r.village and not c.village:
            c.village = r.village.strip()
    return c


def _check_appointment(db: Session, ap, lat: float, lon: float, team: bool) -> Tour | None:
    s = get_settings()
    today = date.today()
    if ap.tour_id:
        tour = db.get(Tour, ap.tour_id)
        if tour is None or tour.day != ap.day:
            raise RequestError("Cette tournée n'existe plus : choisissez un autre jour.")
        if not team and all(t.id != tour.id for t, _ in slots.tours_near(db, lat, lon, tour.day, tour.day)):
            raise RequestError("Cette tournée est complète ou trop loin de votre verger : choisissez un autre jour.")
        return tour
    if ap.day < today + timedelta(days=0 if team else s.booking_lead_days):
        raise RequestError("Ce jour est trop proche : choisissez un jour plus tard.")
    if not team and (ap.day > today + timedelta(days=s.booking_horizon_days) or ap.day.weekday() == 6):
        raise RequestError("Ce jour n'est pas proposé : choisissez un jour dans la liste.")
    return None


def create_request(db: Session, body, *, channel: str = "web") -> ServiceRequest:
    """`body` is schemas.RequestIn. channel 'phone' / 'coop' = entered by the team (no phone code)."""
    team = channel != "web"
    r = body.requester
    try:
        phone = phones.normalize(r.phone)
    except phones.PhoneError as e:
        raise RequestError(str(e))
    verified = False
    if not team and phones.mode() != "off":
        if not phones.consume_proof(db, phone, body.phone_proof):
            raise RequestError("Vérifiez d'abord votre numéro de téléphone avec le code reçu.")
        verified = True

    first = body.orchards[0]
    tour = _check_appointment(db, body.appointment, first.location.lat, first.location.lon, team)
    if not r.is_owner and (body.owner is None or not body.owner.name.strip() or not body.owner.phone.strip()):
        raise RequestError("Indiquez le nom et le téléphone du propriétaire : son accord est nécessaire.")
    if r.is_owner and not (body.consent and body.consent.accepted):
        raise RequestError("Votre accord est nécessaire pour que l'opérateur entre dans le verger.")
    owner_phone = ""
    if not r.is_owner:
        try:
            owner_phone = phones.normalize(body.owner.phone)
        except phones.PhoneError as e:
            raise RequestError(f"Téléphone du propriétaire : {e}")

    cust = _customer(db, r, phone)
    if verified:
        from ..models import now
        cust.phone_verified_at = now()

    orchards, total, minutes = [], 0.0, 0
    for o in body.orchards:
        area, outline = declared_area(o)
        a = pricing.area_guess(area, o.trees)
        total += pricing.price_dt(a, tour=tour is not None)
        minutes += pricing.duration_min(a)
        trees = o.trees or max(1, round(a * pricing.TREES_PER_HA_GUESS))     # unknown: rough guess, checked on site
        orch = Orchard(code=next_orchard_code(db), customer_id=cust.id, name=(o.name or f"Verger de {cust.name}").strip(),
                       village=(o.village or r.village).strip(), species=o.species, variety=o.variety, trees_declared=trees,
                       area_ha=area, lat=o.location.lat, lon=o.location.lon,
                       zones=[{"id": "A", "label": "Verger entier", "rows": [0, 0], "trees": trees}],
                       declared={"trees": o.trees, "rows": o.rows, "age": o.age, "ripeness": o.ripeness},
                       access_note=o.access_note.strip(),
                       access_point={"lat": o.access_point.lat, "lon": o.access_point.lon} if o.access_point else None,
                       layout_status=LayoutStatus.declared if outline else LayoutStatus.none)
        if outline:
            orch.polygon = ring_to_json(outline.outer, outline.plane)
            orch.layout = {"outline": orch.polygon, "holes": [], "area_ha": area, "method": "grower_web"}
            orch.layout_revision = 1
        db.add(orch)
        db.flush()
        if outline:
            db.add(OrchardLayout(orchard_id=orch.id, revision=1, status=LayoutStatus.declared, document=orch.layout))
        orchards.append(orch)

    req = ServiceRequest(ref=_new_ref(db), track_token=secrets.token_urlsafe(24), customer_id=cust.id, channel=channel,
                         purpose=body.purpose, deadline=body.deadline, harvest_month=body.harvest_month,
                         wished_day=body.appointment.day, wished_period=body.appointment.period,
                         tour_id=tour.id if tour else None, someone_present=body.someone_present,
                         notes=body.notes.strip(), price_estimate_dt=total, duration_min=minutes,
                         owner_name=body.owner.name.strip() if body.owner else "", owner_phone=owner_phone,
                         team_note="" if verified or team else "Numéro non vérifié : rappeler avant de planifier.")
    req.orchards = orchards
    db.add(req)
    db.flush()

    names = ", ".join(o.name for o in orchards)
    if r.is_owner:
        req.status = RequestStatus.submitted
        db.add(Consent(request_id=req.id, given_by=(body.consent.name or r.name).strip(), phone=phone,
                       method="phone_call" if team else "web_form"))
    else:
        req.status = RequestStatus.awaiting_consent
        req.consent_token = secrets.token_urlsafe(24)
        messages.queue(db, req, "consent_needed", owner_phone, r.lang, requester=cust.name, orchards=names,
                       consent=messages.consent_url(req))
    messages.queue(db, req, "received", phone, r.lang, ref=req.ref, track=messages.track_url(req))
    db.commit()
    db.refresh(req)
    return req


# ---------------------------------------------------------------- owner's consent
def give_owner_consent(db: Session, req: ServiceRequest, name: str, method: str = "owner_link") -> ServiceRequest:
    if req.status != RequestStatus.awaiting_consent:
        raise RequestError("Cette demande n'attend plus d'accord.", 409)
    db.add(Consent(request_id=req.id, given_by=name.strip(), phone=req.owner_phone, method=method))
    req.status = RequestStatus.submitted
    req.consent_token = None
    messages.queue(db, req, "consent_given", req.customer.phone, req.customer.lang, ref=req.ref, track=messages.track_url(req))
    db.commit()
    return req


def refuse_owner_consent(db: Session, req: ServiceRequest) -> ServiceRequest:
    if req.status != RequestStatus.awaiting_consent:
        raise RequestError("Cette demande n'attend plus d'accord.", 409)
    req.status = RequestStatus.cancelled
    req.consent_token = None
    req.team_note = (req.team_note + "\nLe propriétaire a refusé.").strip()
    messages.queue(db, req, "cancelled", req.customer.phone, req.customer.lang, ref=req.ref)
    db.commit()
    return req


# ---------------------------------------------------------------- team: plan, reject
def schedule(db: Session, req: ServiceRequest, *, day: date, operator: User, period: str = "any",
             prices: dict | None = None) -> ServiceRequest:
    if req.status not in (RequestStatus.submitted, RequestStatus.scheduled):
        raise RequestError("Seule une demande reçue (avec l'accord du propriétaire) peut être planifiée.", 409)
    if not req.consents:
        raise RequestError("L'accord du propriétaire n'est pas enregistré.", 409)
    if operator.role != Role.operator or not operator.active:
        raise RequestError("Choisissez un opérateur actif.")
    prices = prices or {}
    tour = req.tour if req.tour and req.tour.day == day else None
    existing = {v.orchard_id: v for v in req.visits if v.status in (VisitStatus.planned, VisitStatus.in_progress)}
    for o in req.orchards:
        a = pricing.area_guess(o.area_ha, o.trees_declared)
        price = float(prices.get(str(o.id), pricing.price_dt(a, tour=tour is not None)))
        v = existing.get(o.id)
        if v is None:
            v = Visit(orchard_id=o.id, ordered_by_id=req.customer_id, request_id=req.id, owner_consent=True)
            db.add(v)
        v.scheduled_for, v.operator_id, v.period, v.price_dt, v.grouped = day, operator.id, period, price, tour is not None
    req.status = RequestStatus.scheduled
    db.flush()
    db.refresh(req)
    total = sum(v.price_dt for v in req.visits if v.status == VisitStatus.planned)
    lang = req.customer.lang
    messages.queue(db, req, "scheduled", req.customer.phone, lang, day=messages.say_day(day, lang),
                   period=messages.period(period, lang), operator=operator.full_name.split(" ")[0],
                   price=f"{total:g}", track=messages.track_url(req))
    db.commit()
    return req


def reject(db: Session, req: ServiceRequest, reason: str) -> ServiceRequest:
    if req.status not in OPEN:
        raise RequestError("Cette demande est déjà fermée.", 409)
    _cancel_visits(req)
    req.status = RequestStatus.rejected
    req.team_note = (req.team_note + f"\nRefusée : {reason}").strip()
    messages.queue(db, req, "rejected", req.customer.phone, req.customer.lang, ref=req.ref, reason=reason)
    db.commit()
    return req


# ---------------------------------------------------------------- grower: cancel, move
def _locked(req: ServiceRequest) -> bool:
    return any(v.status in (VisitStatus.in_progress, VisitStatus.done) for v in req.visits)


def _cancel_visits(req: ServiceRequest):
    for v in req.visits:
        if v.status == VisitStatus.planned:
            v.status = VisitStatus.cancelled


def cancel_by_grower(db: Session, req: ServiceRequest) -> ServiceRequest:
    if req.status not in OPEN or _locked(req):
        raise RequestError("Cette demande ne peut plus être annulée.", 409)
    _cancel_visits(req)
    req.status = RequestStatus.cancelled
    messages.queue(db, req, "cancelled", req.customer.phone, req.customer.lang, ref=req.ref)
    db.commit()
    return req


def move_by_grower(db: Session, req: ServiceRequest, appointment) -> ServiceRequest:
    """A new wished day: planned visits are cancelled and the request goes back to the team."""
    if req.status not in OPEN or _locked(req):
        raise RequestError("Ce rendez-vous ne peut plus être déplacé.", 409)
    o = req.orchards[0]
    tour = _check_appointment(db, appointment, o.lat, o.lon, team=False)
    _cancel_visits(req)
    req.wished_day, req.wished_period, req.tour_id = appointment.day, appointment.period, tour.id if tour else None
    if req.status == RequestStatus.scheduled:
        req.status = RequestStatus.submitted
    db.commit()
    return req


# ---------------------------------------------------------------- after the measurement
def on_visit_done(db: Session, visit: Visit, report: Report) -> None:
    """Called when a session is sealed: tell the grower, close the request when every orchard is done."""
    req = visit.request
    if req is None:
        return
    link = f"{messages.base_url()}/r/{report.share_token}"
    messages.queue(db, req, "report_ready", req.customer.phone, req.customer.lang, orchard=visit.orchard.name, link=link)
    live = [v for v in req.visits if v.status != VisitStatus.cancelled]
    if live and all(v.status == VisitStatus.done for v in live):
        req.status = RequestStatus.done


# ---------------------------------------------------------------- what the grower sees on /suivi
def public_view(db: Session, req: ServiceRequest) -> dict:
    visits = [v for v in req.visits if v.status != VisitStatus.cancelled]
    planned = next((v for v in visits if v.status in (VisitStatus.planned, VisitStatus.in_progress)), None)
    op = db.get(User, planned.operator_id) if planned and planned.operator_id else None
    reports = []
    for v in visits:
        if v.status == VisitStatus.done:
            r = db.scalars(select(Report).where(Report.orchard_id == v.orchard_id, Report.revoked.is_(False))
                           .order_by(Report.issued_at.desc())).first()
            if r:
                reports.append({"orchard": v.orchard.name, "share_url": f"/r/{r.share_token}", "kg": r.kg,
                                "kg_low": r.kg_low, "kg_high": r.kg_high})
    consent = req.consents[0] if req.consents else None
    steps = [
        {"key": "received", "done": True, "at": req.created_at},
        {"key": "consent", "done": consent is not None, "at": consent.given_at if consent else None},
        {"key": "scheduled", "done": req.status in (RequestStatus.scheduled, RequestStatus.done), "at": None},
        {"key": "measured", "done": any(v.status == VisitStatus.done for v in visits), "at": None},
        {"key": "report", "done": req.status == RequestStatus.done, "at": None},
    ]
    return {
        "ref": req.ref, "status": req.status.value, "created_at": req.created_at,
        "requester": req.customer.name, "purpose": req.purpose, "deadline": req.deadline,
        "wished": {"day": req.wished_day, "period": req.wished_period, "tour_area": req.tour.area if req.tour else None},
        "appointment": None if planned is None else {"day": planned.scheduled_for, "period": planned.period,
                                                     "operator": op.full_name.split(" ")[0] if op else None},
        "price_estimate_dt": req.price_estimate_dt, "duration_min": req.duration_min,
        "owner_pending": req.owner_name if req.status == RequestStatus.awaiting_consent else None,
        "orchards": [{"code": o.code, "name": o.name, "variety": o.variety, "trees": o.trees_declared, "area_ha": o.area_ha,
                      "lat": o.lat, "lon": o.lon, "outline": o.polygon, "layout_status": o.layout_status.value}
                     for o in req.orchards],
        "steps": steps, "reports": reports,
        "can_change": req.status in OPEN and not _locked(req),
    }
