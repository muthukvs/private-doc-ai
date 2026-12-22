from app.schemas.extraction import FieldResult
from app.services import financial_validation as fv


def make_fields(**values):
    return {name: FieldResult(value=value) for name, value in values.items()}


def test_validation_passes_when_totals_reconcile():
    fields = make_fields(taxable_amount="100.00", cgst="9.00", sgst="9.00", igst=None, total_amount="118.00")
    result = fv.validate_invoice_financials(fields)
    assert result.status == "passed"
    assert result.errors == []


def test_validation_fails_when_totals_do_not_reconcile():
    fields = make_fields(taxable_amount="100.00", cgst="9.00", sgst="9.00", igst=None, total_amount="500.00")
    result = fv.validate_invoice_financials(fields)
    assert result.status == "failed"
    assert result.errors


def test_validation_skipped_when_required_amounts_missing():
    fields = make_fields(taxable_amount=None, total_amount=None)
    result = fv.validate_invoice_financials(fields)
    assert result.status == "skipped"
    assert result.warnings


def test_validation_handles_currency_symbols_and_commas():
    fields = make_fields(taxable_amount="$1,000.00", cgst="$0.00", sgst="$0.00", igst="$0.00", total_amount="$1,000.00")
    result = fv.validate_invoice_financials(fields)
    assert result.status == "passed"


def test_validation_warns_when_cgst_sgst_and_igst_coexist():
    fields = make_fields(taxable_amount="100.00", cgst="9.00", sgst="9.00", igst="18.00", total_amount="136.00")
    result = fv.validate_invoice_financials(fields)
    assert any("jurisdiction" in w for w in result.warnings)
