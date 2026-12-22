# PrivateDoc AI — MVP Starter

Local-first document intelligence starter for Windows + VS Code.

## Prerequisites
- Python 3.11+
- Node.js 20 LTS
- VS Code
- Ollama for Windows: https://ollama.com/download

Check in PowerShell: `python --version`, `node --version`, `npm --version`, `ollama --version`.

## 1. Start the local SLM
```powershell
ollama pull qwen2.5:3b
ollama serve
```
If Ollama is already running in the background, the serve command may say the port is occupied; that is okay. For a machine with more memory, evaluate `qwen2.5:7b`.

## 2. Start the backend (PowerShell terminal 1)
```powershell
cd backend
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```
If activation is blocked: `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`.

API docs: http://127.0.0.1:8000/docs

## 3. Start the frontend (PowerShell terminal 2)
```powershell
cd frontend
npm install
npm run dev
```
Open http://localhost:5173.

## First test
Upload a text-based PDF, DOCX or TXT and select **Analyze with local SLM**. Scanned PDFs and image OCR are not included yet. Uploaded files stay in `backend/storage` on this machine.

## API
- `GET /api/v1/health`
- `GET /api/v1/models/status`
- `GET /api/v1/schemas` — list built-in extraction schemas (currently `invoice`).
- `GET /api/v1/schemas/{document_type}` — fields available for a schema.
- `POST /api/v1/documents/upload`
- `POST /api/v1/documents/{document_id}/analyze` — legacy open-ended extraction (v0.1, unchanged).
- `POST /api/v1/documents/{document_id}/extract` — **v0.2** schema-driven, evidence-backed extraction. Body:
  ```json
  { "document_type": "invoice", "fields": ["invoice_number", "total_amount"] }
  ```
  Omit `fields` to extract every field defined by the schema. The response returns only the requested
  fields, each with `value`, `confidence`, `evidence` (quote + page), and a `validation_status` of
  `verified` (quote found on its page, ignoring whitespace, and containing the value),
  `partially_verified` (value is in the source but evidence is stitched, on the wrong page or partly
  wrong), `unverified` (value or evidence not traceable) or `unavailable` (no value found). This does
  not prove the value belongs to that field. `confidence` is an uncalibrated model estimate;
  `confidence_status` is `model_estimate`, `missing` or `invalid`. Issues are listed separately in
  `missing_fields` (required by the schema), `ambiguous_fields` and `validation_failures`.
  Reconciliation is skipped when GST components cannot explain a difference. For `invoice`
  document types, a deterministic Python/Decimal check reconciles `taxable_amount + cgst + sgst + igst`
  against `total_amount` and reports `validation.status` as `passed`, `failed` or `skipped` (when
  required amounts are missing) — the model never performs this arithmetic.

## v0.2 architecture
```
Upload -> Document Parser -> Schema Resolution -> SLM Extraction (schema-constrained)
       -> Evidence Validator -> Deterministic Financial Validation -> Structured JSON
```
Each stage is a separate module under `backend/app/services/`:
- `schema_service.py` — resolves/validates requested document types and fields.
- `extraction_service.py` — builds schema-aware prompts and parses model output (model-agnostic; the
  Ollama HTTP call itself lives in `ollama_service.call_chat`).
- `evidence_service.py` — checks evidence quotes against the correct source page.
- `financial_validation.py` — deterministic invoice reconciliation (no SLM involved).

Extraction schemas are defined with Pydantic in `backend/app/schemas/extraction.py` and cataloged in
`backend/app/schemas/catalog.py`. Add a new document type by adding a `DocumentSchema` there — no API
code changes required.

## Tests
```powershell
cd backend
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pytest -q
```
Tests cover schema resolution, evidence/page validation, deterministic financial reconciliation, and
the `/extract` API contract. The SLM call is mocked in API tests, so the suite does not require Ollama
to be running.

## Important
This is a development starter, not production-secure. Before processing real confidential documents, add authentication, malware scanning, encryption/key management, retention controls, tenant isolation and audit logging. Model-reported confidence is not calibrated. Evidence snippets are checked against extracted text but still require human review.

## Next increments
OCR for scans/images; XLSX parsing; frontend schema/field picker UI; more built-in schemas beyond
invoice; PostgreSQL; authentication and audit; background jobs; Docker and Kubernetes.
