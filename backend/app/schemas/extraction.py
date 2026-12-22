"""Pydantic contracts for schema-driven, evidence-backed extraction.

These models define the API contract between the frontend, the extraction
pipeline and the SLM. They are intentionally model-agnostic: nothing here
is specific to Ollama or Qwen.
"""
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


DataType = Literal["string", "number", "date", "currency"]
ValidationStatus = Literal["verified", "partially_verified", "unverified", "unavailable"]
ConfidenceStatus = Literal["model_estimate", "missing", "invalid"]
OverallValidationStatus = Literal["passed", "failed", "skipped"]


class FieldSchema(BaseModel):
    """Describes a single extractable field for a document type."""

    name: str
    label: str
    description: str = ""
    data_type: DataType = "string"
    required: bool = False


class DocumentSchema(BaseModel):
    """A named, versionable extraction schema for one document type."""

    document_type: str
    fields: List[FieldSchema]

    def field_names(self) -> List[str]:
        return [f.name for f in self.fields]


class ExtractionRequest(BaseModel):
    """Client request selecting a document type and optional field subset."""

    document_type: str
    fields: Optional[List[str]] = Field(
        default=None,
        description="Subset of schema field names to extract. Omit to extract all schema fields.",
    )


class EvidenceItem(BaseModel):
    quote: str
    page: Optional[int] = None


class FieldResult(BaseModel):
    value: Optional[Any] = None
    confidence: Optional[float] = Field(default=None, ge=0, le=1, description="Uncalibrated model estimate.")
    confidence_status: ConfidenceStatus = "missing"
    ambiguous: bool = False
    evidence: List[EvidenceItem] = Field(default_factory=list)
    validation_status: ValidationStatus = "unavailable"


class ValidationSummary(BaseModel):
    status: OverallValidationStatus = "skipped"
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)


class ExtractionResponse(BaseModel):
    document_id: str
    document_type: str
    fields: Dict[str, FieldResult]
    validation: ValidationSummary
    missing_fields: List[str] = Field(default_factory=list)
    ambiguous_fields: List[str] = Field(default_factory=list)
    validation_failures: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
