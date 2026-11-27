"""Back-office: coops, customers, users, orchards, visits, accuracy. Admins only."""
from __future__ import annotations

import statistics
import uuid
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import (Coop, Customer, GroundTruth, Orchard, OutboxMessage, Report, RequestStatus, Role, ServiceRequest, User, Visit,
                      VisitStatus, WandSession)
from ..schemas import (CoopIn, CoopOut, CustomerIn, CustomerOut, CustomerPatch, OrchardIn, OrchardOut, UserIn, UserOut, UserPatch,
                       VisitIn, VisitOut, VisitPatch)
from ..security import hash_password, require

router = APIRouter(prefix="/admin", tags=["back-office"], dependencies=[Depends(require(Role.admin))])


def _save(db: Session, obj):
    db.add(obj)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "This already exists or refers to something missing")
    db.refresh(obj)
    return obj


@router.post("/coops", response_model=CoopOut, status_code=201)
def create_coop(body: CoopIn, db: Session = Depends(get_db)):
    return _save(db, Coop(**body.model_dump()))


@router.get("/coops", response_model=list[CoopOut])
def list_coops(db: Session = Depends(get_db)):
    return db.scalars(select(Coop).order_by(Coop.name)).all()


@router.post("/customers", response_model=CustomerOut, status_code=201)
def create_customer(body: CustomerIn, db: Session = Depends(get_db)):
    return _save(db, Customer(**body.model_dump()))


@router.get("/customers", response_model=list[CustomerOut])
def list_customers(db: Session = Depends(get_db)):
    return db.scalars(select(Customer).order_by(Customer.name)).all()


@router.patch("/customers/{customer_id}", response_model=CustomerOut)
def update_customer(customer_id: uuid.UUID, body: CustomerPatch, db: Session = Depends(get_db)):
    c = db.get(Customer, customer_id)
    if c is None:
        raise HTTPException(404, "Customer not found")
    for k, val in body.model_dump(exclude_unset=True).items():
        if k == "name" and val is None:
            continue
        setattr(c, k, val)
    return _save(db, c)


@router.post("/users", response_model=UserOut, status_code=201)
def create_user(body: UserIn, db: Session = Depends(get_db)):
    if body.role == Role.coop_manager and body.coop_id is None:
        raise HTTPException(422, "A coop manager login needs coop_id")
    data = body.model_dump(exclude={"password"})
    data["email"] = data["email"].lower()
    return _save(db, User(**data, password_hash=hash_password(body.password)))


@router.get("/users", response_model=list[UserOut])
def list_users(db: Session = Depends(get_db)):
    return db.scalars(select(User).order_by(User.full_name)).all()


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(user_id: uuid.UUID, body: UserPatch, admin: User = Depends(require(Role.admin)),
                db: Session = Depends(get_db)):
    u = db.get(User, user_id)
    if u is None:
        raise HTTPException(404, "User not found")
    if u.id == admin.id and body.active is False:
        raise HTTPException(409, "You cannot deactivate your own login")
    for k, val in body.model_dump(exclude_unset=True).items():
        setattr(u, k, val)
    return _save(db, u)


@router.post("/orchards", response_model=OrchardOut, status_code=201)
def create_orchard(body: OrchardIn, db: Session = Depends(get_db)):
    data = body.model_dump()
    if not data.get("code"):
        n = db.query(Orchard).count() + 1
        while db.scalar(select(Orchard.id).where(Orchard.code == f"ORC-{n:04d}")):
            n += 1
        data["code"] = f"ORC-{n:04d}"
    if not data.get("zones"):     # one zone until the satellite plan splits the orchard
        data["zones"] = [{"id": "A", "label": "Whole orchard", "rows": [0, 0], "trees": data["trees_declared"]}]
    return _save(db, Orchard(**data))


@router.get("/orchards", response_model=list[OrchardOut])
def list_orchards(db: Session = Depends(get_db)):
    return db.scalars(select(Orchard).order_by(Orchard.code)).all()


@router.post("/visits", response_model=VisitOut, status_code=201)
def create_visit(body: VisitIn, db: Session = Depends(get_db)):
    if body.operator_id:
        op = db.get(User, body.operator_id)
        if op is None or op.role != Role.operator:
            raise HTTPException(422, "operator_id is not an operator")
    return _save(db, Visit(**body.model_dump()))


@router.get("/visits", response_model=list[VisitOut])
def list_visits(db: Session = Depends(get_db)):
    return db.scalars(select(Visit).order_by(Visit.scheduled_for)).all()


@router.patch("/visits/{visit_id}", response_model=VisitOut)
def update_visit(visit_id: uuid.UUID, body: VisitPatch, db: Session = Depends(get_db)):
    v = db.get(Visit, visit_id)
    if v is None:
        raise HTTPException(404, "Visit not found")
    for k, val in body.model_dump(exclude_unset=True).items():
        setattr(v, k, val)
    return _save(db, v)


@router.post("/reports/{report_code}/revoke", status_code=204)
def revoke_report(report_code: str, db: Session = Depends(get_db)):
    r = db.scalar(select(Report).where(Report.report_code == report_code))
    if r is None:
        raise HTTPException(404, "Report not found")
    r.revoked = True
    db.commit()


@router.get("/accuracy")
def accuracy(db: Session = Depends(get_db)):
    """How our figures compare with weighed harvests: the KPI that proves the measurement."""
    items = _accuracy_items(db)
    errs = [i["error_pct"] for i in items]
    return {
        "n": len(items),
        "mean_error_pct": round(statistics.mean(errs), 1) if errs else None,
        "mean_abs_error_pct": round(statistics.mean(abs(e) for e in errs), 1) if errs else None,
        "inside_range_share": round(sum(i["inside_range"] for i in items) / len(items), 3) if items else None,
        "items": items,
    }


def _accuracy_items(db: Session):
    rows = db.execute(select(Report, GroundTruth).join(GroundTruth, GroundTruth.report_id == Report.id)).all()
    return [{"report_code": r.report_code, "kg": r.kg, "kg_low": r.kg_low, "kg_high": r.kg_high,
             "harvested_kg": gt.harvested_kg, "error_pct": round(100 * (r.kg - gt.harvested_kg) / gt.harvested_kg, 1),
             "inside_range": r.kg_low <= gt.harvested_kg <= r.kg_high} for r, gt in rows]


@router.get("/reports")
def list_reports_admin(db: Session = Depends(get_db)):
    """Every report with what the back-office needs to act on it."""
    rows = db.execute(
        select(Report, Orchard, Customer, WandSession, User, GroundTruth)
        .join(Orchard, Orchard.id == Report.orchard_id).join(Customer, Customer.id == Orchard.customer_id)
        .join(WandSession, WandSession.id == Report.session_id).join(User, User.id == WandSession.operator_id)
        .outerjoin(GroundTruth, GroundTruth.report_id == Report.id).order_by(Report.issued_at.desc())).all()
    return [{"report_code": r.report_code, "issued_at": r.issued_at, "orchard_code": o.code, "orchard_name": o.name,
             "variety": o.variety, "customer": c.name, "operator": u.full_name, "kg": r.kg, "kg_low": r.kg_low,
             "kg_high": r.kg_high, "grade": r.grade, "verify_code": r.verify_code, "share_token": r.share_token,
             "revoked": r.revoked,
             "ground_truth": None if gt is None else {"harvested_kg": gt.harvested_kg, "harvest_date": gt.harvest_date,
                                                       "error_pct": round(100 * (r.kg - gt.harvested_kg) / gt.harvested_kg, 1)}}
            for r, o, c, ws, u, gt in rows]


@router.get("/overview")
def overview(db: Session = Depends(get_db)):
    today = date.today()
    open_visits = db.scalars(select(Visit).where(Visit.status.in_([VisitStatus.planned, VisitStatus.in_progress]))
                             .order_by(Visit.scheduled_for)).all()
    reports = db.scalars(select(Report).where(Report.revoked.is_(False))).all()
    acc = _accuracy_items(db)
    errs = [i["error_pct"] for i in acc]
    users = {u.id: u for u in db.scalars(select(User)).all()}
    return {
        "customers": db.query(Customer).count(),
        "orchards": db.query(Orchard).count(),
        "coops": db.query(Coop).count(),
        "operators": sum(1 for u in users.values() if u.role == Role.operator and u.active),
        "reports": len(reports),
        "tonnes_measured": round(sum(r.kg for r in reports) / 1000, 1),
        "grades": {g: sum(1 for r in reports if r.grade == g) for g in ("A", "B", "C")},
        "visits_open": len(open_visits),
        "visits_this_week": sum(1 for v in open_visits if today <= v.scheduled_for <= today + timedelta(days=7)),
        "visits_unassigned": sum(1 for v in open_visits if v.operator_id is None),
        "visits_without_consent": sum(1 for v in open_visits if not v.owner_consent),
        "requests_to_plan": db.query(ServiceRequest).filter(ServiceRequest.status == RequestStatus.submitted).count(),
        "messages_pending": db.query(OutboxMessage).filter(OutboxMessage.sent_at.is_(None)).count(),
        "accuracy": {"n": len(acc), "mean_abs_error_pct": round(statistics.mean(abs(e) for e in errs), 1) if errs else None,
                     "inside_range_share": round(sum(i["inside_range"] for i in acc) / len(acc), 3) if acc else None},
        "upcoming": [{"id": str(v.id), "date": v.scheduled_for, "orchard": v.orchard.name, "village": v.orchard.village,
                      "operator": users[v.operator_id].full_name if v.operator_id in users else None,
                      "consent": v.owner_consent} for v in open_visits[:6]],
    }
