"""Resolves document schemas and validates requested field subsets."""
from typing import List, Optional
from app.schemas.catalog import SCHEMA_CATALOG
from app.schemas.extraction import DocumentSchema, FieldSchema


class UnknownDocumentTypeError(ValueError):
    pass


class UnknownFieldError(ValueError):
    pass


def available_document_types() -> List[str]:
    return list(SCHEMA_CATALOG.keys())


def get_schema(document_type: str) -> DocumentSchema:
    schema = SCHEMA_CATALOG.get(document_type)
    if schema is None:
        raise UnknownDocumentTypeError(
            f"Unknown document_type '{document_type}'. Available: {', '.join(available_document_types())}"
        )
    return schema


def resolve_fields(schema: DocumentSchema, requested: Optional[List[str]]) -> List[FieldSchema]:
    """Return the FieldSchema objects to extract.

    If `requested` is None, every field in the schema is returned. Otherwise
    only the requested subset is returned, in schema order, and unknown
    field names raise UnknownFieldError.
    """
    by_name = {f.name: f for f in schema.fields}
    if requested is None:
        return list(schema.fields)
    unknown = [name for name in requested if name not in by_name]
    if unknown:
        raise UnknownFieldError(
            f"Unknown field(s) for document_type '{schema.document_type}': {', '.join(unknown)}"
        )
    requested_set = set(requested)
    return [f for f in schema.fields if f.name in requested_set]
