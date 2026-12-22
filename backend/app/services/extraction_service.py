"""Schema-driven SLM extraction.

Builds a prompt constrained to exactly the requested fields (and their
descriptions/types) so the model extracts only what was asked for, then
parses the result into typed FieldResult objects. Model-specific transport
lives in ollama_service.call_chat; this module contains no HTTP code so a
different local model backend can be swapped in later without touching
business logic.
"""
from typing import Dict, List
from app.schemas.extraction import EvidenceItem, FieldResult, FieldSchema
from app.services.ollama_service import call_chat

MAX_DOCUMENT_CHARS = 30000


def _build_system_prompt(field_schemas: List[FieldSchema]) -> str:
    field_lines = "\n".join(
        f'- "{f.name}" ({f.data_type}{", required" if f.required else ""}): {f.description}'
        for f in field_schemas
    )
    field_keys = ", ".join(f'"{f.name}"' for f in field_schemas)
    return f"""You are PrivateDoc AI, an enterprise document extraction assistant.
Use only facts present in the supplied document. Never invent missing values.

Extract EXACTLY these fields and no others:
{field_lines}

Return valid JSON only, in this shape:
{{
  "fields": {{
    "<field_name>": {{
      "value": "value or null",
      "confidence": <your estimate from 0 to 1>,
      "ambiguous": false,
      "evidence": [{{"quote": "verbatim supporting text", "page": 1}}]
    }}
  }}
}}

The "fields" object must contain one entry for each of: {field_keys}.
If a field is not present in the document, set "value" to null and "evidence" to an empty list.
Copy values exactly as written. Keep every line of a multiline address, in document order.
An evidence quote must be one continuous piece of the document that contains the value. Never join
a label to text that does not directly follow it. Page is the integer page number, or null.
Always give a confidence from 0 to 1 for each value; it is your estimate, not a calibrated
probability. Set "ambiguous" to true only if the document offers several conflicting candidates.
"""


def response_format(field_schemas: List[FieldSchema]) -> dict:
    """JSON schema that forces every requested field and its confidence."""
    evidence = {"type": "array", "items": {
        "type": "object",
        "properties": {"quote": {"type": "string"}, "page": {"type": ["integer", "null"]}},
        "required": ["quote", "page"],
    }}
    field = {
        "type": "object",
        "properties": {
            "value": {"type": ["string", "null"]},
            "confidence": {"type": "number", "minimum": 0, "maximum": 1},
            "ambiguous": {"type": "boolean"},
            "evidence": evidence,
        },
        "required": ["value", "confidence", "ambiguous", "evidence"],
    }
    names = [f.name for f in field_schemas]
    return {
        "type": "object",
        "properties": {"fields": {
            "type": "object", "properties": {n: field for n in names}, "required": names}},
        "required": ["fields"],
    }


def missing_required_fields(field_schemas: List[FieldSchema], results: Dict[str, FieldResult]) -> List[str]:
    return [f.name for f in field_schemas if f.required and results[f.name].value is None]


def _parse_confidence(raw):
    if raw is None:
        return None, "missing"
    if not isinstance(raw, bool):
        try:
            number = float(raw)
        except (TypeError, ValueError):
            return None, "invalid"
        if 0 <= number <= 1:  # also rejects NaN; other scales are not guessed
            return number, "model_estimate"
    return None, "invalid"


def coerce_field_result(raw: dict) -> FieldResult:
    evidence = []
    for item in raw.get("evidence") or []:
        if isinstance(item, dict) and item.get("quote"):
            page = item.get("page")
            evidence.append(EvidenceItem(quote=str(item["quote"]), page=page if isinstance(page, int) else None))
    value = raw.get("value")
    if isinstance(value, list):
        value = "\n".join(str(line) for line in value)
    if isinstance(value, str) and value.strip().lower() in ("", "null"):
        value = None
    confidence, status = _parse_confidence(raw.get("confidence"))
    if value is None:
        confidence, status = None, "missing"
    return FieldResult(value=value, confidence=confidence, confidence_status=status,
                       ambiguous=raw.get("ambiguous") is True, evidence=evidence)


async def extract_fields(text: str, field_schemas: List[FieldSchema]) -> Dict[str, FieldResult]:
    """Calls the local SLM and returns a FieldResult per requested field.

    Guarantees every requested field name is present in the result, even if
    the model omitted it (filled with a null, evidence-less result in that
    case) -- the API contract must never depend on the model behaving
    perfectly.
    """
    system_prompt = _build_system_prompt(field_schemas)
    user_content = "Extract the requested fields from this document.\n\nDOCUMENT:\n" + text[:MAX_DOCUMENT_CHARS]
    raw = await call_chat(system_prompt, user_content, response_format(field_schemas))
    raw_fields = raw.get("fields") if isinstance(raw.get("fields"), dict) else {}

    results: Dict[str, FieldResult] = {}
    for field_schema in field_schemas:
        raw_field = raw_fields.get(field_schema.name)
        if isinstance(raw_field, dict):
            results[field_schema.name] = coerce_field_result(raw_field)
        else:
            results[field_schema.name] = FieldResult(value=None, confidence=None, evidence=[])
    return results
