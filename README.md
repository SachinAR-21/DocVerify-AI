# DocVerify AI

Senior IT Project (MIT 5.2), Winter Semester 2026/27
Sachin Adihalli Ravigowda

[![CI](https://github.com/SachinAR-21/DocVerify-AI/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/SachinAR-21/DocVerify-AI/actions/workflows/ci.yml)

DocVerify AI is a web platform that helps organisations like universities or employers check documents that applicants upload, for example transcripts, language certificates or ID documents. The idea is that the system reads the documents with OCR and an LLM, checks them against the rules (using RAG) and gives the reviewer a report with the problems it found. The reviewer still makes the final decision.

## Video

**Project video (10-15 min):** https://mediadesignhochschule-my.sharepoint.com/:v:/g/personal/saravigowda_stud_mediadesign_de/IQD_ZGra4uyKTaqvqzCkVEdyAWcUIUVtf9u8xuB4r8qtNAc?e=4EGeyo

## Features

- Registration and login (JWT), three roles: Applicant, Reviewer, Admin
- Applicants upload documents (PDF, JPG, PNG) with a type and notes and submit their application
- **AI verification** after submitting: text extraction (PDF parsing and OCR), classification, field extraction,
  check against a knowledge base with RAG, and a report with **Verified / Needs review / Rejected**,
  confidence, explanations and cited sources
- Reviewers see the AI report next to the documents, can run the check again and make the final decision.
  If they decide differently from the AI they have to give a reason, which is logged
- Admins manage users, document types, the **knowledge base** (upload rule documents, rebuild the index),
  can read all **prompt versions** and see the audit log
- Evaluated with a labelled synthetic dataset (45 documents), see [Evaluation](#evaluation)
- Everything runs in Docker: frontend, backend, AI service, PostgreSQL and Qdrant

## System architecture

```mermaid
flowchart LR
    U[Browser<br/>Applicant / Reviewer / Admin] -->|HTTPS :8080| FE[Frontend<br/>React 18 + nginx]
    FE -->|/api, JWT| BE[Backend<br/>FastAPI :8000]
    BE -->|SQL| DB[(PostgreSQL 16<br/>users, applications,<br/>documents, decisions,<br/>AI reports, audit log)]
    BE -->|files| FS[/uploads volume/]
    BE -->|POST /verify-application| AI[AI service<br/>FastAPI :8001]
    AI --> OCR[pypdf + Tesseract OCR]
    AI --> EMB[FastEmbed<br/>bge-small-en-v1.5]
    AI -->|vectors| VDB[(Qdrant :6333<br/>knowledge base chunks)]
    AI -->|prompts + context| LLM{{LLM<br/>Claude API / Ollama /<br/>offline model}}
```

Every box is its own Docker container (except the LLM, which is an external API, a local Ollama or the
built-in offline model). The backend never talks to the LLM directly: all AI logic is in the AI service,
so the model, embeddings and prompts can be changed without touching the backend.

| Container | Responsibility |
|---|---|
| `frontend` | React single-page app, nginx serves it and forwards `/api` to the backend |
| `backend` | authentication, roles, applications, uploads, review decisions, audit log, calls the AI service |
| `ai-service` | OCR, classification, field extraction, RAG retrieval, verification, guardrails, report |
| `db` | PostgreSQL, all business data |
| `vectordb` | Qdrant, the embedded chunks of the knowledge base |

## Data model (ER diagram)

```mermaid
erDiagram
    USERS ||--o{ APPLICATIONS : "submits (applicant_id)"
    USERS ||--o{ APPLICATIONS : "reviews (reviewer_id)"
    APPLICATIONS ||--o{ DOCUMENTS : contains
    DOCUMENT_TYPES ||--o{ DOCUMENTS : "is type of"
    APPLICATIONS ||--o{ DECISIONS : has
    USERS ||--o{ DECISIONS : "makes (reviewer_id)"
    APPLICATIONS ||--o{ AI_REPORTS : has
    USERS ||--o{ AUDIT_LOG : "causes (user_id)"

    USERS {
        int id PK
        string email UK
        string full_name
        string password_hash "bcrypt"
        enum role "applicant | reviewer | admin"
        bool is_active
        int failed_logins
        datetime locked_until
        datetime created_at
    }
    APPLICATIONS {
        int id PK
        int applicant_id FK
        int reviewer_id FK "nullable"
        string programme
        enum status "draft | submitted | in_review | needs_documents | accepted | rejected"
        datetime created_at
        datetime updated_at
        datetime submitted_at
    }
    DOCUMENT_TYPES {
        int id PK
        string name UK
        string description
        bool is_required
        bool is_active
    }
    DOCUMENTS {
        int id PK
        int application_id FK
        int document_type_id FK
        string original_filename
        string stored_filename
        string content_type
        int size_bytes
        text notes
        enum status "uploaded | verified | needs_review | rejected"
        datetime uploaded_at
    }
    DECISIONS {
        int id PK
        int application_id FK
        int reviewer_id FK
        enum decision "accept | reject | request_documents"
        text comment
        datetime created_at
    }
    AI_REPORTS {
        int id PK
        int application_id FK
        string status "running | done | error"
        string result "verified | needs_review | rejected"
        float confidence
        text summary
        text report_json
        string provider
        string model
        string prompt_versions
        text error
        datetime created_at
        datetime finished_at
    }
    AUDIT_LOG {
        int id PK
        int user_id FK "nullable"
        string action
        string entity_type
        int entity_id
        text details
        datetime created_at
    }
```

An application can have several AI reports (one per run), so a re-check never overwrites the old result.
Each report stores the model and the prompt versions that produced it.

## AI and RAG pipeline

```mermaid
flowchart TB
    subgraph Ingestion [Knowledge base ingestion - at start / by admin]
        K[/knowledge_base/*.md<br/>admission rules, language rules,<br/>institutions, grade tables/] --> CH[split by heading<br/>max 700 chars, 100 overlap]
        CH --> EM1[embed 384-dim]
        EM1 --> Q[(Qdrant)]
    end
    subgraph Verify [Verification of one document]
        D[uploaded file] --> T[text: pypdf or<br/>Tesseract OCR]
        T --> C1[classify<br/>prompt classify/v1]
        C1 --> X[extract fields as JSON<br/>prompt extract/v1]
        X --> G1[guardrail: drop values<br/>not found in the text]
        G1 --> R[retrieve rules<br/>2-3 queries, top-k 4]
        Q --> R
        R --> V[verify against rules<br/>prompt verify/v2, cite S1, S2...]
        V --> G2[guardrails + rule checks<br/>dates, completeness, totals,<br/>invented sources removed]
    end
    G2 --> XD[cross-document checks<br/>name, date of birth]
    XD --> RP[summary for the reviewer<br/>prompt report/v1]
    RP --> OUT[Verified / Needs review / Rejected<br/>+ confidence, checks, sources]
    OUT --> HR[Reviewer makes the final decision]
```

The AI never makes the final decision: it gives a recommendation with the rules it is based on, and the
reviewer decides. More detail: [docs/rag-architecture.md](docs/rag-architecture.md) and
[docs/prompts.md](docs/prompts.md).

## Tech stack

| Part | Technology |
|---|---|
| Frontend | React 18 + Vite, served by nginx |
| Backend | Python 3.12, FastAPI, SQLAlchemy |
| AI service | Python 3.12, FastAPI, pypdf + Tesseract OCR, Claude (Anthropic API) / Ollama, FastEmbed |
| Database | PostgreSQL 16 |
| Vector database | Qdrant |
| CI | GitHub Actions |

## Getting started

You only need [Docker Desktop](https://www.docker.com/products/docker-desktop/).

```bash
git clone https://github.com/SachinAR-21/DocVerify-AI.git
cd DocVerify-AI
docker compose up --build
```

The first start takes a few minutes (images are built, the embedding model ~70 MB is downloaded).
Then open http://localhost:8080

Demo accounts (created on the first start):

| Role | Email | Password |
|---|---|---|
| Admin | admin@example.com | Admin12345 |
| Reviewer | reviewer@example.com | Review12345 |

Applicants register themselves on the login page.

### Using Claude for the AI check

Without an API key the system uses an **offline rule-based model**, so everything works out of the box,
but the checks are simple. To use Claude, create a `.env` file and add your key:

```bash
cp .env.example .env
# open .env and set ANTHROPIC_API_KEY=...
docker compose up --build
```

The model in use is shown in Administration → Knowledge base. Sample documents to try the AI check are in
[`samples/`](samples) (all synthetic, see the list below).

| Sample | Expected AI result |
|---|---|
| `degree_valid.pdf`, `transcript_valid.pdf`, `ielts_valid.pdf`, `passport_sample.pdf` | Verified |
| `ielts_low_score.pdf` | Rejected (IELTS 6.0 < 6.5) |
| `ielts_expired.pdf` | Rejected (older than 2 years) |
| `passport_expired.pdf` | Rejected (expired) |
| `degree_unrecognized.pdf` | Rejected (institution not recognized) |
| `transcript_name_mismatch.pdf` | Needs review (name differs from the other documents) |
| `degree_scan.png` | Image without text layer, read with OCR |

Other URLs:
- API docs (Swagger): http://localhost:8000/docs
- Health check: http://localhost:8000/api/health
- Qdrant dashboard: http://localhost:6333/dashboard
- AI service (Swagger): http://localhost:8001/docs

To change passwords or the secret key, copy `.env.example` to `.env` and edit it before starting. Stop everything with `docker compose down` (add `-v` to also delete the data).

## API documentation

Interactive docs (Swagger / OpenAPI) are generated by FastAPI: http://localhost:8000/docs (backend) and
http://localhost:8001/docs (AI service). The full list with roles and examples is in
[docs/api.md](docs/api.md). Overview of the backend API:

| Area | Endpoints | Who |
|---|---|---|
| Auth | `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me` | everyone |
| Applications | `GET/POST /api/applications`, `GET /api/applications/{id}`, `POST /api/applications/{id}/submit` | applicant |
| Documents | `POST /api/applications/{id}/documents`, `DELETE /api/documents/{id}`, `GET /api/documents/{id}/file` | applicant (file: also staff) |
| Review | `GET /api/review/queue`, `POST /api/review/applications/{id}/start`, `/decision`, `/verify` | reviewer, admin |
| Admin | users, document types, audit log, stats, AI status, knowledge base, prompts under `/api/admin/...` | admin |
| Health | `GET /api/health` | everyone |

All endpoints except register, login and health need the header `Authorization: Bearer <token>`.

## Development without Docker

Backend (uses SQLite by default):

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload
```

Frontend (in a second terminal, forwards `/api` to port 8000):

```bash
cd frontend
npm install
npm run dev
```

Then open http://localhost:5173

## Tests and linting

```bash
# backend
cd backend
ruff check . && ruff format --check .
pytest

# AI service (runs offline: mock model, Qdrant in memory)
cd ai-service
ruff check . && ruff format --check .
pytest

# frontend
cd frontend
npm run lint
npm test
```

The browser tests (Playwright) need the running system: `docker compose up`, then
`cd frontend && npx playwright install chromium && npm run e2e`.

## CI/CD

```mermaid
flowchart LR
    P[push / pull request] --> B[Backend<br/>ruff + pytest on PostgreSQL]
    P --> F[Frontend<br/>eslint + vitest + build]
    P --> A[AI service<br/>ruff + pytest + regression<br/>on the labelled dataset]
    B --> D[Docker<br/>build all images, start the system,<br/>health checks, smoke test,<br/>Playwright browser tests]
    F --> D
    A --> D
    D --> M{all 4 green?}
    M -->|yes| MG[merge into main allowed]
    M -->|no| X[merge blocked]
```

- Workflow: [.github/workflows/ci.yml](.github/workflows/ci.yml), runs on every push and pull request
- `main` is protected: a pull request can only be merged when all four jobs are green
- The pipeline uses the offline model and hash embeddings, so it needs no API key and no secrets
- If the browser tests fail, the Playwright report is uploaded as an artifact
- Delivery: the whole system is started from the same `docker-compose.yml` that CI tests, so a green
  pipeline means the system starts and works end to end

## Evaluation

The AI was measured on a labelled dataset of 45 synthetic documents (valid, invalid, expired, inconsistent,
manipulated, wrong type, scans) and 9 applications, see [evaluation/](evaluation) and the
[results](evaluation/results/summary.md). Results with the offline model:

| | Accuracy | Precision | Recall | F1 | Field extraction | Manipulated detected |
|---|---|---|---|---|---|---|
| Phase 3 system | 84.4 % | 100 % | 68.4 % | 0.813 | 98.2 % | 0 / 5 |
| after improvements | 95.6 % | 100 % | 89.5 % | 0.944 | 100 % | 5 / 5 |

```bash
python evaluation/run_eval.py --name my_run --llm mock      # run the evaluation
python evaluation/compare.py                                # update the comparison tables
bash evaluation/run_on_mac.sh                               # with a local open-source LLM (Ollama)
```

## Project structure

```
backend/     FastAPI app (app/routers = API endpoints, tests = pytest tests)
ai-service/  AI service (app = code, prompts = prompt templates, knowledge_base = RAG documents)
frontend/    React app (src/pages = pages, src/test = vitest tests, e2e = Playwright tests)
samples/     synthetic test documents
scripts/     end-to-end smoke test
evaluation/  labelled test dataset, evaluation script, results
docs/        product definition, architecture, API, sprints, usability test
docker-compose.yml
.github/workflows/ci.yml
```

## How I work

- `main` is protected: changes only go in through pull requests and the CI has to be green
- Every feature gets its own branch (`feature/...`, `docs/...`, `chore/...`)
- Pull requests are linked to the issues on the project board
- Work is planned in sprints, see [docs/sprints](docs/sprints/README.md)

Project board: https://github.com/users/SachinAR-21/projects/1

## Documentation

Phase 1 (product definition):
- [Motivation](docs/motivation.md)
- [Product Vision](docs/vision.md)
- [Personas](docs/personas.md)
- [Scenarios](docs/scenarios.md)
- [Features (MoSCoW)](docs/features.md)
- [Product Definition Document (PDF)](docs/Product_Definition_Document_DocVerify_AI.pdf)

Phase 2 (implementation):
- [Sprint process](docs/sprints/README.md)
- [Sprint 1](docs/sprints/sprint-1.md)
- [Sprint 2](docs/sprints/sprint-2.md)

Phase 3 (AI integration):
- [RAG architecture](docs/rag-architecture.md)
- [Prompt templates](docs/prompts.md) (files in [ai-service/prompts](ai-service/prompts))
- [Sprint 3](docs/sprints/sprint-3.md)

Phase 4 (evaluation and testing):
- [Evaluation results](evaluation/results/summary.md)
- [Usability test plan](docs/usability/test-plan.md) and [results](docs/usability/results.md)
- [Sprint 4](docs/sprints/sprint-4.md)

Phase 5 (final documentation):
- [API documentation](docs/api.md)
- [Sprint 5](docs/sprints/sprint-5.md)
