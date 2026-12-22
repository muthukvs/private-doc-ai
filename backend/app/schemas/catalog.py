"""Built-in document extraction schema catalog.

v0.2 ships a single curated schema (invoice). Additional document types can
be registered here without touching API or service code.
"""
from app.schemas.extraction import DocumentSchema, FieldSchema

INVOICE_SCHEMA = DocumentSchema(
    document_type="invoice",
    fields=[
        FieldSchema(name="invoice_number", label="Invoice Number", data_type="string", required=True,
                    description="Unique identifier printed on the invoice."),
        FieldSchema(name="supplier_name", label="Supplier Name", data_type="string",
                    description="Legal name of the company issuing the invoice."),
        FieldSchema(name="supplier_address", label="Supplier Address",
                    description="Supplier's full postal address, all lines in document order, without the name."),
        FieldSchema(name="customer_name", label="Customer Name",
                    description="Name of the party being billed."),
        FieldSchema(name="customer_address", label="Customer Address",
                    description="Customer's full postal address, all lines in document order, without the name."),
        FieldSchema(name="supplier_gstin", label="Supplier GSTIN", data_type="string",
                    description="Supplier's GST registration number, if present."),
        FieldSchema(name="invoice_date", label="Invoice Date", data_type="date",
                    description="Date the invoice was issued."),
        FieldSchema(name="due_date", label="Due Date", data_type="date",
                    description="Payment due date, if stated."),
        FieldSchema(name="taxable_amount", label="Taxable Amount", data_type="currency",
                    description="Amount subject to tax, before taxes are added."),
        FieldSchema(name="cgst", label="CGST", data_type="currency",
                    description="Central GST amount, if applicable."),
        FieldSchema(name="sgst", label="SGST", data_type="currency",
                    description="State GST amount, if applicable."),
        FieldSchema(name="igst", label="IGST", data_type="currency",
                    description="Integrated GST amount, if applicable."),
        FieldSchema(name="total_amount", label="Total Amount", data_type="currency", required=True,
                    description="Final payable amount including taxes."),
        FieldSchema(name="currency", label="Currency", data_type="string",
                    description="ISO currency code or symbol used on the invoice."),
    ],
)

SCHEMA_CATALOG: dict[str, DocumentSchema] = {
    INVOICE_SCHEMA.document_type: INVOICE_SCHEMA,
}
