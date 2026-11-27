"""Cooperative dashboard data."""
from __future__ import annotations

import json
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Coop, Customer, Orchard, Report, Role, User, Visit, VisitStatus
from ..security import current_user
from ..services import coop_volume, latest_reports_by_orchard, probability_at_least

router = APIRouter(prefix="/coops", tags=["cooperatives"])


@router.get("/mine")
def my_coop(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """The cooperative of the logged-in coop manager."""
    if user.role != Role.coop_manager or user.coop_id is None:
        raise HTTPException(404, "No cooperative attached to this login")
    c = db.get(Coop, user.coop_id)
    return {"id": str(c.id), "name": c.name, "place": c.place, "season": c.season}


def _coop_for(user: User, coop_id: uuid.UUID, db: Session) -> Coop:
    coop = db.get(Coop, coop_id)
    allowed = user.role == Role.admin or (user.role == Role.coop_manager and user.coop_id == coop_id)
    if coop is None or not allowed:
        raise HTTPException(404, "Cooperative not found")
    return coop


def _volume(db: Session, coop_id: uuid.UUID, include_pending: bool, variety: str | None):
    q = select(Orchard).join(Customer, Customer.id == Orchard.customer_id).where(Customer.coop_id == coop_id)
    if variety:
        q = q.where(Orchard.variety == variety)
    orchards = db.scalars(q.order_by(Orchard.code)).all()
    reports = latest_reports_by_orchard(db, [o.id for o in orchards])
    return coop_volume(orchards, reports, include_pending)


@router.get("/{coop_id}/volume")
def volume(coop_id: uuid.UUID, include_pending: bool = False, variety: str | None = None,
           with_draws: bool = Query(False, description="Return the 1,000 simulated totals (for charts)"),
           user: User = Depends(current_user), db: Session = Depends(get_db)):
    coop = _coop_for(user, coop_id, db)
    v = _volume(db, coop_id, include_pending, variety)
    if not with_draws:
        v.pop("draws", None)
    return {"coop": {"id": str(coop.id), "name": coop.name, "season": coop.season,
                     "reports_included": coop.reports_included}, **v,
            "note": "Orchards are treated as independent; shared calibration uncertainty is not yet included."}


@router.get("/{coop_id}/commitment")
def commitment(coop_id: uuid.UUID, kg: float, include_pending: bool = False, variety: str | None = None,
               price_dt_kg: float | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Chance that the member orchards hold at least `kg` — what a forward contract can safely promise."""
    _coop_for(user, coop_id, db)
    v = _volume(db, coop_id, include_pending, variety)
    if not v["draws"]:
        raise HTTPException(409, "No measured orchard yet")
    p = probability_at_least(v["draws"], kg)
    out = {"kg": kg, "probability": round(p, 3),
           "level": "safe" if p >= 0.9 else "some_risk" if p >= 0.7 else "likely_short",
           "safe_to_commit_kg": v["safe_to_commit_kg"]}
    if price_dt_kg is not None:
        out["contract_value_dt"] = round(kg * price_dt_kg)
    return out


@router.get("/{coop_id}/dashboard")
def dashboard(coop_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Everything the cooperative page needs in one call: totals (measured only, and with a projection for
    orchards not measured yet), per variety, with the simulated outcomes for the commitment planner;
    each member orchard with its latest report; upcoming measurement visits; season contract usage."""
    coop = _coop_for(user, coop_id, db)
    pairs = db.execute(select(Orchard, Customer).join(Customer, Customer.id == Orchard.customer_id)
                       .where(Customer.coop_id == coop_id).order_by(Orchard.code)).all()
    orchards = [o for o, _ in pairs]
    reports = latest_reports_by_orchard(db, [o.id for o in orchards])
    measured_only = coop_volume(orchards, reports, include_pending=False)
    projected = coop_volume(orchards, reports, include_pending=True)
    proj_rows = {r["orchard_id"]: r for r in projected["rows"]}

    visits = db.scalars(select(Visit).where(Visit.orchard_id.in_([o.id for o in orchards]),
                                            Visit.status.in_([VisitStatus.planned, VisitStatus.in_progress]))
                        .order_by(Visit.scheduled_for)).all()
    next_visit = {}
    for v in visits:
        next_visit.setdefault(v.orchard_id, v)

    members = []
    for o, cust in pairs:
        r = reports.get(o.id)
        row = {"orchard_id": str(o.id), "code": o.code, "name": o.name, "member": cust.name, "village": o.village or cust.village,
               "variety": o.variety, "trees": o.trees_declared, "area_ha": o.area_ha, "lat": o.lat, "lon": o.lon}
        if r is not None:
            body = json.loads(r.canonical)
            row.update(status="measured", kg=r.kg, kg_low=r.kg_low, kg_high=r.kg_high, grade=r.grade,
                       report_code=r.report_code, verify_code=r.verify_code, share_token=r.share_token,
                       measured_at=r.issued_at.isoformat(),
                       ripe=body.get("fruit_state", {}).get("ripeness", {}).get("ripe"))
        else:
            pr = proj_rows.get(str(o.id))
            v = next_visit.get(o.id)
            row.update(status="scheduled" if v else "to_schedule",
                       visit_date=v.scheduled_for.isoformat() if v else None,
                       kg=pr["kg"] if pr else None, kg_low=pr["kg_low"] if pr else None, kg_high=pr["kg_high"] if pr else None)
        members.append(row)

    by_day: dict[tuple, list] = {}
    for v in visits:
        o = next(o for o in orchards if o.id == v.orchard_id)
        cust = next(c for oo, c in pairs if oo.id == o.id)
        by_day.setdefault((v.scheduled_for.isoformat(), o.village), []).append(
            {"member": cust.name, "orchard": o.name, "trees": o.trees_declared, "price_dt": v.price_dt, "grouped": v.grouped})
    upcoming = [{"date": d, "village": vil, "orchards": items, "grouped": len(items) > 1}
                for (d, vil), items in sorted(by_day.items())]

    used = db.query(Report).join(Orchard, Orchard.id == Report.orchard_id).join(Customer, Customer.id == Orchard.customer_id)         .filter(Customer.coop_id == coop_id, Report.revoked.is_(False)).count()
    for summary in (measured_only, projected):
        summary.pop("rows", None)
    return {
        "coop": {"id": str(coop.id), "name": coop.name, "place": coop.place, "season": coop.season},
        "contract": {"reports_included": coop.reports_included, "price_dt": coop.contract_price_dt,
                     "used": used, "scheduled": len(visits)},
        "measured": measured_only, "projected": projected,
        "members": members, "upcoming_visits": upcoming,
        "note": "Orchards are treated as independent; shared calibration uncertainty is not yet included.",
    }
