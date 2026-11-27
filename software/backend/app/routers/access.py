"""Who may read what."""
from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from ..models import Customer, Orchard, Report, Role, User, WandSession


def can_read_report(db: Session, user: User, report: Report) -> bool:
    if user.role == Role.admin:
        return True
    if user.role == Role.operator:
        ws = db.get(WandSession, report.session_id)
        return ws is not None and ws.operator_id == user.id
    orchard = db.get(Orchard, report.orchard_id)
    if user.role == Role.coop_manager:
        owner = db.get(Customer, orchard.customer_id)
        return user.coop_id is not None and owner is not None and owner.coop_id == user.coop_id
    return False


def ensure_report_access(db: Session, user: User, report: Report | None) -> Report:
    # same answer for "missing" and "not yours", so report codes cannot be probed
    if report is None or not can_read_report(db, user, report):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Report not found")
    return report
