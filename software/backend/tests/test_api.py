import base64
import copy

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from conftest import leila_bundle, login, salah_bundle


def upload(client, headers, bundle):
    return client.post("/sessions", json=bundle, headers=headers)


def test_login_and_me(client, operator):
    r = client.get("/auth/me", headers=operator)
    assert r.json()["role"] == "operator"
    assert client.post("/auth/token", data={"username": "amine@ghalogram.tn", "password": "wrong"}).status_code == 401
    assert client.get("/auth/me").status_code == 401


def test_operator_sees_assigned_visits_and_plan(client, operator):
    visits = client.get("/operator/visits", headers=operator).json()
    assert {v["orchard"]["code"] for v in visits} == {"ORC-NBL-0412", "ORC-NBL-0501"}
    plan = client.get("/operator/orchards/ORC-NBL-0412/plan", headers=operator).json()
    assert [z["id"] for z in plan["zones"]] == ["A", "B", "C"]
    started = client.post(f"/operator/visits/{visits[0]['id']}/start", headers=operator)
    assert started.json()["status"] == "in_progress"


def test_session_becomes_sealed_report(client, operator):
    bundle, truth = salah_bundle()
    r = upload(client, operator, bundle)
    assert r.status_code == 201, r.text
    rep = r.json()
    assert rep["verify_code"].startswith("GH-")
    assert abs(rep["kg"] - truth["true_kg"]) / truth["true_kg"] < 0.15
    assert rep["kg_low"] < rep["kg"] < rep["kg_high"]
    # same upload again: same report, no duplicate
    again = upload(client, operator, bundle)
    assert again.status_code == 201 and again.json()["report_code"] == rep["report_code"]
    # same session id, different content: refused
    changed = copy.deepcopy(bundle)
    changed["messages"][-1]["t_ms"] += 1
    assert upload(client, operator, changed).status_code == 409
    # the visit is now done and leaves the operator's list
    assert "ORC-NBL-0412" not in {v["orchard"]["code"] for v in client.get("/operator/visits", headers=operator).json()}


def test_bundle_breaking_the_contract_is_rejected(client, operator):
    bundle, _ = salah_bundle()
    tree = next(m for m in bundle["messages"] if m["type"] == "tree_observed")
    del tree["walk_count"]
    r = upload(client, operator, bundle)
    assert r.status_code == 422
    assert any("walk_count" in e for e in r.json()["detail"]["errors"])


def test_too_few_stops_is_rejected_and_logged(client, operator):
    bundle, _ = salah_bundle()
    bundle["messages"] = [m for m in bundle["messages"] if m["type"] not in ("stop_request", "sweep_result")]
    r = upload(client, operator, bundle)
    assert r.status_code == 422
    assert "random stops" in r.json()["detail"]["errors"][0]


def test_refused_session_can_be_completed_and_sent_again(client, operator):
    full, _ = salah_bundle()
    short = copy.deepcopy(full)
    short["messages"] = [m for m in short["messages"] if m["type"] not in ("stop_request", "sweep_result")]
    assert upload(client, operator, short).status_code == 422
    again = upload(client, operator, short)                       # same refused bundle: same reason, not a 409
    assert again.status_code == 422 and "random stops" in again.json()["detail"]["errors"][0]
    done = upload(client, operator, full)                         # completed in the field: accepted
    assert done.status_code == 201, done.text
    assert upload(client, operator, short).status_code == 409     # once sealed, the session is closed


def test_no_consent_no_measurement(client, operator, admin):
    visits = client.get("/admin/visits", headers=admin).json()
    v = next(v for v in visits if v["orchard"]["code"] == "ORC-NBL-0412")
    client.patch(f"/admin/visits/{v['id']}", json={"owner_consent": False}, headers=admin)
    bundle, _ = salah_bundle()
    assert upload(client, operator, bundle).status_code == 403
    assert client.post(f"/operator/visits/{v['id']}/start", headers=operator).status_code == 409


def test_report_access_rules(client, operator, admin):
    bundle, _ = salah_bundle()
    rep = upload(client, operator, bundle).json()
    code = rep["report_code"]
    assert client.get(f"/reports/{code}", headers=operator).status_code == 200
    assert client.get(f"/reports/{code}", headers=admin).status_code == 200
    assert client.get(f"/reports/{code}", headers=login(client, "elamal@example.tn")).status_code == 200   # member of the coop
    # another operator cannot see it, and cannot tell it exists
    assert client.post("/admin/users", headers=admin, json={"email": "sami@ghalogram.tn", "full_name": "Sami",
        "password": "another-password", "role": "operator"}).status_code == 201
    sami = client.post("/auth/token", data={"username": "sami@ghalogram.tn", "password": "another-password"}).json()
    sh = {"Authorization": f"Bearer {sami['access_token']}"}
    assert client.get(f"/reports/{code}", headers=sh).status_code == 404
    assert client.get("/reports", headers=sh).json() == []
    # customers have no login: they are profiles and get their report by link
    assert client.post("/admin/users", headers=admin, json={"email": "leila@example.tn", "full_name": "Leila M.",
        "password": "another-password", "role": "customer"}).status_code == 422
    # the share link works without login
    doc = client.get(f"/public/reports/{rep['share_token']}").json()
    assert doc["report_id"] == code and doc["seal"]["verify_code"] == rep["verify_code"]
    # operators cannot reach the back-office
    assert client.get("/admin/orchards", headers=operator).status_code == 403


def test_verification_detects_any_change(client, operator):
    rep = upload(client, operator, salah_bundle()[0]).json()
    doc = client.get(f"/public/reports/{rep['share_token']}").json()
    code = rep["verify_code"]

    info = client.get(f"/verify/{code.replace('-', '').lower()}").json()     # code typed loosely
    assert info["report_code"] == rep["report_code"]

    ok = client.post(f"/verify/{code}/check", json={"report": doc}).json()
    assert ok["authentic"] is True

    edited = copy.deepcopy(doc)
    edited["estimate"]["kg"] += 5000
    bad = client.post(f"/verify/{code}/check", json={"report": edited}).json()
    assert bad["authentic"] is False and bad["matches_registered"] is False

    # anyone can check the signature with the published public key, without trusting our server
    key = client.get("/verify/key").json()
    from app.sealing import canonical_json
    canonical = canonical_json({k: v for k, v in doc.items() if k != "seal"})
    Ed25519PublicKey.from_public_bytes(base64.b64decode(key["public_key_b64"])).verify(
        base64.b64decode(doc["seal"]["signature"]), canonical.encode())

    assert client.get("/verify/GH-AAAA-AAAA").status_code == 404


def test_cooperative_volume_and_commitment(client, operator, admin):
    upload(client, operator, salah_bundle()[0])
    upload(client, operator, leila_bundle()[0])
    coop_id = client.get("/admin/coops", headers=admin).json()[0]["id"]
    mgr = login(client, "elamal@example.tn")
    v = client.get(f"/coops/{coop_id}/volume", headers=mgr).json()
    assert v["measured"] == 2
    assert v["p05"] <= v["safe_to_commit_kg"] <= v["p50"] <= v["p95"]
    assert abs(v["kg"] - sum(r["kg"] for r in v["rows"])) < 1
    p_safe = client.get(f"/coops/{coop_id}/commitment", params={"kg": v["safe_to_commit_kg"]}, headers=mgr).json()
    p_high = client.get(f"/coops/{coop_id}/commitment", params={"kg": v["p95"], "price_dt_kg": 2.2}, headers=mgr).json()
    assert p_safe["probability"] >= 0.89 and p_safe["level"] == "safe"
    assert p_high["probability"] <= 0.06 and p_high["contract_value_dt"] == round(v["p95"] * 2.2)
    # an operator cannot open the cooperative dashboard
    assert client.get(f"/coops/{coop_id}/volume", headers=operator).status_code in (403, 404)


def test_weighed_harvest_feeds_accuracy(client, operator, admin):
    bundle, truth = salah_bundle()
    rep = upload(client, operator, bundle).json()
    # recorded by the Ghalogram team (customers have no login); operators cannot
    assert client.post(f"/reports/{rep['report_code']}/ground-truth", headers=operator,
                       json={"harvested_kg": 1000, "harvest_date": "2027-02-20"}).status_code == 403
    r = client.post(f"/reports/{rep['report_code']}/ground-truth", headers=admin,
                    json={"harvested_kg": truth["true_kg"], "harvest_date": "2027-02-20", "method": "weighbridge"})
    assert r.status_code == 201
    acc = client.get("/admin/accuracy", headers=admin).json()
    assert acc["n"] == 1 and abs(acc["mean_error_pct"]) < 15


def test_client_pages_are_served_and_links_point_to_them(client, operator):
    rep = upload(client, operator, salah_bundle()[0]).json()
    assert "/r/" in rep["share_url"]
    page = client.get(f"/r/{rep['share_token']}")
    assert page.status_code == 200 and "text/html" in page.headers["content-type"]
    assert client.get(f"/v/{rep['verify_code']}").status_code == 200
    assert client.get("/web/app.js").status_code == 200
    home = client.get("/", follow_redirects=False)                     # home page for growers, not a redirect
    assert home.status_code == 200 and "text/html" in home.headers["content-type"]
    assert client.get("/web/home/home.js").status_code == 200
    doc = client.get(f"/public/reports/{rep['share_token']}").json()
    assert doc["seal"]["verify_url"].endswith("/v/" + rep["verify_code"].replace("-", "")[2:])


def test_cooperative_dashboard(client, operator):
    upload(client, operator, salah_bundle()[0])
    upload(client, operator, leila_bundle()[0])
    mgr = login(client, "elamal@example.tn")
    coop = client.get("/coops/mine", headers=mgr).json()
    d = client.get(f"/coops/{coop['id']}/dashboard", headers=mgr).json()
    assert d["coop"]["name"] == "SMSA El Amal"
    assert d["contract"]["used"] == 2
    assert set(d["measured"]["by_variety"]) == {"Maltaise demi-sanguine", "Thomson navel"}
    assert len(d["measured"]["draws"]) == 1000
    assert sum(v["kg"] for v in d["measured"]["by_variety"].values()) == d["measured"]["kg"]
    salah = next(m for m in d["members"] if m["member"] == "Salah B.")
    assert salah["status"] == "measured" and salah["share_token"] and 0 < salah["ripe"] < 1
    # an operator has no cooperative
    assert client.get("/coops/mine", headers=operator).status_code == 404


def test_backoffice_endpoints(client, operator, admin):
    rep = upload(client, operator, salah_bundle()[0]).json()
    ov = client.get("/admin/overview", headers=admin).json()
    assert ov["reports"] == 1 and ov["grades"][rep["grade"]] == 1 and ov["operators"] == 1
    rows = client.get("/admin/reports", headers=admin).json()
    assert rows[0]["report_code"] == rep["report_code"] and rows[0]["operator"] == "Amine (operator)"
    assert rows[0]["ground_truth"] is None
    # orchard created without code or zones gets both
    cust = client.get("/admin/customers", headers=admin).json()[0]
    o = client.post("/admin/orchards", headers=admin, json={"customer_id": cust["id"], "name": "Nouveau verger",
                                                             "variety": "Clementine", "trees_declared": 120}).json()
    assert o["code"].startswith("ORC-")
    # a customer profile is edited from the back-office; only the fields sent change
    upd = client.patch(f"/admin/customers/{cust['id']}", headers=admin, json={"phone": "+216 22 000 111", "coop_id": None}).json()
    assert upd["phone"] == "+216 22 000 111" and upd["coop_id"] is None and upd["name"] == cust["name"]
    assert client.patch(f"/admin/customers/{cust['id']}", headers=operator, json={"phone": "x"}).status_code == 403
    assert client.patch("/admin/customers/00000000-0000-4000-8000-000000000000", headers=admin, json={}).status_code == 404
    # deactivating a login blocks it; an admin cannot deactivate itself
    users = client.get("/admin/users", headers=admin).json()
    op = next(u for u in users if u["role"] == "operator")
    me = next(u for u in users if u["role"] == "admin")
    assert client.patch(f"/admin/users/{op['id']}", headers=admin, json={"active": False}).json()["active"] is False
    assert client.get("/operator/visits", headers=operator).status_code == 401
    assert client.patch(f"/admin/users/{me['id']}", headers=admin, json={"active": False}).status_code == 409
    assert client.get("/bo/rapports").status_code == 200
