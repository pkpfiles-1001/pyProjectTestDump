from io import BytesIO
from pathlib import Path

from pypdf import PdfReader
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

POLICY_PAGES = [
    [
        "IntelliSupport Warranty Policy",
        "Laptop batteries are covered for 12 months from the date of purchase.",
        "A battery replacement is approved when battery health drops below 80 percent",
        "within the warranty period and the customer reports at least two charge cycles",
        "of rapid draining.",
    ],
    [
        "Refund Policy",
        "Refunds are available within 14 days of purchase for unopened products.",
        "Opened products are eligible for replacement only, not a cash refund.",
    ],
]


def make_pdf(path, pages):
    c = canvas.Canvas(str(path), pagesize=A4)
    _, height = A4
    for lines in pages:
        y = height - 72
        for line in lines:
            c.drawString(56, y, line)
            y -= 20
        c.showPage()
    c.save()
    return Path(path)


def make_pdf_bytes():
    path = make_pdf("_tmp_test.pdf", POLICY_PAGES)
    content = path.read_bytes()
    path.unlink()
    return content


def test_document_upload_requires_manager_key(client):
    response = client.post(
        "/documents/upload",
        files={"file": ("policy.pdf", make_pdf_bytes(), "application/pdf")},
    )
    assert response.status_code == 401
    assert client.get("/documents").status_code == 401
    assert client.get("/approvals").status_code == 401


def test_pdf_ingestion_retrieval_and_delete(client):
    pdf_bytes = make_pdf_bytes()
    upload = client.post(
        "/documents/upload",
        headers={"X-Manager-Key": "test-manager-key"},
        files={"file": ("warranty_policy.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload.status_code == 201, upload.text
    document = upload.json()
    assert document["filename"] == "warranty_policy.pdf"
    assert document["chunk_count"] >= 1

    listed = client.get("/documents", headers={"X-Manager-Key": "test-manager-key"})
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    from app.services import rag

    citations = rag.search_policy("laptop battery replacement warranty coverage", k=4)
    assert citations, "Expected relevant policy chunks for a warranty question"
    assert citations[0]["source"] == "warranty_policy.pdf"
    assert citations[0]["page"] in {1, 2}
    snippet = citations[0]["snippet"].lower()
    assert "warranty" in snippet or "battery" in snippet

    unrelated = rag.search_policy("best pizza toppings for a party", k=4)
    assert unrelated == []

    deleted = client.delete(
        f"/documents/{document['id']}", headers={"X-Manager-Key": "test-manager-key"}
    )
    assert deleted.status_code == 204
    assert client.get("/documents", headers={"X-Manager-Key": "test-manager-key"}).json() == []
    assert rag.search_policy("laptop battery replacement warranty coverage") == []


def test_rejects_non_pdf(client):
    response = client.post(
        "/documents/upload",
        headers={"X-Manager-Key": "test-manager-key"},
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert response.status_code == 400


def test_rejects_empty_pdf(client, tmp_path):
    path = tmp_path / "blank.pdf"
    c = canvas.Canvas(str(path), pagesize=A4)
    c.showPage()
    c.save()
    response = client.post(
        "/documents/upload",
        headers={"X-Manager-Key": "test-manager-key"},
        files={"file": ("blank.pdf", path.read_bytes(), "application/pdf")},
    )
    assert response.status_code == 422


def test_pdf_reader_can_read_fixture():
    reader = PdfReader(BytesIO(make_pdf_bytes()))
    assert len(reader.pages) == 2
