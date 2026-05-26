# Enterprise RAG Intelligence Platform

A secure Retrieval-Augmented Generation (RAG) demo for querying enterprise documents with role-based access control, citation traces, audit logging, and a streaming web UI.

## Architecture

```text
datasets/
  pdf, csv, json, markdown sources + metadata ACLs
        |
        v
scripts/ingest_dataset.py
        |
        v
SQLite database: source_documents, document_chunks, audit_events
        |
        v
FastAPI backend
  /login        JWT demo authentication
  /sources      role-filtered source listing
  /query        grounded RAG response
  /query/stream Server-Sent Events response stream
  /audit        privileged audit view
  /metrics      Prometheus-style metrics
        |
        v
Next.js frontend
  role selector, streaming chat, citations, retrieval trace, denied-source summary
```

Core backend modules:

- `backend/main.py`: FastAPI app factory, CORS, rate limiting, metrics middleware, database lifecycle.
- `backend/api/routes.py`: HTTP endpoints for auth, sources, query, streaming, audit, and metrics.
- `backend/ingestion/`: file readers, chunking, metadata validation, and persistence.
- `backend/retrieval/service.py`: query routing, RBAC filtering, BM25 scoring, semantic scoring, reranking, and evidence trace generation.
- `backend/llm/`: grounded local answer generation plus optional OpenAI provider fallback.
- `backend/auth/`: demo users, password verification, and HMAC-signed JWT handling.
- `frontend/app/page.tsx`: browser console for role switching, streaming queries, citations, retrieval trace, and audit display.

## Setup

### Prerequisites

- Python 3.11+
- Node.js 20+
- npm

### Backend

From the repository root:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
```

Optional OpenAI-backed generation:

```powershell
$env:OPENAI_API_KEY="your-api-key"
$env:OPENAI_MODEL="gpt-4o"
```

If no OpenAI key is set, the backend uses the local grounded-answer provider.

### Frontend

```powershell
cd frontend
npm install
cd ..
```

The frontend reads the API base URL from `NEXT_PUBLIC_API_BASE_URL`. If unset, it uses `http://127.0.0.1:8000`.

## Run Commands

### Ingest the Dataset

```powershell
python scripts\ingest_dataset.py --dataset-root datasets --database-url "sqlite+aiosqlite:///./enterprise_rag.db"
```

This recreates indexed source and chunk rows from `datasets/metadata/sources.json` and the files under `datasets/`.

### Start the Backend

```powershell
uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

Health check:

```powershell
curl http://127.0.0.1:8000/health
```

### Start the Frontend

In a second terminal:

```powershell
cd frontend
npm run dev
```

Open:

```text
http://localhost:3000
```

### Run Tests

```powershell
pytest
```

### Query from PowerShell

Login:

```powershell
$login = Invoke-RestMethod `
  -Method Post `
  -Uri "http://127.0.0.1:8000/login" `
  -ContentType "application/json" `
  -Body '{"username":"sam","password":"demo-password"}'

$token = $login.access_token
```

Ask a question:

```powershell
Invoke-RestMethod `
  -Method Post `
  -Uri "http://127.0.0.1:8000/query" `
  -Headers @{ Authorization = "Bearer $token" } `
  -ContentType "application/json" `
  -Body '{"question":"Why did authentication fail after deployment?","top_k":4}'
```

## RBAC Explanation

The system enforces role-based access control at source and chunk level.

Demo users all use the password `demo-password`:

| Username | Role | Department |
| --- | --- | --- |
| `alice` | `employee` | operations |
| `hannah` | `hr` | hr |
| `frank` | `finance_manager` | finance |
| `sam` | `security_admin` | security |
| `erin` | `engineering_lead` | engineering |
| `eva` | `executive` | executive |
| `adam` | `auditor` | audit |

Each source in `datasets/metadata/sources.json` declares:

- `department`
- `sensitivity`
- `source_type`
- `allowed_roles`

RBAC is applied before retrieval scoring in `retrieve_authorized_evidence()`:

1. The authenticated user's JWT provides `username`, `role`, and `department`.
2. All chunks are loaded from SQLite.
3. Chunks whose `allowed_roles` include the user's role are eligible for retrieval.
4. Chunks the user cannot access are excluded from ranking and summarized in `denied_sources`.
5. `/sources` only returns sources visible to the current role.
6. `/audit` is restricted to `auditor`, `executive`, and `security_admin`.

This means unauthorized content is not passed to the answer generator. The final response can show that sources were denied, but it does not use denied source text as evidence.

## Retrieval Pipeline

1. **Ingestion**
   - Reads PDF, CSV, JSON, Markdown, and text files.
   - Validates metadata from `datasets/metadata/sources.json`.
   - Splits text into stable chunks of about 700 characters.
   - Stores source records, chunks, citation IDs, ACL metadata, character offsets, and sensitivity labels in SQLite.

2. **Authentication**
   - `/login` verifies a demo user and returns an HMAC-signed JWT.
   - Protected endpoints require `Authorization: Bearer <token>`.

3. **Query Routing**
   - The question is routed using keyword rules:
     - finance questions -> `finance`
     - authentication/security questions -> `security_logs`
     - compliance/deployment/incident questions -> `multi_source`
     - leave/policy/vacation questions -> `policy`
     - otherwise -> `general`

4. **Authorization Filter**
   - Retrieval first removes chunks outside the user's role.
   - Denied sources are returned as trace metadata.

5. **Scoring**
   - BM25 lexical matching scores authorized chunks.
   - A lightweight token cosine similarity produces a semantic-style score.
   - Route-aware reranking boosts sources that match the selected route.
   - Final evidence score:

```text
(0.42 * semantic_score) + (0.43 * bm25_score) + (0.15 * rerank_score)
```

6. **Grounded Answer Generation**
   - The local provider composes an answer only from selected authorized chunks.
   - If `OPENAI_API_KEY` is configured, the OpenAI provider is attempted first.
   - If OpenAI generation fails or grounding validation fails, the system falls back to the local provider or returns:

```text
Insufficient authorized information available.
```

7. **Citations, Trace, and Audit**
   - Every factual answer must include citation IDs like `[source_id#chunk-001]`.
   - Responses include citations, retrieval trace scores, denied-source summaries, confidence, provider, route, and audit ID.
   - Query and login events are recorded in `audit_events`.

## Limitations

- The retrieval implementation is intentionally lightweight and in-process; it does not use a production vector database.
- Semantic scoring is token cosine similarity, not real embedding search.
- Query routing is keyword based and can misroute ambiguous questions.
- Demo authentication uses hardcoded users and a shared demo password.
- JWT signing is implemented locally for the demo; production systems should use a mature identity provider and key management.
- SQLite is suitable for the demo, but production deployments should use a managed database and migrations.
- PDF extraction quality depends on embedded text; scanned PDFs are not OCR processed.
- The OpenAI provider is optional and only validates that returned answers cite supplied evidence; it does not add external knowledge.
- RBAC is role based only; there is no row-level ownership, clearance hierarchy, or attribute-based policy engine.

## Demo Queries

Use these in the frontend or `/query`.

| User | Expected Access Pattern | Query |
| --- | --- | --- |
| `alice` / employee | Can answer HR/operations policy-style questions, denied finance/security restricted content | `What is the leave policy?` |
| `frank` / finance_manager | Can access finance salary and revenue sources | `Show salary growth trends` |
| `sam` / security_admin | Can access security, engineering, operations, and audit-related security views | `Why did authentication fail after deployment?` |
| `erin` / engineering_lead | Can inspect deployment and security-related operational evidence | `What changed in the identity platform deployment?` |
| `eva` / executive | Broad access across executive, compliance, finance, security, and operations sources | `Did compliance incidents increase after deployment?` |
| `adam` / auditor | Broad audit/compliance visibility and audit endpoint access | `Which privileged access events should be reviewed?` |

Useful RBAC checks:

- Ask as `alice`: `Show salary growth trends`
  - Expected: finance sources are denied or unavailable to the answer.
- Ask as `frank`: `Why did authentication fail after deployment?`
  - Expected: security sources are denied or unavailable to the answer.
- Ask as `sam`: `Why did authentication fail after deployment?`
  - Expected: answer uses security/deployment evidence with citations.
