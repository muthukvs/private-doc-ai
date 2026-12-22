import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.core.config import PROCESSED_DIR
from app.schemas.extraction import EvidenceItem, FieldResult
from app.services import extraction_service

client = TestClient(app)

SAMPLE_TEXT = (
    "Invoice Number INV-3337\n"
    "Order Number 12345\n"
    "Invoice Date January 25, 2016\n"
    "Due Date January 31, 2016\n"
    "Taxable Amount 85.00\n"
    "Total Due 93.50\n"
)


def _upload_sample(tmp_path) -> str:
    file_path = tmp_path / "invoice.txt"
    file_path.write_text(SAMPLE_TEXT, encoding="utf-8")
    with open(file_path, "rb") as fh:
        resp = client.post(
            "/api/v1/documents/upload",
            files={"file": ("invoice.txt", fh, "text/plain")},
        )
    assert resp.status_code == 200
    return resp.json()["document_id"]


def test_extract_unknown_document_type_returns_400(tmp_path):
    doc_id = _upload_sample(tmp_path)
    resp = client.post(f"/api/v1/documents/{doc_id}/extract", json={"document_type": "purchase_order"})
    assert resp.status_code == 400


def test_extract_unknown_field_returns_400(tmp_path):
    doc_id = _upload_sample(tmp_path)
    resp = client.post(
        "/api/v1/documents/%s/extract" % doc_id,
        json={"document_type": "invoice", "fields": ["not_a_field"]},
    )
    assert resp.status_code == 400


def test_extract_missing_document_returns_404():
    resp = client.post("/api/v1/documents/does-not-exist/extract", json={"document_type": "invoice"})
    assert resp.status_code == 404


def test_extract_happy_path_with_mocked_slm(tmp_path, monkeypatch):
    doc_id = _upload_sample(tmp_path)

    async def fake_extract_fields(text, field_schemas):
        values = {
            "invoice_number": ("INV-3337", "Invoice Number INV-3337", 1),
            "taxable_amount": ("85.00", "Taxable Amount 85.00", 1),
            "total_amount": ("93.50", "Total Due 93.50", 1),
        }
        results = {}
        for f in field_schemas:
            if f.name in values:
                value, quote, page = values[f.name]
                results[f.name] = FieldResult(
                    value=value, confidence=0.9, evidence=[EvidenceItem(quote=quote, page=page)]
                )
            else:
                results[f.name] = FieldResult(value=None, confidence=None, evidence=[])
        return results

    monkeypatch.setattr(extraction_service, "extract_fields", fake_extract_fields)

    resp = client.post(
        f"/api/v1/documents/{doc_id}/extract",
        json={"document_type": "invoice", "fields": ["invoice_number", "taxable_amount", "total_amount", "cgst"]},
    )
    assert resp.status_code == 200
    body = resp.json()

    assert body["document_type"] == "invoice"
    assert set(body["fields"].keys()) == {"invoice_number", "taxable_amount", "total_amount", "cgst"}
    assert body["fields"]["invoice_number"]["value"] == "INV-3337"
    assert body["fields"]["invoice_number"]["validation_status"] == "verified"
    assert body["fields"]["cgst"]["validation_status"] == "unavailable"

    # No GST values and SGST/IGST not requested: the 8.50 gap cannot be judged.
    assert body["validation"]["status"] == "skipped"
    assert body["missing_fields"] == []

    persisted = PROCESSED_DIR / f"{doc_id}-extraction.json"
    assert persisted.exists()
    saved = json.loads(persisted.read_text(encoding="utf-8"))
    assert saved["document_id"] == doc_id
