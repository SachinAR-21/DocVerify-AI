# DocVerify AI

Senior IT Project (MIT 5.2), Winter Semester 2026/27
Sachin Adihalli Ravigowda

[![CI](https://github.com/SachinAR-21/DocVerify-AI/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/SachinAR-21/DocVerify-AI/actions/workflows/ci.yml)

DocVerify AI is a web platform that helps organisations like universities or employers check documents that applicants upload, for example transcripts, language certificates or ID documents. The idea is that the system reads the documents with OCR and an LLM, checks them against the rules (using RAG) and gives the reviewer a report with the problems it found. The reviewer still makes the final decision.

## Current state (Phase 3)

The core platform (Phase 2) and the AI verification (Phase 3) work.

- Registration and login (JWT), three roles: Applicant, Reviewer, Admin
- Applicants upload documents (PDF, JPG, PNG) with a type and notes and submit their application
- **AI verification** after submitting: text extraction (PDF parsing and OCR), classification, field extraction,
  check against a knowledge base with RAG, and a report with **Verified / Needs review / Rejected**,
  confidence, explanations and cited sources
- Reviewers see the AI report next to the documents, can run the check again and make the final decision.
  If they decide differently from the AI they have to give a reason, which is logged
- Admins manage users, document types, the **knowledge base** (upload rule documents, rebuild the index),
  can read all **prompt versions** and see the audit log
- Everything runs in Docker: frontend, backend, AI service, PostgreSQL and Qdrant

How the AI part works: [docs/rag-architecture.md](docs/rag-architecture.md) and [docs/prompts.md](docs/prompts.md).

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

The same checks run in GitHub Actions on every push and pull request (see `.github/workflows/ci.yml`). The pipeline also builds all Docker images, starts the system with docker compose, checks that every service answers and runs an end-to-end test (`scripts/smoke_test.py`): upload the sample documents, submit, wait for the AI check and check the result.

## Project structure

```
backend/     FastAPI app (app/routers = API endpoints, tests = pytest tests)
ai-service/  AI service (app = code, prompts = prompt templates, knowledge_base = RAG documents)
frontend/    React app (src/pages = pages, src/test = vitest tests)
samples/     synthetic test documents
scripts/     end-to-end smoke test
docs/        Phase 1 product definition and sprint documentation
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
