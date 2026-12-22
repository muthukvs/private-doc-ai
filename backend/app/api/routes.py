from pathlib import Path
from uuid import uuid4
import json
import httpx
from fastapi import APIRouter, UploadFile, File, HTTPException
from app.core.config import settings, UPLOAD_DIR, PROCESSED_DIR
from app.services.document_parser import extract_text, SUPPORTED
from app.services.ollama_service import analyze_document
from app.services import extraction_service, schema_service, evidence_service, financial_validation
from app.schemas.extraction import ExtractionRequest, ExtractionResponse, ValidationSummary
from app.schemas.catalog import SCHEMA_CATALOG

router = APIRouter()

@router.get("/health")
def health():
    return {"status": "ok", "service": settings.app_name}

@router.get("/schemas")
def list_schemas():
    return {dt: schema.model_dump() for dt, schema in SCHEMA_CATALOG.items()}

@router.get("/schemas/{document_type}")
def get_schema(document_type: str):
    try:
        schema = schema_service.get_schema(document_type)
    except schema_service.UnknownDocumentTypeError as exc:
        raise HTTPException(404, str(exc))
    return schema.model_dump()

@router.get("/models/status")
async def model_status():
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            r = await client.get(settings.ollama_base_url.rstrip("/") + "/api/tags")
            r.raise_for_status()
        models = r.json().get("models", [])
        return {"ollama": "connected", "configured_model": settings.ollama_model,
                "model_available": any(m.get("name", "").split(":")[0] == settings.ollama_model.split(":")[0] for m in models),
                "available_models": [m.get("name") for m in models]}
    except Exception:
        return {"ollama": "unavailable", "configured_model": settings.ollama_model,
                "model_available": False, "available_models": []}

@router.post("/documents/upload")
async def upload_document(file: UploadFile = File(...)):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in SUPPORTED:
        raise HTTPException(400, "Supported formats: PDF, DOCX and TXT.")
    content = await file.read()
    if not content:
        raise HTTPException(400, "Uploaded file is empty.")
    if len(content) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"File exceeds {settings.max_upload_mb} MB.")
    doc_id = str(uuid4())
    target = UPLOAD_DIR / (doc_id + suffix)
    target.write_bytes(content)
    meta = {"document_id": doc_id, "filename": Path(file.filename or "document").name,
            "content_type": file.content_type or "application/octet-stream",
            "size_bytes": len(content), "path": str(target)}
    (PROCESSED_DIR / (doc_id + ".json")).write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return {**{k: meta[k] for k in ("document_id", "filename", "content_type", "size_bytes")}, "status": "uploaded"}

@router.post("/documents/{document_id}/analyze")
async def analyze(document_id: str):
    meta_path = PROCESSED_DIR / (document_id + ".json")
    if not meta_path.exists():
        raise HTTPException(404, "Document not found.")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    try:
        text, pages = extract_text(Path(meta["path"]))
        if not text.strip():
            raise HTTPException(422, "No text found. This may be a scanned PDF; OCR is not included yet.")
        result = await analyze_document(text)
        fields = {name: extraction_service.coerce_field_result(raw if isinstance(raw, dict) else {"value": raw})
                  for name, raw in result["fields"].items()}
        fields, warnings = evidence_service.validate_evidence(fields, pages)
        # No schema here, so nothing is "required": the model's own missing-data warnings are dropped.
        output = {"document_id": document_id, **result,
                  "fields": {name: field.model_dump() for name, field in fields.items()},
                  "warnings": warnings}
        (PROCESSED_DIR / (document_id + "-analysis.json")).write_text(json.dumps(output, indent=2), encoding="utf-8")
        return output
    except HTTPException:
        raise
    except httpx.ConnectError:
        raise HTTPException(503, "Cannot connect to Ollama. Start Ollama and pull the configured model.")
    except httpx.HTTPStatusError as exc:
        raise HTTPException(502, f"Ollama returned HTTP {exc.response.status_code}.")
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    except Exception as exc:
        raise HTTPException(500, f"Analysis failed: {exc}")


@router.post("/documents/{document_id}/extract", response_model=ExtractionResponse)
async def extract(document_id: str, request: ExtractionRequest):
    """Schema-driven, evidence-backed extraction.

    Pipeline: parse -> resolve schema/fields -> SLM extraction (constrained
    to requested fields) -> evidence validation -> deterministic business
    validation. The legacy /analyze endpoint is preserved unchanged above.
    """
    meta_path = PROCESSED_DIR / (document_id + ".json")
    if not meta_path.exists():
        raise HTTPException(404, "Document not found.")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))

    try:
        schema = schema_service.get_schema(request.document_type)
        field_schemas = schema_service.resolve_fields(schema, request.fields)
    except schema_service.UnknownDocumentTypeError as exc:
        raise HTTPException(400, str(exc))
    except schema_service.UnknownFieldError as exc:
        raise HTTPException(400, str(exc))

    try:
        text, pages = extract_text(Path(meta["path"]))
        if not text.strip():
            raise HTTPException(422, "No text found. This may be a scanned PDF; OCR is not included yet.")

        field_results = await extraction_service.extract_fields(text, field_schemas)
        field_results, evidence_warnings = evidence_service.validate_evidence(field_results, pages)

        if request.document_type == "invoice":
            validation = financial_validation.validate_invoice_financials(field_results)
        else:
            validation = ValidationSummary(status="skipped")

        response = ExtractionResponse(
            document_id=document_id,
            document_type=request.document_type,
            fields=field_results,
            validation=validation,
            missing_fields=extraction_service.missing_required_fields(field_schemas, field_results),
            ambiguous_fields=[n for n, f in field_results.items() if f.ambiguous],
            validation_failures=[n for n, f in field_results.items() if f.validation_status == "unverified"],
            warnings=evidence_warnings,
        )
        (PROCESSED_DIR / (document_id + "-extraction.json")).write_text(
            response.model_dump_json(indent=2), encoding="utf-8"
        )
        return response
    except HTTPException:
        raise
    except httpx.ConnectError:
        raise HTTPException(503, "Cannot connect to Ollama. Start Ollama and pull the configured model.")
    except httpx.HTTPStatusError as exc:
        raise HTTPException(502, f"Ollama returned HTTP {exc.response.status_code}.")
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    except Exception as exc:
        raise HTTPException(500, f"Extraction failed: {exc}")
