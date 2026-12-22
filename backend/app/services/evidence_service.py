"""Validates model-reported evidence against the parsed document pages.

Matching ignores whitespace differences. It checks that the quote is in the
source and that the value is in the quote -- not that the value belongs to
this field (e.g. swapped supplier/customer), which still needs human review.
"""
from typing import Dict, List, Tuple
from app.schemas.extraction import FieldResult
from app.services.text_matching import contains, supports


def _page_text_map(pages: List[dict]) -> Dict[int, str]:
    mapping: Dict[int, str] = {}
    for p in pages:
        page_no = p.get("page")
        if page_no is not None:
            mapping[page_no] = p.get("text", "")
    return mapping


def validate_evidence(
    field_results: Dict[str, FieldResult], pages: List[dict]
) -> Tuple[Dict[str, FieldResult], List[str]]:
    """Mutates validation_status on each field result and returns warnings.

    verified: every quote is found on its page and a quote contains the value.
    partially_verified: the value is in the source, but the evidence is only
        partly right (stitched lines, wrong page, or one quote of several bad).
    unverified: the value or its evidence cannot be traced to the source.
    unavailable: no value was extracted.
    """
    warnings: List[str] = []
    page_map = _page_text_map(pages)
    full_text = "\n".join(p.get("text", "") for p in pages)

    for name, result in field_results.items():
        if result.value is None:
            result.validation_status = "unavailable"
            continue

        if not result.evidence:
            result.validation_status = "unverified"
            warnings.append(f"No evidence provided for field '{name}'.")
            continue

        matched: List[str] = []  # quotes found contiguously on their page
        stitched = False  # every line is on the page, but not contiguously
        for item in result.evidence:
            # A cited page that does not exist in a paged document never matches.
            source = page_map.get(item.page, "") if page_map and item.page is not None else full_text
            lines = [line for line in item.quote.splitlines() if line.strip()]
            if contains(source, item.quote):
                matched.append(item.quote)
            elif lines and all(contains(full_text, line) for line in lines):
                stitched = True

        if len(matched) == len(result.evidence) and any(supports(q, result.value) for q in matched):
            result.validation_status = "verified"
        elif (matched or stitched) and supports(full_text, result.value):
            result.validation_status = "partially_verified"
            warnings.append(f"Evidence for '{name}' is only partially verified; please review.")
        else:
            result.validation_status = "unverified"
            warnings.append(f"Evidence for '{name}' does not support the value in the source text.")

    return field_results, warnings
