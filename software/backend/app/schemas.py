from __future__ import annotations

import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from typing import Literal

from .models import CustomerKind, LayoutStatus, RequestStatus, Role, VisitStatus


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: Role


class UserIn(BaseModel):
    email: EmailStr
    full_name: str
    password: str = Field(min_length=10)
    role: Role
    coop_id: uuid.UUID | None = None


class UserOut(ORM):
    id: uuid.UUID
    email: str
    full_name: str
    role: Role
    coop_id: uuid.UUID | None
    active: bool = True


class UserPatch(BaseModel):
    active: bool | None = None
    full_name: str | None = None


class CoopIn(BaseModel):
    name: str
    place: str = ""
    season: str = ""
    reports_included: int = 50
    contract_price_dt: float = 2500


class CoopOut(ORM, CoopIn):
    id: uuid.UUID


class CustomerIn(BaseModel):
    kind: CustomerKind
    name: str
    phone: str = ""
    village: str = ""
    coop_id: uuid.UUID | None = None


class CustomerOut(ORM, CustomerIn):
    id: uuid.UUID


class CustomerPatch(BaseModel):
    """Profile update from the back-office; only the fields sent change (coop_id: null removes the coop)."""
    kind: CustomerKind | None = None
    name: str | None = Field(default=None, min_length=1)
    phone: str | None = None
    village: str | None = None
    coop_id: uuid.UUID | None = None


class OrchardIn(BaseModel):
    code: str | None = None          # generated when missing (ORC-0001…)
    customer_id: uuid.UUID
    name: str
    village: str = ""
    species: str = "citrus"
    variety: str
    trees_declared: int = Field(gt=0)
    area_ha: float | None = None
    lat: float | None = None
    lon: float | None = None
    polygon: list | None = None
    zones: list | None = None
    tree_positions: list | None = None


class OrchardOut(ORM):
    id: uuid.UUID
    code: str
    customer_id: uuid.UUID
    name: str
    village: str
    species: str
    variety: str
    trees_declared: int
    area_ha: float | None
    lat: float | None
    lon: float | None
    layout_status: LayoutStatus = LayoutStatus.none


class OrchardPlan(OrchardOut):
    """Everything the operator app needs to plan the route offline."""
    polygon: list | None
    zones: list | None
    tree_positions: list | None
    layout: dict | None = None
    layout_status: LayoutStatus = LayoutStatus.none
    layout_revision: int = 0
    declared: dict | None = None
    access_note: str = ""
    access_point: dict | None = None


class VisitIn(BaseModel):
    orchard_id: uuid.UUID
    ordered_by_id: uuid.UUID
    operator_id: uuid.UUID | None = None
    scheduled_for: date
    price_dt: float = 0
    grouped: bool = False
    owner_consent: bool = False
    notes: str = ""


class VisitPatch(BaseModel):
    operator_id: uuid.UUID | None = None
    scheduled_for: date | None = None
    status: VisitStatus | None = None
    owner_consent: bool | None = None
    notes: str | None = None


class VisitOut(ORM):
    id: uuid.UUID
    orchard_id: uuid.UUID
    operator_id: uuid.UUID | None
    ordered_by_id: uuid.UUID
    scheduled_for: date
    status: VisitStatus
    price_dt: float
    grouped: bool
    owner_consent: bool
    notes: str
    period: str = "any"
    request_id: uuid.UUID | None = None
    contact: dict | None = None
    orchard: OrchardOut


class ReportSummary(ORM):
    id: uuid.UUID
    report_code: str
    orchard_id: uuid.UUID
    issued_at: datetime
    kg: float
    kg_low: float
    kg_high: float
    grade: str
    verify_code: str
    revoked: bool


class ReportCreated(ReportSummary):
    share_token: str
    share_url: str


class GroundTruthIn(BaseModel):
    harvested_kg: float = Field(gt=0)
    harvest_date: date
    method: str = ""
    sale_price_dt_kg: float | None = None


class VerifyCheckIn(BaseModel):
    """Either the exact canonical text, or the report JSON as received (the `seal` block is ignored)."""
    canonical: str | None = None
    report: dict | None = None


# ================================================================ grower requests (/demande) — app/booking
Period = Literal["morning", "afternoon", "any"]


class Point(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


class RequesterIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    phone: str = Field(min_length=8, max_length=40)
    village: str = ""
    kind: CustomerKind = CustomerKind.grower
    is_owner: bool = True
    lang: Literal["fr", "ar"] = "fr"


class OwnerIn(BaseModel):
    name: str = ""
    phone: str = ""


class OrchardDeclIn(BaseModel):
    """One orchard as the grower describes it. Only the location is required; the outline is optional."""
    name: str = ""
    village: str = ""
    location: Point
    outline: list[Point] | None = None
    species: str = "citrus"
    variety: str = Field(min_length=2, max_length=80)
    trees: int | None = Field(default=None, gt=0, le=50_000)
    rows: int | None = Field(default=None, gt=0, le=2_000)
    age: Literal["young", "adult", "old", "mixed", ""] = ""
    ripeness: Literal["green", "turning", "ripe", ""] = ""
    access_note: str = Field(default="", max_length=500)
    access_point: Point | None = None


class AppointmentIn(BaseModel):
    day: date
    period: Period = "any"
    tour_id: uuid.UUID | None = None


class ConsentIn(BaseModel):
    accepted: bool = False
    name: str = ""


class RequestIn(BaseModel):
    requester: RequesterIn
    owner: OwnerIn | None = None
    orchards: list[OrchardDeclIn] = Field(min_length=1, max_length=5)
    purpose: Literal["sell", "negotiate", "plan", "coop", "other"] = "sell"
    deadline: date | None = None
    harvest_month: str = Field(default="", max_length=7)
    appointment: AppointmentIn
    someone_present: bool = True
    notes: str = Field(default="", max_length=1000)
    consent: ConsentIn | None = None
    phone_proof: str | None = None


class QuoteIn(BaseModel):
    orchards: list[OrchardDeclIn] = Field(min_length=1, max_length=5)
    deadline: date | None = None


class PhoneStartIn(BaseModel):
    phone: str


class PhoneVerifyIn(BaseModel):
    phone: str
    code: str


class RequestCreated(BaseModel):
    ref: str
    status: RequestStatus
    track_url: str
    price_estimate_dt: float


class OwnerConsentIn(BaseModel):
    accept: bool
    name: str = ""


class ScheduleIn(BaseModel):
    day: date
    operator_id: uuid.UUID
    period: Period = "any"
    prices: dict[str, float] | None = None       # orchard id -> price, to override the tariff


class RejectIn(BaseModel):
    reason: str = Field(min_length=3, max_length=300)


class TeamConsentIn(BaseModel):
    given_by: str = Field(min_length=2)
    method: Literal["phone_call", "on_site"] = "phone_call"


class TourIn(BaseModel):
    day: date
    area: str
    lat: float
    lon: float
    radius_km: float = 12
    operator_id: uuid.UUID | None = None
    capacity_visits: int = Field(default=5, gt=0, le=20)


class TourOut(ORM, TourIn):
    id: uuid.UUID


# ================================================================ orchard layout (operator, on site) — app/geo
class RowsIn(BaseModel):
    bearing_deg: float = Field(ge=0, lt=360)
    row_spacing_m: float
    tree_spacing_m: float
    offset_along_m: float = 0
    offset_across_m: float = 0
    margin_factor: float = 0.5


class LayoutIn(BaseModel):
    outline: list[Point] = Field(min_length=3)
    holes: list[list[Point]] = []
    rows: RowsIn
    removed: list[str] = []                      # grid points with no tree ("R3-T7")
    confirmed_trees: int | None = Field(default=None, gt=0)
    method: str = "operator_on_site"


class OutlineIn(BaseModel):
    outline: list[Point] = Field(min_length=3)
