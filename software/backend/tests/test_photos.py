"""Photo-per-tree flow: upload, analysis, sealing into the report, public access."""
import copy
import io

from PIL import Image

from conftest import salah_bundle


def jpeg(seed=0, size=(800, 600)):
    im = Image.new("RGB", size, (30 + seed % 200, 120, 60))
    b = io.BytesIO()
    im.save(b, "JPEG")
    return b.getvalue()


def upload(client, operator, session_id, kind="tree", seed=0, **form):
    return client.post("/operator/photos", headers=operator,
                       data={"session_id": session_id, "kind": kind, "variety": "Maltaise demi-sanguine", **form},
                       files={"file": ("tree.jpg", jpeg(seed), "image/jpeg")})


def test_tree_and_sweep_photos_are_analysed(client, operator):
    sid = "3f6c1e2a-0000-4000-8000-000000000001"
    r = upload(client, operator, sid)
    assert r.status_code == 201, r.text
    j = r.json()
    a = j["analysis"]
    assert a["walk_count"] == sum(a["parts"].values()) > 0
    assert len(a["parts"]) == 6 and len(a["diam_hist"]["counts"]) == 14
    assert j["annotated_jpeg_b64"] and j["sha256"] and j["model"] == "demo-random-v0"
    assert upload(client, operator, sid).json()["analysis"] == a        # same photo, same result

    s = upload(client, operator, sid, kind="sweep", face="row", level="high", walk_count_part=12)
    assert s.status_code == 201, s.text
    sa = s.json()["analysis"]
    assert sa["close_count"] >= 12 and len(sa["diameters_mm"]) == sa["close_count"]

    assert upload(client, operator, sid, kind="sweep").status_code == 422          # no part
    bad = client.post("/operator/photos", headers=operator, data={"session_id": sid, "kind": "tree"},
                      files={"file": ("x.jpg", b"not an image", "image/jpeg")})
    assert bad.status_code == 422


def test_photos_are_sealed_into_the_report_and_shared(client, operator):
    bundle, _ = salah_bundle()
    sid = bundle["session_id"]
    tree = next(m for m in bundle["messages"] if m["type"] == "tree_observed")
    sweep = next(m for m in bundle["messages"] if m["type"] == "sweep_result")
    pt = upload(client, operator, sid, seed=1).json()
    ps = upload(client, operator, sid, kind="sweep", seed=2, face=sweep["part"]["face"], level=sweep["part"]["level"],
                walk_count_part=sweep["walk_count_part"]).json()
    tree["photo"] = {"id": pt["photo_id"], "sha256": pt["sha256"]}
    sweep["photo"] = {"id": ps["photo_id"], "sha256": ps["sha256"]}

    r = client.post("/sessions", headers=operator, json=bundle)
    assert r.status_code == 201, r.text
    token = r.json()["share_token"]
    doc = client.get(f"/public/reports/{token}").json()
    kinds = {p["kind"]: p for p in doc["photos"]}
    assert kinds["tree"]["photo_id"] == pt["photo_id"] and kinds["tree"]["count"] == tree["walk_count"]
    assert kinds["sweep"]["photo_id"] == ps["photo_id"]

    img = client.get(f"/public/reports/{token}/photos/{pt['photo_id']}")
    assert img.status_code == 200 and img.headers["content-type"] == "image/jpeg"
    assert client.get(f"/public/reports/{token}/photos/{pt['photo_id']}?original=true").status_code == 200
    assert client.get(f"/public/reports/wrong-token/photos/{pt['photo_id']}").status_code == 404


def test_photo_from_another_session_is_refused(client, operator):
    bundle, _ = salah_bundle()
    other = upload(client, operator, "3f6c1e2a-0000-4000-8000-0000000000ff").json()
    b = copy.deepcopy(bundle)
    next(m for m in b["messages"] if m["type"] == "tree_observed")["photo"] = {"id": other["photo_id"], "sha256": other["sha256"]}
    r = client.post("/sessions", headers=operator, json=b)
    assert r.status_code == 422
    assert "not uploaded for this session" in r.text
