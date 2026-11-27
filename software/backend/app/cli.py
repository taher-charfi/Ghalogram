"""Command line tools.

    python -m app.cli create-signing-key            # production: create the Ed25519 key once, keep it secret
    python -m app.cli create-admin EMAIL NAME       # asks for the password
    python -m app.cli seed-demo                     # demo coop, customers, orchards, operator and visits
    python -m app.cli seed-coop-demo                # after seed-demo: 18-orchard cooperative, 12 measured
    python -m app.cli orthophoto CODE IMAGE --north N --south S --east E --west W
                                                    # drone orthophoto of an orchard (PNG/JPEG, north up)
"""
from __future__ import annotations

import argparse
import getpass
import sys
from datetime import date

from sqlalchemy import select

from .config import get_settings
from .db import SessionLocal
from .models import Coop, Customer, CustomerKind, Orchard, Report, Role, User, Visit
from .sealing import load_or_create_key
from .security import hash_password

DEMO_PASSWORD = "ghalogram-demo-2026"


def create_signing_key():
    s = get_settings()
    if s.signing_key_path.exists():
        sys.exit(f"A key already exists at {s.signing_key_path}; refusing to overwrite it.")
    load_or_create_key(s.signing_key_path, allow_create=True)
    print(f"Created {s.signing_key_path}. Back it up securely: reports signed with it can only be checked with it.")


def create_admin(email: str, name: str):
    pw = getpass.getpass("Password (10+ characters): ")
    if len(pw) < 10:
        sys.exit("Password too short")
    with SessionLocal() as db:
        db.add(User(email=email.lower(), full_name=name, password_hash=hash_password(pw), role=Role.admin))
        db.commit()
    print(f"Admin {email} created")


def demo_orchard_payload(code: str, name: str, variety: str, rows: int, origin: tuple[float, float]):
    """Orchard layout identical to the mock wand (software/mock/generate_session.py)."""
    import math
    n_a = round(0.4 * rows)
    spans = {"A": (0, n_a), "B": (n_a, 2 * n_a), "C": (2 * n_a, rows)}
    labels = {"A": "Vigorous block", "B": "Standard block", "C": "Young trees (2019)"}
    lat0, lon0 = origin
    to = lambda x, y: (round(lat0 + y / 111_320, 7), round(lon0 + x / (111_320 * math.cos(math.radians(lat0))), 7))
    zone_of = lambda r: next(z for z, (a, b) in spans.items() if a <= r < b)
    # 4 m between trees, 5 m between rows; rows run west-east and are numbered from north to south, i.e. from
    # left to right when walking east (as in app/geo/grid.py and contract §10.1)
    trees = [{"row": r, "idx": i, "zone": zone_of(r), **dict(zip(("lat", "lon"), to(i * 4.0, -r * 5.0)))}
             for r in range(rows) for i in range(20)]
    y_bot = -(rows - 1) * 5 - 3
    return dict(code=code, name=name, variety=variety, species="citrus", trees_declared=rows * 20,
                area_ha=round(rows * 20 * 20 / 10_000 + 0.03, 2), lat=lat0, lon=lon0, tree_positions=trees,
                polygon=[dict(zip(("lat", "lon"), to(x, y))) for x, y in ((-3, y_bot), (80, y_bot), (80, 3), (-3, 3))],
                zones=[{"id": z, "label": labels[z], "rows": [a, b - 1], "trees": (b - a) * 20} for z, (a, b) in spans.items()])


def seed_demo():
    with SessionLocal() as db:
        if db.scalar(select(User).where(User.email == "admin@ghalogram.tn")):
            sys.exit("Demo data already present")
        coop = Coop(name="SMSA El Amal", place="Béni Khalled, Cap Bon", season="2026-27")
        db.add(coop)
        db.flush()
        salah = Customer(kind=CustomerKind.grower, name="Salah B.", phone="", village="Béni Khalled", coop_id=coop.id)
        leila = Customer(kind=CustomerKind.owner, name="Leila M.", village="Menzel Bouzelfa", coop_id=coop.id)
        db.add_all([salah, leila])
        db.flush()
        admin = User(email="admin@ghalogram.tn", full_name="Ghalogram Admin", role=Role.admin,
                     password_hash=hash_password(DEMO_PASSWORD))
        op = User(email="amine@ghalogram.tn", full_name="Amine (operator)", role=Role.operator,
                  password_hash=hash_password(DEMO_PASSWORD))
        mgr = User(email="elamal@example.tn", full_name="SMSA El Amal", role=Role.coop_manager, coop_id=coop.id,
                   password_hash=hash_password(DEMO_PASSWORD))
        db.add_all([admin, op, mgr])
        o1 = Orchard(customer_id=salah.id, village="Béni Khalled",
                     **demo_orchard_payload("ORC-NBL-0412", "Salah's orchard, Beni Khalled", "Maltaise demi-sanguine",
                                            15, (36.6487, 10.5952)))
        o2 = Orchard(customer_id=leila.id, village="Menzel Bouzelfa",
                     **demo_orchard_payload("ORC-NBL-0501", "Leila's orchard, Menzel Bouzelfa", "Thomson navel",
                                            18, (36.681, 10.584)))
        db.add_all([o1, o2])
        db.flush()
        for o, c in ((o1, salah), (o2, leila)):
            db.add(Visit(orchard_id=o.id, ordered_by_id=c.id, operator_id=op.id, scheduled_for=date(2026, 12, 14),
                         price_dt=60 + 15 * max(0, round(o.area_ha) - 1), owner_consent=True))
        db.commit()
        seed_requests_demo(db, op)
    print("Demo data created. Logins (password: %s):" % DEMO_PASSWORD)
    for e in ("admin@ghalogram.tn", "amine@ghalogram.tn", "elamal@example.tn"):
        print("  ", e)


def seed_requests_demo(db, operator: User):
    """Two tours and two web requests, so /bo/requests and /suivi have something to show."""
    from datetime import timedelta

    from .booking import service
    from .models import Tour
    from .schemas import RequestIn

    today = date.today()
    d1 = today + timedelta(days=(5 - today.weekday()) % 7 + 3)        # a weekday about a week ahead
    db.add_all([Tour(day=d1, area="Menzel Bouzelfa", lat=36.681, lon=10.584, radius_km=12, operator_id=operator.id),
                Tour(day=d1 + timedelta(days=2), area="Béni Khalled", lat=36.6487, lon=10.5952, radius_km=10,
                     operator_id=operator.id)])
    db.commit()
    common = {"purpose": "negotiate", "deadline": (d1 + timedelta(days=6)).isoformat(),
              "appointment": {"day": (d1 + timedelta(days=1)).isoformat(), "period": "morning"}}
    service.create_request(db, RequestIn.model_validate({**common,
        "requester": {"name": "Hichem T.", "phone": "22 456 789", "village": "Béni Khalled"},
        "consent": {"accepted": True, "name": "Hichem T."},
        # a real planted block east of Béni Khalled: the satellite row detection finds its grid (~10.9 m x 10.1 m)
        "orchards": [{"name": "Verger du rond-point", "variety": "Maltaise demi-sanguine", "trees": 520,
                      "location": {"lat": 36.6371, "lon": 10.6104},
                      "outline": [{"lat": 36.637639, "lon": 10.608244}, {"lat": 36.638586, "lon": 10.610561},
                                  {"lat": 36.636847, "lon": 10.612643}, {"lat": 36.635642, "lon": 10.610991}],
                      "access_note": "Piste à droite juste avant le rond-point, portail vert"}]}), channel="phone")
    service.create_request(db, RequestIn.model_validate({**common,
        "requester": {"name": "Walid K.", "phone": "98 112 233", "village": "Béni Khalled", "kind": "khaddar",
                      "is_owner": False, "lang": "ar"},
        "owner": {"name": "Mounir S.", "phone": "55 667 788"},
        "orchards": [{"variety": "Thomson navel", "trees": 180, "location": {"lat": 36.652, "lon": 10.601}}]}),
        channel="phone")


def main():
    ap = argparse.ArgumentParser(prog="python -m app.cli")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("create-signing-key")
    a = sub.add_parser("create-admin")
    a.add_argument("email")
    a.add_argument("name")
    sub.add_parser("seed-demo")
    sub.add_parser("seed-coop-demo")
    op = sub.add_parser("orthophoto", help="store a drone orthophoto for an orchard (used by the layout previews)")
    op.add_argument("code")
    op.add_argument("image")
    for k in ("north", "south", "east", "west"):
        op.add_argument(f"--{k}", type=float, required=True, help="bound in decimal degrees")
    args = ap.parse_args()
    if args.cmd == "create-signing-key":
        create_signing_key()
    elif args.cmd == "create-admin":
        create_admin(args.email, args.name)
    elif args.cmd == "seed-demo":
        seed_demo()
    elif args.cmd == "seed-coop-demo":
        seed_coop_demo()
    elif args.cmd == "orthophoto":
        orthophoto(args.code, args.image, args.north, args.south, args.east, args.west)


def orthophoto(code: str, image: str, north: float, south: float, east: float, west: float):
    from pathlib import Path

    from .geo.canopy import OrthophotoError, store_orthophoto
    s = get_settings()
    with SessionLocal() as db:
        o = db.scalar(select(Orchard).where(Orchard.code == code))
        if o is None:
            sys.exit(f"Unknown orchard {code}")
        point = (o.lat, o.lon) if o.lat is not None and o.lon is not None else None
    try:
        meta = store_orthophoto(s.media_dir, code, Path(image).read_bytes(), north, south, east, west,
                                max_mb=s.max_orthophoto_mb, orchard_point=point)
    except (OSError, OrthophotoError) as e:
        sys.exit(str(e))
    print(f"Orthophoto stored for {code}: {meta['width']} x {meta['height']} px, ~{meta['m_per_px']} m/px "
          f"({s.media_dir / 'orthophotos' / meta['file']})")



# member, village, variety, rows (x20 trees), vigour, status, day in December, mock seed
COOP_MEMBERS = [
    ("Salah B.", "Béni Khalled", "Maltaise demi-sanguine", 15, 1.00, "measured", 14, 32),
    ("Leila M.", "Menzel Bouzelfa", "Thomson navel", 18, 0.95, "measured", 2, 201),
    ("Hedi K.", "Béni Khalled", "Maltaise demi-sanguine", 20, 1.10, "measured", 3, 202),
    ("Moncef T.", "Béni Khalled", "Clementine", 12, 0.90, "measured", 3, 203),
    ("Sonia R.", "Menzel Bouzelfa", "Maltaise demi-sanguine", 10, 0.85, "measured", 5, 204),
    ("Karim J.", "Béni Khalled", "Maltaise demi-sanguine", 16, 1.05, "measured", 5, 205),
    ("Faouzi H.", "Bou Argoub", "Thomson navel", 14, 1.00, "measured", 7, 206),
    ("Najet A.", "Menzel Bouzelfa", "Clementine", 15, 1.10, "measured", 8, 207),
    ("Riadh S.", "Béni Khalled", "Maltaise demi-sanguine", 13, 0.80, "measured", 9, 208),
    ("Mabrouk Z.", "Bou Argoub", "Maltaise demi-sanguine", 18, 0.95, "measured", 10, 209),
    ("Amel D.", "Menzel Bouzelfa", "Thomson navel", 11, 1.15, "measured", 11, 210),
    ("Chokri B.", "Béni Khalled", "Clementine", 10, 1.00, "measured", 12, 211),
    ("Hamza L.", "Béni Khalled", "Maltaise demi-sanguine", 17, 1.0, "scheduled", 16, None),
    ("Imen G.", "Béni Khalled", "Maltaise demi-sanguine", 12, 1.0, "scheduled", 16, None),
    ("Lotfi N.", "Menzel Bouzelfa", "Thomson navel", 15, 1.0, "scheduled", 17, None),
    ("Rym C.", "Menzel Bouzelfa", "Clementine", 9, 1.0, "scheduled", 17, None),
    ("Taoufik M.", "Bou Argoub", "Maltaise demi-sanguine", 22, 1.0, "to_schedule", None, None),
    ("Wafa E.", "Bou Argoub", "Thomson navel", 13, 1.0, "to_schedule", None, None),
]
VILLAGE_CENTRES = {"Béni Khalled": (36.6487, 10.5952), "Menzel Bouzelfa": (36.6810, 10.5840), "Bou Argoub": (36.5300, 10.5520)}


def seed_coop_demo():
    """Fill SMSA El Amal with 18 member orchards. Measured ones go through the real pipeline: the mock wand
    produces a session bundle, which is validated, estimated and sealed exactly like an upload from the app."""
    import random
    from .config import BACKEND_DIR
    from .services import ingest_session
    sys.path.insert(0, str(BACKEND_DIR.parent / "mock"))
    import generate_session as mock_wand

    s = get_settings()
    s.report_convergence = False            # faster seeding; the curve is optional
    rng = random.Random(2026)
    with SessionLocal() as db:
        coop = db.scalar(select(Coop).where(Coop.name == "SMSA El Amal"))
        op = db.scalar(select(User).where(User.email == "amine@ghalogram.tn"))
        if coop is None or op is None:
            sys.exit("Run seed-demo first")
        for i, (who, village, variety, rows, vigour, status, day, seed) in enumerate(COOP_MEMBERS):
            existing = db.scalar(select(Customer).where(Customer.name == who, Customer.coop_id == coop.id))
            cust = existing or Customer(kind=CustomerKind.grower, name=who, village=village, coop_id=coop.id)
            db.add(cust)
            db.flush()
            orchard = db.scalar(select(Orchard).where(Orchard.customer_id == cust.id))
            if orchard is None:
                lat0, lon0 = VILLAGE_CENTRES[village]
                origin = (round(lat0 + rng.uniform(-0.022, 0.022), 5), round(lon0 + rng.uniform(-0.028, 0.028), 5))
                orchard = Orchard(customer_id=cust.id, village=village, **demo_orchard_payload(
                    f"ORC-NBL-{600 + i:04d}", f"{who.split()[0]}'s orchard, {village}", variety, rows, origin))
                db.add(orchard)
                db.flush()
            if db.scalar(select(Report.id).where(Report.orchard_id == orchard.id)):
                continue
            visit = db.scalar(select(Visit).where(Visit.orchard_id == orchard.id))
            if visit is None and status != "to_schedule":
                visit = Visit(orchard_id=orchard.id, ordered_by_id=cust.id, operator_id=op.id,
                              scheduled_for=date(2026, 12, day), price_dt=50, grouped=True, owner_consent=True)
                db.add(visit)
            db.commit()
            if status == "measured":
                _, bundle, truth, _ = mock_wand.simulate(
                    seed, orchard_id=orchard.code, name=orchard.name, rows=rows, vigour=vigour, variety=variety,
                    origin=(orchard.lat, orchard.lon), maturity=round(rng.uniform(-0.06, 0.06), 3))
                bundle["visit_id"] = str(visit.id)
                rep = ingest_session(db, bundle, op)
                print(f"  {who:12s} {variety:24s} {rep.kg / 1000:6.1f} t  (true {truth['true_kg'] / 1000:.1f})  {rep.verify_code}")
    print("Cooperative demo ready. Coop manager login: elamal@example.tn")


if __name__ == "__main__":
    main()
