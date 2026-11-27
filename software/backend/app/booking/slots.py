"""Days offered to the grower.

Tour days come first: an operator is already planned in the area (within the tour's radius) and has
room left, so the visit is cheaper. Other working days follow while operators have room. Sundays are
off. Days after the grower's deadline are still shown, flagged.
"""
from __future__ import annotations

import math
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import RequestStatus, Role, ServiceRequest, Tour, User, Visit, VisitStatus


def km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi, dl = p2 - p1, math.radians(lon2 - lon1)
    h = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(h))


def tour_load(db: Session, tour: Tour) -> int:
    return db.scalar(select(func.count()).select_from(ServiceRequest).where(
        ServiceRequest.tour_id == tour.id,
        ServiceRequest.status.in_([RequestStatus.awaiting_consent, RequestStatus.submitted, RequestStatus.scheduled]))) or 0


def tours_near(db: Session, lat: float, lon: float, start: date, end: date) -> list[tuple[Tour, float]]:
    out = []
    for t in db.scalars(select(Tour).where(Tour.day >= start, Tour.day <= end).order_by(Tour.day)).all():
        d = km(lat, lon, t.lat, t.lon)
        if d <= t.radius_km and tour_load(db, t) < t.capacity_visits:
            out.append((t, d))
    return out


def offer_days(db: Session, lat: float, lon: float, deadline: date | None = None, today: date | None = None,
               max_regular: int = 10) -> list[dict]:
    s = get_settings()
    today = today or date.today()
    start, end = today + timedelta(days=s.booking_lead_days), today + timedelta(days=s.booking_horizon_days)
    operators = db.scalar(select(func.count()).select_from(User).where(User.role == Role.operator, User.active.is_(True))) or 0
    per_day = max(1, operators) * s.visits_per_operator_day

    tours = tours_near(db, lat, lon, start, end)
    tour_days = {t.day for t, _ in tours}
    days = [{"day": t.day.isoformat(), "kind": "tour", "tour_id": str(t.id), "area": t.area, "km": round(d, 1),
             "after_deadline": bool(deadline and t.day > deadline)} for t, d in tours]

    busy = dict(db.execute(select(Visit.scheduled_for, func.count()).where(
        Visit.scheduled_for >= start, Visit.scheduled_for <= end,
        Visit.status.in_([VisitStatus.planned, VisitStatus.in_progress])).group_by(Visit.scheduled_for)).all())
    d, regular = start, 0
    while d <= end and regular < max_regular:
        if d.weekday() != 6 and d not in tour_days and busy.get(d, 0) < per_day:
            days.append({"day": d.isoformat(), "kind": "regular", "tour_id": None, "area": None, "km": None,
                         "after_deadline": bool(deadline and d > deadline)})
            regular += 1
        d += timedelta(days=1)
    return sorted(days, key=lambda x: (x["kind"] != "tour", x["day"]))
