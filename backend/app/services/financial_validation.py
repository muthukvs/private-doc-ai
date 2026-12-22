"""Deterministic financial validation for invoice-type extractions.

Business rule: totals and tax reconciliation are computed in Python with
Decimal arithmetic. The SLM is never trusted to calculate or validate
these numbers; it only extracts values and evidence.
"""
import re
from decimal import Decimal, InvalidOperation
from typing import Dict, Optional
from app.schemas.extraction import FieldResult, ValidationSummary

TOLERANCE = Decimal("0.01")

_NUMERIC_RE = re.compile(r"-?\d[\d,]*\.?\d*")


def _to_decimal(value) -> Optional[Decimal]:
    """Best-effort conversion of a model-extracted value to Decimal.

    Returns None (never raises) when the value is missing or unparsable,
    since missing financial inputs must never be invented.
    """
    if value is None:
        return None
    if isinstance(value, (int, float)):
        try:
            return Decimal(str(value))
        except InvalidOperation:
            return None
    if isinstance(value, str):
        match = _NUMERIC_RE.search(value.replace(" ", ""))
        if not match:
            return None
        cleaned = match.group(0).replace(",", "")
        try:
            return Decimal(cleaned)
        except InvalidOperation:
            return None
    return None


def validate_invoice_financials(fields: Dict[str, FieldResult]) -> ValidationSummary:
    """Reconciles taxable_amount + taxes against total_amount.

    Missing required inputs produce a 'skipped' summary with warnings,
    never a fabricated pass/fail. Status is 'failed' only when all required
    numbers are present and the reconciliation does not hold within
    tolerance.
    """
    warnings: list[str] = []
    errors: list[str] = []

    def field_value(name: str):
        fr = fields.get(name)
        return fr.value if fr else None

    taxable = _to_decimal(field_value("taxable_amount"))
    total = _to_decimal(field_value("total_amount"))

    if taxable is None or total is None:
        # total_amount is the only schema-required amount; stay silent otherwise.
        if "total_amount" in fields and total is None:
            warnings.append("Financial reconciliation skipped; total_amount is missing or unparsable.")
        return ValidationSummary(status="skipped", errors=errors, warnings=warnings)

    tax_components = {}
    incomplete = False
    for name in ("cgst", "sgst", "igst"):
        raw = field_value(name)
        dec = _to_decimal(raw)
        if raw is not None and dec is None:
            warnings.append(f"Field '{name}' had a value but could not be parsed as a number.")
            incomplete = True
        if name not in fields:
            incomplete = True
        tax_components[name] = dec if dec is not None else Decimal("0")

    cgst, sgst, igst = tax_components["cgst"], tax_components["sgst"], tax_components["igst"]

    if (cgst > 0 or sgst > 0) and igst > 0:
        warnings.append("Both CGST/SGST and IGST are present; verify tax jurisdiction (intra-state vs inter-state).")

    expected_total = taxable + cgst + sgst + igst
    diff = (expected_total - total).copy_abs()

    if diff > TOLERANCE and (incomplete or all(field_value(n) is None for n in tax_components)):
        warnings.append("Financial reconciliation skipped; the GST components needed to explain the total are unavailable.")
        return ValidationSummary(status="skipped", errors=errors, warnings=warnings)

    if diff > TOLERANCE:
        errors.append(
            f"Total amount mismatch: expected {expected_total} (taxable + taxes) but document states {total}."
        )
        return ValidationSummary(status="failed", errors=errors, warnings=warnings)

    return ValidationSummary(status="passed", errors=errors, warnings=warnings)
