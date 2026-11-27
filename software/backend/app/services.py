"""Business operations used by the API: process an uploaded session into a sealed report, add up a cooperative."""
from __future__ import annotations

import random
import secrets
import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import get_settings
from .contract import validate_bundle
from .estimation.engine import EstimationError, build_report_content
from .models import Orchard, Report, SessionStatus, User, Visit, VisitStatus, WandSession
from .photos import check_photo_refs, link_photos
from .sealing import canonical_json, seal, sha256_hex


class SessionRejected(Exception):
    def __init__(self, errors: list[str], status_code: int = 422):
        super().__init__("; ".join(errors))
        self.errors = errors
        self.status_code = status_code


def _parse_dt(value) -> datetime | None:
    try:
        return datetime.fromisoformat(value) if value else None
    except (TypeError, ValueError):
        return None


def ingest_session(db: Session, bundle: dict, operator: User) -> Report:
    """Validate, store, estimate and seal. Idempotent: uploading the same session twice returns the same report."""
    errors = validate_bundle(bundle)
    if errors:
        raise SessionRejected(errors)
    try:
        session_id = uuid.UUID(bundle["session_id"])
    except ValueError:
        raise SessionRejected(["session_id is not a UUID"])
    bundle_sha = sha256_hex(canonical_json(bundle))

    existing = db.get(WandSession, session_id)
    if existing is not None:
        report = db.scalar(select(Report).where(Report.session_id == session_id))
        if report is not None:      # sealed: the same bundle gets the same report, anything else is refused
            if existing.bundle_sha256 != bundle_sha:
                raise SessionRejected(["this session was already uploaded with different content"], 409)
            return report
        if existing.operator_id != operator.id:
            raise SessionRejected(["this session belongs to another operator"], 403)
        if existing.bundle_sha256 == bundle_sha:     # same refused bundle: same answer
            raise SessionRejected([existing.error or "session was rejected"])
        # the operator completed a refused session (more trees, more stops): process it again
        db.delete(existing)
        db.flush()

    photo_errors = check_photo_refs(db, bundle, operator)
    if photo_errors:
        raise SessionRejected(photo_errors)

    orchard = db.scalar(select(Orchard).where(Orchard.code == bundle["orchard"]["id"]))
    if orchard is None:
        raise SessionRejected([f"unknown orchard {bundle['orchard']['id']!r}"], 404)
    if orchard.variety != bundle["orchard"].get("variety"):
        raise SessionRejected([f"orchard variety is {orchard.variety!r}, the session says "
                               f"{bundle['orchard'].get('variety')!r}"])

    visit = None
    if bundle.get("visit_id"):
        visit = db.get(Visit, uuid.UUID(bundle["visit_id"]))
        if visit is None or visit.orchard_id != orchard.id:
            raise SessionRejected(["visit_id does not match this orchard"])
    else:   # the operator's open visit for this orchard
        visit = db.scalar(select(Visit).where(Visit.orchard_id == orchard.id, Visit.operator_id == operator.id,
                                              Visit.status.in_([VisitStatus.planned, VisitStatus.in_progress]))
                          .order_by(Visit.scheduled_for))
    if visit is None:
        raise SessionRejected(["no planned visit for this orchard is assigned to you"], 403)
    if visit.operator_id not in (None, operator.id):
        raise SessionRejected(["this visit is assigned to another operator"], 403)
    if not visit.owner_consent:
        raise SessionRejected(["the owner's consent is not recorded for this visit"], 403)

    wand = bundle.get("wand") or {}
    ws = WandSession(id=session_id, visit_id=visit.id, orchard_id=orchard.id, operator_id=operator.id,
                     wand_serial=wand.get("serial", ""), firmware=wand.get("firmware", ""),
                     started_at=_parse_dt(bundle.get("started_at")), ended_at=_parse_dt(bundle.get("ended_at")),
                     bundle=bundle, bundle_sha256=bundle_sha)
    db.add(ws)

    s = get_settings()
    try:
        est = build_report_content(bundle, n_boot=s.bootstrap_draws, convergence=s.report_convergence)
    except EstimationError as e:
        ws.status, ws.error = SessionStatus.rejected, str(e)
        db.commit()
        raise SessionRejected([str(e)])

    report_code = f"RPT-{str(session_id)[:8].upper()}"
    body = {**est.body, "report_id": report_code, "bundle_sha256": bundle_sha,
            "operator": operator.full_name, "orchard_owner_ref": str(orchard.customer_id)}
    sl = seal(body)
    report = Report(report_code=report_code, session_id=session_id, orchard_id=orchard.id,
                    owner_id=visit.ordered_by_id, canonical=sl.canonical, sha256=sl.sha256, signature=sl.signature,
                    key_id=sl.key_id, verify_code=sl.verify_code, share_token=secrets.token_urlsafe(24),
                    kg=body["estimate"]["kg"], kg_low=body["estimate"]["kg_low"], kg_high=body["estimate"]["kg_high"],
                    grade=body["quality"]["grade"], boot_draws=[round(x, 1) for x in est.boot_draws[:1000]])
    db.add(report)
    db.flush()
    link_photos(db, bundle, report.id)
    ws.status = SessionStatus.processed
    visit.status = VisitStatus.done
    from .booking.service import on_visit_done     # tell the grower, close the request
    on_visit_done(db, visit, report)
    db.commit()
    return report


def latest_reports_by_orchard(db: Session, orchard_ids: list[uuid.UUID]) -> dict[uuid.UUID, Report]:
    out: dict[uuid.UUID, Report] = {}
    rows = db.scalars(select(Report).where(Report.orchard_id.in_(orchard_ids), Report.revoked.is_(False))
                      .order_by(Report.issued_at)).all()
    for r in rows:
        out[r.orchard_id] = r
    return out


def quantiles(xs: list[float]) -> dict:
    s = sorted(xs)
    q = lambda p: round(s[min(len(s) - 1, int(p * len(s)))])
    return {"p05": q(0.05), "p10": q(0.10), "p50": q(0.50), "p90": q(0.90), "p95": q(0.95)}


def _summary(draw_lists: list[list[float]], point: float, n_rows: int, n_measured: int) -> dict:
    if not draw_lists:
        return {"kg": 0, "orchards": n_rows, "measured": 0, "draws": []}
    n = len(draw_lists[0])
    totals = [round(sum(d[i] for d in draw_lists), -1) for i in range(n)]   # same list for quantiles and checks
    q = quantiles(totals)
    return {"kg": round(point), **q, "safe_to_commit_kg": q["p10"], "orchards": n_rows, "measured": n_measured,
            "draws": totals}


def coop_volume(orchards: list[Orchard], reports: dict[uuid.UUID, Report], include_pending: bool,
                n: int = 1000, seed: int = 2026) -> dict:
    """Add up member orchards. Measured orchards: one bootstrap draw each per simulated outcome (independent
    measurements). Orchards not measured: kg/tree of a measured orchard of the same variety, picked at random
    for each outcome, times declared trees. Shared calibration error is not modelled yet (see README).
    Also returns the same summary for each variety (`by_variety`)."""
    rng = random.Random(seed)
    measured = [o for o in orchards if o.id in reports]
    pending = [o for o in orchards if o.id not in reports] if include_pending else []
    rows, skipped, per = [], [], []      # per: (variety, draws, point, is_measured)
    for o in measured:
        r = reports[o.id]
        d = r.boot_draws
        per.append((o.variety, [d[i % len(d)] for i in range(n)], r.kg, True))
        rows.append({"orchard_id": str(o.id), "code": o.code, "variety": o.variety, "trees": o.trees_declared,
                     "status": "measured", "kg": r.kg, "kg_low": r.kg_low, "kg_high": r.kg_high,
                     "grade": r.grade, "verify_code": r.verify_code})
    for o in pending:
        peers = [m for m in measured if m.variety == o.variety]
        if not peers:
            skipped.append(o.code)
            continue
        draws = []
        for i in range(n):
            m = rng.choice(peers)
            d = reports[m.id].boot_draws
            draws.append(d[i % len(d)] / m.trees_declared * o.trees_declared)
        q = quantiles(draws)
        per.append((o.variety, draws, q["p50"], False))
        rows.append({"orchard_id": str(o.id), "code": o.code, "variety": o.variety, "trees": o.trees_declared,
                     "status": "projected", "kg": q["p50"], "kg_low": q["p05"], "kg_high": q["p95"]})
    out = _summary([d for _, d, _, _ in per], sum(p for *_, p, _ in per), len(rows), len(measured))
    out["by_variety"] = {}
    for var in sorted({v for v, *_ in per}):
        sel = [x for x in per if x[0] == var]
        out["by_variety"][var] = _summary([d for _, d, _, _ in sel], sum(x[2] for x in sel), len(sel),
                                          sum(1 for x in sel if x[3]))
    out.update({"rows": rows, "not_projected": skipped})
    return out


def probability_at_least(draws: list[float], kg: float) -> float:
    return sum(1 for d in draws if d >= kg) / len(draws) if draws else 0.0
