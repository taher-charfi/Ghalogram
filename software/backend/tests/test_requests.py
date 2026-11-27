"""Grower requests, from /demande to the operator's verified grid (app/booking, app/geo/layout)."""
from datetime import date, timedelta

from conftest import salah_bundle

OUTLINE = [{"lat": 36.68495, "lon": 10.57825}, {"lat": 36.68495, "lon": 10.57995},
           {"lat": 36.68345, "lon": 10.57995}, {"lat": 36.68345, "lon": 10.57825}]


def a_weekday(days_ahead=5):
    d = date.today() + timedelta(days=days_ahead)
    return d if d.weekday() != 6 else d + timedelta(days=1)


def proof(client, phone="21 333 444"):
    r = client.post("/public/requests/phone/start", json={"phone": phone})
    assert r.status_code == 200, r.text
    assert r.json()["phone"] == "+21621333444" and r.json()["mode"] == "dev"
    r = client.post("/public/requests/phone/verify", json={"phone": phone, "code": r.json()["dev_code"]})
    assert r.status_code == 200, r.text
    return r.json()["phone_proof"]


def request_body(**over):
    body = {
        "requester": {"name": "Nabil R.", "phone": "21 333 444", "village": "Menzel Bouzelfa"},
        "orchards": [{"name": "Verger du puits", "variety": "Maltaise demi-sanguine", "trees": 300,
                      "location": {"lat": 36.6842, "lon": 10.5791}, "outline": OUTLINE,
                      "access_note": "Portail bleu"}],
        "purpose": "negotiate", "deadline": a_weekday(20).isoformat(),
        "appointment": {"day": a_weekday().isoformat(), "period": "morning"},
        "consent": {"accepted": True, "name": "Nabil R."},
    }
    body.update(over)
    return body


def test_quote_gives_price_and_days(client):
    r = client.post("/public/requests/quote", json={"orchards": request_body()["orchards"]})
    assert r.status_code == 200, r.text
    q = r.json()
    assert 2.4 < q["orchards"][0]["area_ha"] < 2.7 and q["orchards"][0]["area_from"] == "outline"
    assert q["total_regular_dt"] == 90 and q["total_tour_dt"] == 75     # 2.5 ha: 60 + 2 x 15
    kinds = {d["kind"] for d in q["days"]}
    assert "tour" in kinds and "regular" in kinds                      # demo tour in Menzel Bouzelfa
    assert q["days"][0]["kind"] == "tour"


def test_phone_code_is_needed_and_single_use(client):
    r = client.post("/public/requests", json=request_body())
    assert r.status_code == 422 and "numéro" in r.json()["detail"]
    p = proof(client)
    assert client.post("/public/requests", json=request_body(phone_proof=p)).status_code == 201
    assert client.post("/public/requests", json=request_body(phone_proof=p)).status_code == 422


def test_wrong_code_is_refused(client):
    client.post("/public/requests/phone/start", json={"phone": "21 333 444"})
    r = client.post("/public/requests/phone/verify", json={"phone": "21 333 444", "code": "000000x"})
    assert r.status_code == 422


def test_full_path_owner_request_to_verified_grid(client, admin, operator):
    # 1. the grower sends the request
    r = client.post("/public/requests", json=request_body(phone_proof=proof(client)))
    assert r.status_code == 201, r.text
    created = r.json()
    assert created["status"] == "submitted" and created["ref"].startswith("GH-D-")
    track = created["track_url"].split("/")[-1]

    t = client.get(f"/public/requests/track/{track}").json()
    assert t["steps"][0]["done"] and t["steps"][1]["done"] and not t["steps"][2]["done"]
    assert t["orchards"][0]["layout_status"] == "declared" and t["can_change"]

    # 2. the back-office sees it and schedules it
    rows = client.get("/admin/requests", headers=admin).json()
    row = next(x for x in rows if x["ref"] == created["ref"])
    assert row["phone_verified"]
    ops = [u for u in client.get("/admin/users", headers=admin).json() if u["role"] == "operator"]
    day = a_weekday(6)
    r = client.post(f"/admin/requests/{row['id']}/schedule", headers=admin,
                    json={"day": day.isoformat(), "operator_id": ops[0]["id"], "period": "morning"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "scheduled" and r.json()["visits"][0]["price_dt"] == 90

    msgs = client.get("/admin/messages", headers=admin).json()
    kinds = [m["kind"] for m in msgs if m["ref"] == created["ref"]]
    assert "received" in kinds and "scheduled" in kinds
    assert all(m["whatsapp"].startswith("https://wa.me/216") for m in msgs if m["ref"] == created["ref"])

    # 3. the operator sees the visit with the contact, opens the plan
    visits = client.get("/operator/visits", headers=operator).json()
    v = next(x for x in visits if x["request_id"] == row["id"])
    assert v["contact"]["phone"] == "+21621333444" and v["contact"]["access_note"] == "Portail bleu"
    code = v["orchard"]["code"]
    plan = client.get(f"/operator/orchards/{code}/plan", headers=operator).json()
    assert plan["layout_status"] == "declared" and len(plan["polygon"]) == 4

    # 4. on site: row hint, preview, save
    hint = client.post(f"/operator/orchards/{code}/row-hint", headers=operator, json={"outline": OUTLINE}).json()
    assert hint["source"] == "outline" and 0 <= hint["bearing_deg"] < 180
    layout = {"outline": OUTLINE, "rows": {"bearing_deg": hint["bearing_deg"], "row_spacing_m": 6, "tree_spacing_m": 4}}
    pv = client.post(f"/operator/orchards/{code}/layout/preview", headers=operator, json=layout).json()
    assert pv["grid_count"] > 100 and pv["zones"]
    layout["removed"] = [pv["tree_positions"][0]["id"]]
    layout["confirmed_trees"] = pv["grid_count"] - 1
    r = client.put(f"/operator/orchards/{code}/layout", headers=operator, json=layout)
    assert r.status_code == 200, r.text
    saved = r.json()
    assert saved["layout_status"] == "verified" and saved["layout_revision"] == 2
    assert len(saved["tree_positions"]) == pv["grid_count"] - 1 and saved["trees_declared"] == pv["grid_count"] - 1

    # 5. the grower can no longer cancel once the visit has started
    assert client.post(f"/operator/visits/{v['id']}/start", headers=operator).status_code == 200
    assert client.post(f"/public/requests/track/{track}/cancel").status_code == 409


def test_absentee_owner_must_agree_first(client, admin):
    body = request_body(phone_proof=proof(client), consent=None)
    body["requester"].update({"is_owner": False, "kind": "khaddar", "lang": "ar"})
    assert client.post("/public/requests", json=body).status_code == 422          # owner missing
    body["phone_proof"] = proof(client)
    body["owner"] = {"name": "Mounir S.", "phone": "55 667 788"}
    r = client.post("/public/requests", json=body)
    assert r.status_code == 201 and r.json()["status"] == "awaiting_consent"
    ref = r.json()["ref"]

    row = next(x for x in client.get("/admin/requests", headers=admin).json() if x["ref"] == ref)
    ops = [u for u in client.get("/admin/users", headers=admin).json() if u["role"] == "operator"]
    r = client.post(f"/admin/requests/{row['id']}/schedule", headers=admin,
                    json={"day": a_weekday(6).isoformat(), "operator_id": ops[0]["id"]})
    assert r.status_code == 409                                                   # no consent yet

    msg = next(m for m in client.get("/admin/messages", headers=admin).json()
               if m["ref"] == ref and m["kind"] == "consent_needed")
    assert msg["to"] == "+21655667788" and "غالوغرام" in msg["body"]
    token = msg["body"].split("/accord/")[1].split()[0]
    assert client.get(f"/public/requests/consent/{token}").json()["owner"] == "Mounir S."
    r = client.post(f"/public/requests/consent/{token}", json={"accept": True, "name": "Mounir S."})
    assert r.status_code == 200 and r.json()["status"] == "submitted"
    assert client.get(f"/public/requests/consent/{token}").status_code == 404     # link used


def test_grower_moves_then_cancels(client):
    r = client.post("/public/requests", json=request_body(phone_proof=proof(client)))
    track = r.json()["track_url"].split("/")[-1]
    days = client.get(f"/public/requests/track/{track}/days").json()
    new = next(d for d in days if d["kind"] == "regular")
    r = client.post(f"/public/requests/track/{track}/move", json={"day": new["day"], "period": "afternoon"})
    assert r.status_code == 200 and r.json()["wished"]["period"] == "afternoon"
    r = client.post(f"/public/requests/track/{track}/cancel")
    assert r.status_code == 200 and r.json()["status"] == "cancelled" and not r.json()["can_change"]


def test_layout_is_refused_for_bad_outline_and_other_operators(client, operator):
    code = "ORC-NBL-0412"
    bow = [OUTLINE[0], OUTLINE[2], OUTLINE[1], OUTLINE[3]]
    r = client.post(f"/operator/orchards/{code}/layout/preview", headers=operator,
                    json={"outline": bow, "rows": {"bearing_deg": 90, "row_spacing_m": 6, "tree_spacing_m": 4}})
    assert r.status_code == 422 and "croisent" in r.json()["detail"]
    assert client.post("/operator/orchards/ORC-NOPE/layout/preview", headers=operator,
                       json={"outline": OUTLINE, "rows": {"bearing_deg": 90, "row_spacing_m": 6,
                                                          "tree_spacing_m": 4}}).status_code == 404


def test_report_closes_the_request(client, admin, operator):
    """A demo visit linked to a request: when the session is sealed the request is done and the grower told."""
    from app.db import SessionLocal
    from app.models import Orchard, RequestStatus, ServiceRequest, Visit
    from sqlalchemy import select

    with SessionLocal() as db:
        req = db.scalars(select(ServiceRequest)).first()
        o = db.scalar(select(Orchard).where(Orchard.code == "ORC-NBL-0412"))
        visit = db.scalar(select(Visit).where(Visit.orchard_id == o.id))
        req.orchards = [o]
        for v in req.visits:
            v.request_id = None
        visit.request_id = req.id
        req.status = RequestStatus.scheduled
        db.commit()
        ref = req.ref
    bundle, _ = salah_bundle()
    assert client.post("/sessions", headers=operator, json=bundle).status_code == 201
    row = next(x for x in client.get("/admin/requests", headers=admin).json() if x["ref"] == ref)
    assert row["status"] == "done"
    assert any(m["kind"] == "report_ready" and m["ref"] == ref for m in client.get("/admin/messages", headers=admin).json())
