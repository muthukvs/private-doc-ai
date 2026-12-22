import pytest
from app.services import schema_service


def test_get_schema_known_type_returns_invoice_fields():
    schema = schema_service.get_schema("invoice")
    assert schema.document_type == "invoice"
    assert "invoice_number" in schema.field_names()
    assert "total_amount" in schema.field_names()


def test_get_schema_unknown_type_raises():
    with pytest.raises(schema_service.UnknownDocumentTypeError):
        schema_service.get_schema("purchase_order")


def test_resolve_fields_none_returns_all_fields():
    schema = schema_service.get_schema("invoice")
    resolved = schema_service.resolve_fields(schema, None)
    assert [f.name for f in resolved] == schema.field_names()


def test_resolve_fields_subset_preserves_schema_order_and_dedupes():
    schema = schema_service.get_schema("invoice")
    resolved = schema_service.resolve_fields(
        schema, ["total_amount", "invoice_number", "invoice_number"]
    )
    assert [f.name for f in resolved] == ["invoice_number", "total_amount"]


def test_resolve_fields_unknown_field_raises():
    schema = schema_service.get_schema("invoice")
    with pytest.raises(schema_service.UnknownFieldError):
        schema_service.resolve_fields(schema, ["not_a_real_field"])
