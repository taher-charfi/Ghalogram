"""Database models.

Who is who:
- Coop: an SMSA that buys a season contract for its members.
- Customer: whoever orders and owns reports (grower, absentee owner, khaddar, or a coop).
- User: a login. Role says what it can do; operators measure, customers read their reports,
  coop managers read their coop's volume, admins run everything.
- Orchard -> Visit (a planned measurement) -> WandSession (the uploaded bundle) -> Report (sealed).
- GroundTruth: the weighed harvest after the sale, to track accuracy and recalibrate.

Requests and orchard layout (docs/demande-et-verger/README.md):
- ServiceRequest: a grower's request on the web page /demande (orchards, purpose, deadline, wished
  appointment, estimated price). The back-office turns it into one Visit per orchard.
- Consent: the owner's agreement to enter the orchard, with who gave it, when and how.
- Tour: a day an operator spends in one area; requests nearby are offered that day at the tour price.
- OutboxMessage: SMS/WhatsApp messages to send to the grower (sent by hand from the back-office for now).
- PhoneCode: one-time codes that check a phone number.
- OrchardLayout: each version of an orchard's outline and tree grid, as verified by the operator on site.
"""
from __future__ import annotations

import enum
import uuid
from datetime import date, datetime, timezone

from sqlalchemy import (Boolean, Date, DateTime, Enum, Float, ForeignKey, Integer, String, Text, UniqueConstraint,
                        Uuid)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base, JSONType


def now() -> datetime:
    return datetime.now(timezone.utc)


def enum_col(e: type[enum.Enum]):
    return Enum(e, native_enum=False, length=20, validate_strings=True,
                values_callable=lambda x: [m.value for m in x])


class Role(str, enum.Enum):
    """Who can log in. Customers (growers, owners, khaddars) have no login: they are profiles and
    receive their reports by share link."""
    admin = "admin"
    operator = "operator"
    coop_manager = "coop_manager"


class CustomerKind(str, enum.Enum):
    grower = "grower"
    owner = "owner"          # absentee owner
    khaddar = "khaddar"
    coop = "coop"


class VisitStatus(str, enum.Enum):
    planned = "planned"
    in_progress = "in_progress"
    done = "done"
    cancelled = "cancelled"


class LayoutStatus(str, enum.Enum):
    none = "none"              # no outline yet
    declared = "declared"      # drawn by the grower on the web page, not checked on site
    verified = "verified"      # outline and tree grid checked by an operator in the orchard


class RequestStatus(str, enum.Enum):
    awaiting_consent = "awaiting_consent"   # sent by someone who is not the owner: waiting for the owner
    submitted = "submitted"                 # waiting for the Ghalogram team
    scheduled = "scheduled"                 # visit(s) planned: date and operator set
    done = "done"                           # every visit done, reports sent
    cancelled = "cancelled"                 # cancelled by the grower
    rejected = "rejected"                   # refused by the team (out of area, wrong crop...)


class SessionStatus(str, enum.Enum):
    received = "received"
    processed = "processed"
    rejected = "rejected"


class Coop(Base):
    __tablename__ = "coops"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(160))
    place: Mapped[str] = mapped_column(String(160), default="")
    season: Mapped[str] = mapped_column(String(20), default="")
    reports_included: Mapped[int] = mapped_column(Integer, default=50)
    contract_price_dt: Mapped[float] = mapped_column(Float, default=2500)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Customer(Base):
    __tablename__ = "customers"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    kind: Mapped[CustomerKind] = mapped_column(enum_col(CustomerKind))
    name: Mapped[str] = mapped_column(String(160))
    phone: Mapped[str] = mapped_column(String(40), default="")
    village: Mapped[str] = mapped_column(String(120), default="")
    coop_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("coops.id"), nullable=True)
    lang: Mapped[str] = mapped_column(String(2), default="fr")                       # fr | ar, for messages
    phone_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

    coop: Mapped[Coop | None] = relationship()


class User(Base):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(200), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(160))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[Role] = mapped_column(enum_col(Role))
    coop_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("coops.id"), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Orchard(Base):
    __tablename__ = "orchards"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(40), unique=True, index=True)   # e.g. ORC-NBL-0412
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("customers.id"))
    name: Mapped[str] = mapped_column(String(200))
    village: Mapped[str] = mapped_column(String(120), default="")
    species: Mapped[str] = mapped_column(String(40))
    variety: Mapped[str] = mapped_column(String(80))
    trees_declared: Mapped[int] = mapped_column(Integer)
    area_ha: Mapped[float | None] = mapped_column(Float, nullable=True)
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    polygon: Mapped[list | None] = mapped_column(JSONType, nullable=True)
    zones: Mapped[list | None] = mapped_column(JSONType, nullable=True)
    tree_positions: Mapped[list | None] = mapped_column(JSONType, nullable=True)
    # what the grower told us on /demande: {"rows", "age", "ripeness"}
    declared: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    access_note: Mapped[str] = mapped_column(Text, default="")                       # "blue gate after the mosque"
    access_point: Mapped[dict | None] = mapped_column(JSONType, nullable=True)       # {"lat", "lon"} of the entrance
    # outline + row parameters + removed points + counts of the current grid (geo.grid.layout_document)
    layout: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    layout_status: Mapped[LayoutStatus] = mapped_column(enum_col(LayoutStatus), default=LayoutStatus.none)
    layout_revision: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

    customer: Mapped[Customer] = relationship()


class Visit(Base):
    __tablename__ = "visits"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    orchard_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("orchards.id"), index=True)
    operator_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    ordered_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("customers.id"))
    scheduled_for: Mapped[date] = mapped_column(Date, index=True)
    status: Mapped[VisitStatus] = mapped_column(enum_col(VisitStatus), default=VisitStatus.planned)
    price_dt: Mapped[float] = mapped_column(Float, default=0)
    grouped: Mapped[bool] = mapped_column(Boolean, default=False)
    owner_consent: Mapped[bool] = mapped_column(Boolean, default=False)   # never enter without it
    notes: Mapped[str] = mapped_column(Text, default="")
    request_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("service_requests.id"), nullable=True, index=True)
    period: Mapped[str] = mapped_column(String(12), default="any")        # morning | afternoon | any
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

    orchard: Mapped[Orchard] = relationship()
    request: Mapped["ServiceRequest | None"] = relationship(back_populates="visits")

    @property
    def contact(self) -> dict | None:
        """Who to call and how to get in, for the operator (from the request, else from the customer)."""
        req, o = self.request, self.orchard
        if req is None:
            c = o.customer if o else None
            return None if c is None else {"name": c.name, "phone": c.phone, "owner": None, "someone_present": True,
                                           "access_note": o.access_note, "notes": ""}
        return {"name": req.customer.name, "phone": req.customer.phone, "owner": req.owner_name or None,
                "someone_present": req.someone_present, "access_note": o.access_note if o else "", "notes": req.notes,
                "ref": req.ref}


class WandSession(Base):
    __tablename__ = "wand_sessions"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)   # session_id made by the phone
    visit_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("visits.id"), nullable=True)
    orchard_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("orchards.id"), index=True)
    operator_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    wand_serial: Mapped[str] = mapped_column(String(40), default="")
    firmware: Mapped[str] = mapped_column(String(40), default="")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    bundle: Mapped[dict] = mapped_column(JSONType)
    bundle_sha256: Mapped[str] = mapped_column(String(64))
    status: Mapped[SessionStatus] = mapped_column(enum_col(SessionStatus), default=SessionStatus.received)
    error: Mapped[str] = mapped_column(Text, default="")
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Report(Base):
    __tablename__ = "reports"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    report_code: Mapped[str] = mapped_column(String(40), unique=True)
    session_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("wand_sessions.id"), unique=True)
    orchard_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("orchards.id"), index=True)
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("customers.id"), index=True)   # who ordered it
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    # the exact signed bytes (canonical JSON) — the source of truth for verification
    canonical: Mapped[str] = mapped_column(Text)
    sha256: Mapped[str] = mapped_column(String(64), unique=True)
    signature: Mapped[str] = mapped_column(String(128))
    key_id: Mapped[str] = mapped_column(String(40))
    verify_code: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    share_token: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    # denormalised for lists and dashboards
    kg: Mapped[float] = mapped_column(Float)
    kg_low: Mapped[float] = mapped_column(Float)
    kg_high: Mapped[float] = mapped_column(Float)
    grade: Mapped[str] = mapped_column(String(2))
    boot_draws: Mapped[list] = mapped_column(JSONType)   # not sealed: used to add up orchards
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)

    orchard: Mapped[Orchard] = relationship()


class TreePhoto(Base):
    """A photo taken in the field (one per tree, or one per drawn part), with its analysis.
    Files live in MEDIA_DIR as <id>.jpg (original) and <id>.ann.jpg (detections drawn)."""
    __tablename__ = "tree_photos"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    session_id: Mapped[str] = mapped_column(String(40), index=True)     # session the phone is recording
    operator_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    kind: Mapped[str] = mapped_column(String(10))                        # tree | sweep
    sha256: Mapped[str] = mapped_column(String(64))                      # of the stored original JPEG
    annotated_sha256: Mapped[str] = mapped_column(String(64))
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    model: Mapped[str] = mapped_column(String(40))
    analysis: Mapped[dict] = mapped_column(JSONType)
    report_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("reports.id"), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class GroundTruth(Base):
    __tablename__ = "ground_truths"
    __table_args__ = (UniqueConstraint("report_id"),)
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    report_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("reports.id"))
    harvested_kg: Mapped[float] = mapped_column(Float)
    harvest_date: Mapped[date] = mapped_column(Date)
    method: Mapped[str] = mapped_column(String(80), default="")      # e.g. "weighbridge", "crates x avg"
    sale_price_dt_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


# ================================================================ requests and orchard layout
class OrchardLayout(Base):
    """One version of an orchard's outline and tree grid."""
    __tablename__ = "orchard_layouts"
    __table_args__ = (UniqueConstraint("orchard_id", "revision"),)
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    orchard_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("orchards.id"), index=True)
    revision: Mapped[int] = mapped_column(Integer)
    status: Mapped[LayoutStatus] = mapped_column(enum_col(LayoutStatus))
    document: Mapped[dict] = mapped_column(JSONType)                     # geo.grid.layout_document
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Tour(Base):
    """A day an operator spends in one area. Requests within `radius_km` are offered that day, cheaper."""
    __tablename__ = "tours"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    day: Mapped[date] = mapped_column(Date, index=True)
    area: Mapped[str] = mapped_column(String(120))                       # "Menzel Bouzelfa"
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    radius_km: Mapped[float] = mapped_column(Float, default=12)
    operator_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    capacity_visits: Mapped[int] = mapped_column(Integer, default=5)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ServiceRequest(Base):
    __tablename__ = "service_requests"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    ref: Mapped[str] = mapped_column(String(16), unique=True, index=True)      # GH-D-7K3P, read on the phone
    track_token: Mapped[str] = mapped_column(String(64), unique=True, index=True)  # the grower's private link
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("customers.id"), index=True)
    status: Mapped[RequestStatus] = mapped_column(enum_col(RequestStatus), default=RequestStatus.submitted)
    channel: Mapped[str] = mapped_column(String(12), default="web")      # web | phone | coop
    purpose: Mapped[str] = mapped_column(String(20), default="sell")     # sell | negotiate | plan | coop | other
    deadline: Mapped[date | None] = mapped_column(Date, nullable=True)   # "I negotiate on the 15th"
    harvest_month: Mapped[str] = mapped_column(String(7), default="")   # 2027-01
    wished_day: Mapped[date | None] = mapped_column(Date, nullable=True)
    wished_period: Mapped[str] = mapped_column(String(12), default="any")
    tour_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("tours.id"), nullable=True)
    someone_present: Mapped[bool] = mapped_column(Boolean, default=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    price_estimate_dt: Mapped[float] = mapped_column(Float, default=0)
    duration_min: Mapped[int] = mapped_column(Integer, default=0)
    owner_name: Mapped[str] = mapped_column(String(160), default="")    # when the requester is not the owner
    owner_phone: Mapped[str] = mapped_column(String(40), default="")
    consent_token: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    team_note: Mapped[str] = mapped_column(Text, default="")             # back-office only
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)

    customer: Mapped[Customer] = relationship()
    tour: Mapped[Tour | None] = relationship()
    orchards: Mapped[list[Orchard]] = relationship(secondary="request_orchards", order_by="Orchard.code")
    visits: Mapped[list[Visit]] = relationship(back_populates="request", order_by="Visit.scheduled_for")
    consents: Mapped[list["Consent"]] = relationship(back_populates="request", order_by="Consent.given_at")


class RequestOrchard(Base):
    __tablename__ = "request_orchards"
    request_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("service_requests.id"), primary_key=True)
    orchard_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("orchards.id"), primary_key=True)


class Consent(Base):
    """The owner's agreement to measure the orchard. A visit cannot start without one."""
    __tablename__ = "consents"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    request_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("service_requests.id"), index=True)
    given_by: Mapped[str] = mapped_column(String(160))
    phone: Mapped[str] = mapped_column(String(40), default="")
    method: Mapped[str] = mapped_column(String(20))           # web_form | owner_link | phone_call | on_site
    text_version: Mapped[str] = mapped_column(String(20), default="v1")   # wording the owner agreed to
    given_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

    request: Mapped[ServiceRequest] = relationship(back_populates="consents")


class OutboxMessage(Base):
    """A message for the grower. Sent by hand (WhatsApp link) from the back-office until an SMS gateway is chosen."""
    __tablename__ = "outbox_messages"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    request_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("service_requests.id"), nullable=True, index=True)
    to_phone: Mapped[str] = mapped_column(String(40))
    kind: Mapped[str] = mapped_column(String(30))             # received | consent_needed | scheduled | cancelled | ...
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PhoneCode(Base):
    """A 6-digit code sent to a phone; once typed back, `verified_token` proves the number in the request."""
    __tablename__ = "phone_codes"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    phone: Mapped[str] = mapped_column(String(40), index=True)
    code_hash: Mapped[str] = mapped_column(String(128))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    verified_token: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True)
    used: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
