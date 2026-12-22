import pytest
from pydantic import ValidationError

from app.schemas.catalog import INVOICE_SCHEMA
from app.schemas.extraction import EvidenceItem, FieldResult
from app.services import evidence_service, extraction_service, financial_validation

PAGES = [{"page": 1, "text": (
    "From:\nDEMO - Sliced Invoices\nSuite 5A-1204\n123 Somewhere Street\nYour City AZ 12345\n"
    "Invoice Number\nINV-3337\nTotal Due\n$93.50"
)}]
ADDRESS = "Suite 5A-1204\n123 Somewhere Street\nYour City AZ 12345"


def check(value, *quotes, page=1):
    field = FieldResult(value=value, evidence=[EvidenceItem(quote=q, page=page) for q in quotes])
    results, warnings = evidence_service.validate_evidence({"f": field}, PAGES)
    return results["f"], warnings


@pytest.mark.parametrize("quote", [
    "Invoice Number\nINV-3337",                # exact
    "Invoice Number INV-3337",                 # newline difference
    "Invoice   Number \r\n\t INV-3337",        # repeated whitespace
])
def test_matching_ignores_whitespace_and_preserves_quote(quote):
    result, warnings = check("INV-3337", quote)
    assert result.validation_status == "verified"
    assert result.evidence[0].quote == quote
    assert warnings == []


def test_multiline_address_keeps_order():
    result, _ = check(ADDRESS, ADDRESS.replace("\n", " "))
    assert result.validation_status == "verified"
    assert result.value == ADDRESS


def test_stitched_label_and_address_is_partial():
    result, warnings = check(ADDRESS, "From:\n" + ADDRESS)
    assert result.validation_status == "partially_verified"
    assert warnings


def test_reordered_address_is_unverified():
    reordered = "123 Somewhere Street\nSuite 5A-1204\nYour City AZ 12345"
    assert check(reordered, reordered)[0].validation_status == "unverified"


@pytest.mark.parametrize("value,quote", [
    ("INV-9999", "Invoice Number INV-3337"),   # real quote, wrong value
    ("INV-9999", "Invoice Number INV-9999"),   # fabricated quote
    ("3.50", "Total Due $93.50"),              # substring of a larger number
])
def test_incorrect_evidence_is_unverified(value, quote):
    assert check(value, quote)[0].validation_status == "unverified"


def test_numeric_equivalence_supports_value():
    assert check(93.5, "Total Due $93.50")[0].validation_status == "verified"


def test_one_bad_quote_of_two_is_partial():
    result, _ = check("INV-3337", "Invoice Number INV-3337", "made up text")
    assert result.validation_status == "partially_verified"


def test_nonexistent_page_is_not_fully_verified():
    result, _ = check("INV-3337", "Invoice Number INV-3337", page=2)
    assert result.validation_status == "partially_verified"


def test_missing_evidence():
    result, warnings = check("INV-3337")
    assert result.validation_status == "unverified"
    assert warnings


@pytest.mark.parametrize("raw,confidence,status", [
    (0.8, 0.8, "model_estimate"),
    ("0.8", 0.8, "model_estimate"),
    (None, None, "missing"),
    (95, None, "invalid"),
    ("high", None, "invalid"),
    (True, None, "invalid"),
    (float("nan"), None, "invalid"),
])
def test_confidence_is_validated(raw, confidence, status):
    result = extraction_service.coerce_field_result({"value": "x", "confidence": raw})
    assert (result.confidence, result.confidence_status) == (confidence, status)


def test_out_of_range_confidence_rejected_by_model():
    with pytest.raises(ValidationError):
        FieldResult(value="x", confidence=1.5)


def test_response_format_requires_confidence():
    schema = extraction_service.response_format(INVOICE_SCHEMA.fields)
    field = schema["properties"]["fields"]["properties"]["invoice_number"]
    assert "confidence" in field["required"]


def test_only_required_requested_fields_are_reported_missing():
    empty = {f.name: FieldResult() for f in INVOICE_SCHEMA.fields}
    subset = [f for f in INVOICE_SCHEMA.fields if f.name in ("invoice_number", "due_date")]
    assert extraction_service.missing_required_fields(subset, empty) == ["invoice_number"]


def test_no_financial_warnings_for_unrequested_fields():
    result = financial_validation.validate_invoice_financials({"invoice_number": FieldResult(value="1")})
    assert (result.status, result.warnings, result.errors) == ("skipped", [], [])


def test_non_gst_tax_is_not_reported_as_failure():
    fields = {n: FieldResult() for n in ("cgst", "sgst", "igst")}
    fields.update(taxable_amount=FieldResult(value="$85.00"), total_amount=FieldResult(value="$93.50"))
    assert financial_validation.validate_invoice_financials(fields).status == "skipped"
