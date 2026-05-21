# Extracto

LLM-powered invoice extraction API with a built-in evaluation suite. Upload invoices (PDF, image, or text), get back structured data — vendor, dates, amounts, line items — extracted by Claude or GPT via [instructor](https://github.com/jxnl/instructor). Then measure accuracy with quantified, per-field metrics against labeled ground truth.

## Architecture

```
                   ┌──────────────────────────────────────────────────────┐
                   │                      Extracto                       │
                   │                                                      │
  Upload ─────────►│  FastAPI ──── Celery Worker                         │
  (PDF/IMG/TXT)    │    │              │                                  │
                   │    │         1. Download from MinIO                  │
  GET result ─────►│    │         2. Extract text (PyMuPDF / Tesseract)   │
                   │    │         3. LLM extraction (instructor)          │
                   │    │         4. Persist structured data              │
                   │    ▼              ▼                                  │
                   │  ┌─────┐    ┌──────────┐    ┌─────┐                 │
                   │  │Redis │    │PostgreSQL│    │MinIO│                 │
                   │  │      │    │          │    │(S3) │                 │
                   │  └─────┘    └──────────┘    └─────┘                 │
                   └──────────────────────────────────────────────────────┘
```

| Component | Role |
|---|---|
| **FastAPI API** | REST endpoints, auth, rate limiting |
| **Celery Worker** | Async extraction + evaluation (2 queues: `extractions`, `evaluations`) |
| **PostgreSQL 16** | Extractions, line items, ground truths, eval runs, API keys |
| **Redis 7** | Celery broker/backend, rate limiting |
| **MinIO** | S3-compatible object storage for uploaded files |

## Features

### Extraction
- **Multi-format input** — PDF (PyMuPDF text extraction + Tesseract OCR fallback for scanned docs), images (PNG/JPEG/TIFF via Tesseract), plain text
- **Structured output via instructor** — Pydantic schema constrains the LLM to return exactly the fields defined in `InvoiceData`. No regex, no JSON parsing code.
- **Multi-provider** — Anthropic (Claude) and OpenAI (GPT) with runtime provider/model selection per request
- **Per-field confidence scores** — the LLM reports confidence (0.0-1.0) for each extracted field
- **12 extracted fields** — vendor name, invoice number, dates, currency, subtotal, tax, total, payment terms, addresses, buyer name
- **Line items** — description, quantity, unit price, amount per item
- **Async processing** — upload returns `202 Accepted`, worker processes in background

### Evaluation Suite
- **Ground truth management** — upload labeled invoices with known-correct fields
- **Automated eval runs** — run extraction against the full ground truth dataset with any provider/model
- **Per-field scoring** with strategy-appropriate comparison:
  - Strings (vendor name, addresses): fuzzy match via `SequenceMatcher` (85% threshold)
  - Numbers (amounts): within 1% tolerance
  - Dates: exact match after normalization
  - Currency/invoice number: exact match (case-insensitive)
  - Line items: order-independent F1 over matched descriptions
- **Aggregate metrics** — accuracy, precision, recall, F1 score, avg latency, per-field breakdown

### Infrastructure
- **API key auth** — SHA-256 hashed keys with `ex_ns_` prefix, rate limited per key
- **Rate limiting** — sliding window via Redis sorted sets
- **File deduplication** — SHA-256 content checksums
- **Structured logging** — JSON via structlog
- **Langfuse integration** — optional LLM observability (configured but not required)

## Tech Stack

| Layer | Technology |
|---|---|
| API framework | FastAPI, Uvicorn, Pydantic v2 |
| LLM integration | instructor (structured output), Anthropic SDK, OpenAI SDK |
| Database | PostgreSQL 16, asyncpg (async), psycopg (sync worker) |
| Task queue | Celery 5 with Redis broker |
| Object storage | MinIO (S3-compatible) |
| ORM / migrations | SQLAlchemy 2.0 (async), Alembic |
| PDF extraction | PyMuPDF (fitz) |
| OCR | Tesseract (via pytesseract + Pillow) |
| Auth | API key hashing (SHA-256), admin key for eval endpoints |
| Serialization | orjson |
| Logging | structlog |
| Observability | Langfuse (optional) |
| Testing | pytest, pytest-asyncio |

## Quickstart

### Prerequisites

- Docker and Docker Compose
- Ports `5434`, `6381`, `8001`, `9000`, `9001` available
- An Anthropic API key (or OpenAI key)

### 1. Configure environment

```bash
cp .env.example .env
```

Edit `.env` and set your LLM API key:

```
EXTRACTO_ANTHROPIC_API_KEY=sk-ant-your-real-key
```

Langfuse keys are optional — leave as placeholders if not using observability.

### 2. Start services

```bash
docker compose --env-file .env up --build -d
```

5 containers: PostgreSQL, Redis, MinIO, API (port 8001), Worker.

### 3. Run migrations

```bash
docker compose exec api alembic upgrade head
```

Creates 6 tables: `api_keys`, `extractions`, `line_items`, `ground_truths`, `eval_runs`, `eval_results`.

### 4. Verify

```bash
curl http://localhost:8001/health
```

Interactive API docs: **http://localhost:8001/docs**

MinIO console: **http://localhost:9001** (login: `minioadmin` / `minioadmin`)

## API Usage

### Create an API key (admin)

```bash
curl -X POST http://localhost:8001/api-keys \
  -H "X-API-Key: ex_admin_change_me_in_production" \
  -H "Content-Type: application/json" \
  -d '{"label": "dev-key"}'
```

Save the `raw_key` — starts with `ex_ns_`, shown only once.

### Extract an invoice

```bash
curl -X POST http://localhost:8001/extract \
  -H "X-API-Key: ex_ns_YOUR_KEY" \
  -F "file=@invoice.pdf"
```

Optional: override provider and model per request:

```bash
curl -X POST http://localhost:8001/extract \
  -H "X-API-Key: ex_ns_YOUR_KEY" \
  -F "file=@invoice.pdf" \
  -F "provider=openai" \
  -F "model=gpt-4o"
```

Returns `202 Accepted` with a `public_id`. The worker pipeline:
1. Downloads file from MinIO
2. Extracts text (PyMuPDF for PDFs, Tesseract OCR for images/scanned PDFs)
3. Sends text to the LLM via instructor with the `InvoiceData` Pydantic schema
4. Persists all structured fields + line items + LLM metadata

### Check extraction result

```bash
# Full result with all fields and line items
curl http://localhost:8001/extractions/{public_id} \
  -H "X-API-Key: ex_ns_YOUR_KEY"

# List all extractions
curl http://localhost:8001/extractions \
  -H "X-API-Key: ex_ns_YOUR_KEY"
```

### Evaluation workflow

```bash
# 1. Upload labeled ground truth (admin)
curl -X POST http://localhost:8001/ground-truths \
  -H "X-API-Key: ex_admin_change_me_in_production" \
  -F "file=@labeled-invoice.pdf" \
  -F 'label=invoice-001' \
  -F 'expected_fields={"vendor_name":"Acme Corp","total_amount":99.99,"currency":"USD"}' \
  -F 'expected_line_items=[]'

# 2. Start an eval run (admin)
curl -X POST http://localhost:8001/evaluate \
  -H "X-API-Key: ex_admin_change_me_in_production" \
  -H "Content-Type: application/json" \
  -d '{"name": "claude-baseline", "provider": "anthropic", "model": "claude-sonnet-4-20250514"}'

# 3. Check aggregate metrics
curl http://localhost:8001/evaluate/{run_id} \
  -H "X-API-Key: ex_admin_change_me_in_production"

# 4. Per-sample breakdown
curl http://localhost:8001/evaluate/{run_id}/results \
  -H "X-API-Key: ex_admin_change_me_in_production"
```

## API Endpoints

### API Keys (admin key required)

| Method | Path | Description |
|---|---|---|
| `POST` | `/api-keys` | Create API key |
| `GET` | `/api-keys` | List all keys (prefix only) |
| `DELETE` | `/api-keys/{prefix}` | Revoke key |

### Extractions (API key required)

| Method | Path | Description |
|---|---|---|
| `POST` | `/extract` | Upload file for extraction (202 async) |
| `GET` | `/extractions` | List extractions (paginated) |
| `GET` | `/extractions/{id}` | Full extraction result |
| `DELETE` | `/extractions/{id}` | Delete extraction |

### Evaluation (admin key required)

| Method | Path | Description |
|---|---|---|
| `POST` | `/ground-truths` | Upload labeled ground truth |
| `GET` | `/ground-truths` | List ground truths |
| `POST` | `/evaluate` | Start eval run (202 async) |
| `GET` | `/evaluate` | List eval runs |
| `GET` | `/evaluate/{id}` | Eval run with aggregate metrics |
| `GET` | `/evaluate/{id}/results` | Per-sample results |

### Health

| Method | Path | Description |
|---|---|---|
| `GET` | `/health` | Liveness/readiness probe |

## Extracted Fields

| Field | Type | Scoring Strategy |
|---|---|---|
| `vendor_name` | string | Fuzzy match (SequenceMatcher, 85% threshold) |
| `invoice_number` | string | Exact match (case-insensitive) |
| `invoice_date` | string (ISO) | Exact match after normalization |
| `due_date` | string (ISO) | Exact match after normalization |
| `currency` | string (ISO 4217) | Exact match (case-insensitive) |
| `subtotal` | numeric | Within 1% tolerance |
| `tax_amount` | numeric | Within 1% tolerance |
| `total_amount` | numeric | Within 1% tolerance |
| `payment_terms` | string | Fuzzy match |
| `vendor_address` | string | Fuzzy match |
| `buyer_name` | string | Fuzzy match |
| `buyer_address` | string | Fuzzy match |
| `line_items[]` | array | F1 score over matched descriptions |

## Project Structure

```
extracto/
├── api/                        # FastAPI application
│   ├── app.py                  # App factory, lifespan, exception handlers
│   ├── deps.py                 # DI: sessions, auth, rate limiting
│   └── routes/
│       ├── health.py           # GET /health
│       ├── api_keys.py         # API key CRUD (admin)
│       ├── extractions.py      # Upload + retrieval
│       └── evaluation.py       # Ground truth + eval runs
├── core/                       # Cross-cutting concerns
│   ├── config.py               # Pydantic settings (EXTRACTO_ prefix)
│   ├── db.py                   # Async + sync engine factories
│   ├── redis.py                # Redis pool lifecycle
│   ├── logging.py              # structlog configuration
│   ├── exceptions.py           # Domain exception hierarchy
│   ├── security.py             # API key gen/hash/verify (ex_ns_ prefix)
│   └── storage.py              # MinIO client (upload/download)
├── models/                     # SQLAlchemy ORM models
│   ├── base.py                 # Declarative base + TimestampMixin
│   ├── api_key.py              # ApiKey
│   ├── extraction.py           # Extraction, LineItem
│   └── evaluation.py           # GroundTruth, EvalRun, EvalResult
├── schemas/                    # Pydantic schemas
│   ├── common.py               # OrmBase, PaginatedResponse[T], ErrorResponse
│   ├── extraction.py           # InvoiceData (LLM target), ExtractionRead
│   └── evaluation.py           # GroundTruthRead, EvalRunRead, FieldMetric
├── repositories/               # Data access layer
│   ├── extraction.py           # Extraction queries
│   ├── evaluation.py           # Ground truth + eval run queries
│   └── api_key.py              # API key lookup by hash
├── services/
│   ├── extraction/
│   │   ├── text_extractor.py   # PDF/image/text → raw text
│   │   └── providers.py        # Anthropic + OpenAI via instructor
│   └── evaluation/
│       ├── scorer.py           # Per-field scoring (fuzzy/numeric/exact/date)
│       └── runner.py           # Eval run orchestration
├── worker/                     # Celery background tasks
│   ├── celery_app.py           # Celery config (queues: extractions, evaluations)
│   ├── signals.py              # Worker startup: init MinIO
│   └── tasks/
│       ├── extract.py          # Download → extract text → LLM → persist
│       └── run_eval.py         # Run eval suite against ground truth
└── cli.py                      # Click CLI: run_api, run_worker
```

## Database Schema

```
api_keys
  key_hash (indexed)
  key_prefix, label
  rate_limit_rpm

extractions
  public_id (UUID, unique)
  original_filename, mime_type, storage_key
  status (pending → processing → completed / failed)
  vendor_name, invoice_number, invoice_date, due_date
  currency, subtotal, tax_amount, total_amount
  payment_terms, vendor_address, buyer_name, buyer_address
  field_confidences (JSONB)
  provider, model, prompt_tokens, completion_tokens, latency_ms
  │
  └── line_items
        description, quantity, unit_price, amount

ground_truths
  label, storage_key, checksum_sha256 (unique)
  expected_fields (JSONB)
  expected_line_items (JSONB)

eval_runs
  name, provider, model, status
  accuracy, precision, recall, f1_score
  avg_latency_ms, total_cost_usd
  field_metrics (JSONB)
  │
  └── eval_results
        ground_truth_id (FK)
        extraction_id (FK, nullable)
        field_scores (JSONB)
        line_items_score, overall_score
```

## Configuration

All settings via environment variables with `EXTRACTO_` prefix:

| Variable | Default | Description |
|---|---|---|
| `EXTRACTO_DB_HOST` | — | PostgreSQL host |
| `EXTRACTO_DB_PORT` | `5432` | PostgreSQL port |
| `EXTRACTO_DB_NAME` | `extracto` | Database name |
| `EXTRACTO_DB_USER` | — | Database user |
| `EXTRACTO_DB_PASSWORD` | — | Database password |
| `EXTRACTO_REDIS_URL` | `redis://redis:6379/0` | Redis URL |
| `EXTRACTO_CELERY_BROKER_URL` | `redis://redis:6379/1` | Celery broker |
| `EXTRACTO_ANTHROPIC_API_KEY` | — | Anthropic API key |
| `EXTRACTO_OPENAI_API_KEY` | — | OpenAI API key |
| `EXTRACTO_DEFAULT_PROVIDER` | `anthropic` | Default LLM provider |
| `EXTRACTO_DEFAULT_MODEL` | `claude-sonnet-4-20250514` | Default model |
| `EXTRACTO_LLM_TEMPERATURE` | `0.0` | LLM temperature |
| `EXTRACTO_LLM_MAX_RETRIES` | `3` | instructor retry count |
| `EXTRACTO_MINIO_ENDPOINT` | `minio:9000` | MinIO endpoint |
| `EXTRACTO_MINIO_ACCESS_KEY` | `minioadmin` | MinIO access key |
| `EXTRACTO_MINIO_SECRET_KEY` | `minioadmin` | MinIO secret key |
| `EXTRACTO_MINIO_BUCKET` | `extracto-documents` | Storage bucket |
| `EXTRACTO_ADMIN_API_KEY` | — | Admin key for eval/key management |
| `EXTRACTO_CORS_ORIGINS` | `*` | Allowed CORS origins |
| `EXTRACTO_MAX_UPLOAD_MB` | `20` | Max upload size |

## Development

```bash
# Unit tests (no Docker needed)
make test-unit

# Full test suite (requires Docker)
make test

# Lint + format
make lint
make fmt

# Tail logs
make logs

# Open psql
make psql
```

## Docker Services

| Service | Image | Port | Health Check |
|---|---|---|---|
| `db` | `postgres:16-alpine` | `5434:5432` | `pg_isready` |
| `redis` | `redis:7-alpine` | `6381:6379` | `redis-cli ping` |
| `minio` | `minio/minio:latest` | `9000:9000`, `9001:9001` | `mc ready local` |
| `api` | Custom (Python 3.12-slim + Tesseract) | `8001:8000` | — |
| `worker` | Custom (Python 3.12-slim + Tesseract) | — | — |

## License

MIT
