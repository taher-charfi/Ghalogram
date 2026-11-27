"""The PDF report: readable document with the signed report attached, verifiable on /v."""
import io

from pypdf import PdfReader, PdfWriter

from conftest import salah_bundle


def sealed(client, operator):
    bundle, _ = salah_bundle()
    r = client.post("/sessions", headers=operator, json=bundle)
    assert r.status_code == 201, r.text
    return r.json()


def test_report_pdf_carries_the_signed_report(client, operator):
    rep = sealed(client, operator)
    r = client.get(f"/public/reports/{rep['share_token']}/pdf")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert f"Ghalogram-{rep['report_code']}.pdf" in r.headers["content-disposition"]
    reader = PdfReader(io.BytesIO(r.content))
    assert len(reader.pages) == 2
    assert "Fruits sur les arbres".upper() in reader.pages[0].extract_text().upper()
    assert any(n.endswith(".json") for n in reader.attachments)

    ok = client.post("/verify/file", files={"file": ("rapport.pdf", r.content, "application/pdf")}).json()
    assert ok["authentic"] and ok["matches_registered"] and ok["verify_code"] == rep["verify_code"]


def test_edited_pdf_report_is_detected(client, operator):
    rep = sealed(client, operator)
    pdf = client.get(f"/public/reports/{rep['share_token']}/pdf").content
    reader = PdfReader(io.BytesIO(pdf))
    name, contents = next(iter(reader.attachments.items()))
    forged = contents[0].replace(b'"kg": ', b'"kg": 1', 1)            # someone inflates the tonnage
    w = PdfWriter()
    for p in reader.pages:
        w.add_page(p)
    w.add_attachment(name, forged)
    out = io.BytesIO()
    w.write(out)
    res = client.post("/verify/file", files={"file": ("rapport.pdf", out.getvalue(), "application/pdf")}).json()
    assert not res["authentic"] and not res["matches_registered"]

    assert client.post("/verify/file", files={"file": ("x.pdf", b"%PDF-1.4 nothing", "application/pdf")}).status_code == 422
    assert client.get("/public/reports/not-a-token/pdf").status_code == 404
