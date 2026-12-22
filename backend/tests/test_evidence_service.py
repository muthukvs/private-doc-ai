from app.schemas.extraction import EvidenceItem, FieldResult
from app.services import evidence_service

PAGES = [
    {"page": 1, "text": "Invoice Number INV-3337\nOrder Number 12345"},
    {"page": 2, "text": "Total Due $93.50"},
]


def test_evidence_verified_when_quote_found_on_correct_page():
    fields = {
        "invoice_number": FieldResult(
            value="INV-3337",
            evidence=[EvidenceItem(quote="Invoice Number INV-3337", page=1)],
        )
    }
    results, warnings = evidence_service.validate_evidence(fields, PAGES)
    assert results["invoice_number"].validation_status == "verified"
    assert warnings == []


def test_evidence_invalid_when_quote_not_on_claimed_page():
    fields = {
        "total_due": FieldResult(
            value="$93.50",
            evidence=[EvidenceItem(quote="Total Due $93.50", page=1)],  # wrong page
        )
    }
    results, warnings = evidence_service.validate_evidence(fields, PAGES)
    assert results["total_due"].validation_status == "partially_verified"
    assert len(warnings) == 1


def test_evidence_verified_when_page_unknown_but_quote_exists_anywhere():
    fields = {
        "total_due": FieldResult(
            value="$93.50",
            evidence=[EvidenceItem(quote="Total Due $93.50", page=None)],
        )
    }
    results, warnings = evidence_service.validate_evidence(fields, PAGES)
    assert results["total_due"].validation_status == "verified"


def test_evidence_unverified_when_value_present_but_no_evidence():
    fields = {"notes": FieldResult(value="something", evidence=[])}
    results, warnings = evidence_service.validate_evidence(fields, PAGES)
    assert results["notes"].validation_status == "unverified"
    assert "No evidence" in warnings[0]


def test_evidence_unavailable_when_value_and_evidence_both_missing():
    fields = {"due_date": FieldResult(value=None, evidence=[])}
    results, warnings = evidence_service.validate_evidence(fields, PAGES)
    assert results["due_date"].validation_status == "unavailable"
    assert warnings == []
