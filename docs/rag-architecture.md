# RAG architecture

This page describes how DocVerify AI checks documents with OCR, an LLM and Retrieval-Augmented
Generation (RAG). The prompt templates are described in [prompts.md](prompts.md).

## Overview

The AI part is a **separate service** (`ai-service`, Python/FastAPI) with its own container. The backend
only sends the documents of an application to it and stores the report. Because of this, the model, the
embeddings and the prompts can be changed without touching the backend.

```mermaid
flowchart LR
    subgraph Browser
        A[Applicant] -->|upload + submit| FE
        R[Reviewer] -->|reads report, decides| FE
    end
    FE[Frontend<br/>React + nginx] -->|/api| BE[Backend<br/>FastAPI]
    BE --> DB[(PostgreSQL<br/>users, documents,<br/>AI reports, audit log)]
    BE -->|POST /verify-application<br/>documents + metadata| AI[AI service<br/>FastAPI]
    AI -->|text| OCR[pypdf / Tesseract OCR]
    AI -->|embeddings| EMB[FastEmbed<br/>bge-small-en-v1.5]
    AI -->|search + store chunks| VDB[(Qdrant<br/>vector database)]
    AI -->|prompts + context| LLM{{LLM<br/>Claude / Ollama / offline mock}}
    KB[/knowledge_base/*.md<br/>rules, templates, institutions,<br/>grade tables, language rules/] -->|ingest| AI
    P[/prompts/*.md<br/>versioned templates/] --> AI
```

| Part | Technology | Why |
|---|---|---|
| Text extraction | `pypdf` for digital PDFs, Tesseract OCR (with `pypdfium2`) for scans and photos | Digital PDFs are read exactly, OCR is only used when there is no text layer |
| LLM | Claude via the Anthropic API (default `claude-haiku-5-5`), or an open-source model in Ollama | Configurable with `LLM_PROVIDER`; an offline rule-based mock is used when no API key is set (tests, CI, demo) |
| Embeddings | FastEmbed with `BAAI/bge-small-en-v1.5` (384 dimensions, runs locally with ONNX) | Free, small (~70 MB), no data leaves the system. Fallback: hash embeddings if the model can not be downloaded |
| Vector database | Qdrant 1.12 (own container) | Simple REST API, persistent volume, already part of the Docker setup since Phase 2 |
| Prompts | Markdown files in `ai-service/prompts/<name>/<version>.md` | Versioned, readable, not hard-coded |

## 1. Building the knowledge base (ingestion)

```mermaid
flowchart LR
    F[knowledge_base/*.md, .txt, .pdf] --> T[extract text]
    T --> C[split into chunks<br/>by heading, max ~700 characters,<br/>100 characters overlap]
    C --> E[embed each chunk<br/>384-dim vector]
    E --> Q[(Qdrant collection<br/>knowledge_base)]
    C -. payload .-> Q
```

- The knowledge base contains six synthetic documents: admission rules, language requirements,
  grade conversion (modified Bavarian formula), recognized institutions, document templates and
  verification guidelines. All of them are invented for this project.
- Documents are split at their headings first, so a chunk is about one topic. Long sections are split
  again by paragraphs. Every chunk keeps its heading, so it still makes sense on its own.
- Each chunk is stored in Qdrant with the payload `source` (file name), `section` (heading) and `text`.
  Point ids are derived from file name and chunk number, so indexing the same file again replaces its chunks.
- The index is rebuilt at every start of the AI service (`REINDEX_ON_START`). Admins can upload new rule
  documents or rebuild the index in the web interface (Administration → Knowledge base).

## 2. Verifying an application

```mermaid
sequenceDiagram
    participant A as Applicant
    participant B as Backend
    participant S as AI service
    participant Q as Qdrant
    participant L as LLM
    A->>B: submit application
    B-->>A: "submitted" (AI check runs in the background)
    B->>S: POST /verify-application (all documents)
    loop every document
        S->>S: extract text (PDF text or OCR)
        S->>L: classify (prompt classify/v1)
        S->>L: extract fields as JSON (prompt extract/v1)
        S->>S: guardrail: remove values that are not in the text
        S->>Q: search rules for this document type (2-3 queries, top 4 each)
        Q-->>S: chunks with source ids S1, S2, ...
        S->>L: verify against the rules (prompt verify/v2)
        S->>S: guardrails + rule checks (dates, completeness, type)
    end
    S->>S: cross-document checks (name, date of birth)
    S->>L: summary for the reviewer (prompt report/v1)
    S-->>B: report: result, confidence, checks, sources, fields
    B->>B: store report + audit log (model, prompt versions)
```

### Retrieval

For every document type the service asks the knowledge base two or three questions, filled with the
extracted values. Examples:

| Document type | Queries |
|---|---|
| Language certificate | `minimum language test score requirement IELTS Academic`, `language certificate validity` |
| Degree certificate | `recognized institutions Northbridge University of Technology`, `degree requirements admission MSc Data Science` |
| Transcript | `grade conversion 10-point CGPA`, `recognized institutions ...`, `minimum grade ECTS` |

The results are merged (duplicates removed, at most 8 chunks) and numbered **S1, S2, ...**. The LLM gets
them as `CONTEXT` and has to cite these ids in its checks. The ids, file names and sections are shown to
the reviewer next to every check, so every finding can be traced back to a rule.

### Checks

| Check | Done by | Example |
|---|---|---|
| readability | rule in code | no text could be read from the scan |
| document type | LLM classifies, code compares | uploaded as transcript, but it is a degree certificate |
| completeness | rule in code | IELTS certificate without overall score |
| compliance | LLM with RAG context | IELTS 6.0 is below the minimum of 6.5 [S1] |
| authenticity | LLM with RAG context | overall band does not match the four band scores |
| validity / plausibility | rule in code | test older than 2 years, passport expired, date in the future |
| name / date of birth consistency | rule in code, across all documents | "Priya Ramanathan" on the transcript vs. "Priya Raman" |

Deterministic checks are done in code on purpose: dates and string comparisons are more reliable in
code than in an LLM, and they also work when the model is not available.

### Result

- **Verified**: all checks passed and the confidence is at least 0.75
- **Needs review**: something is unclear, a value is missing, a check failed or the model had an error
- **Rejected**: a rule from the knowledge base is clearly not met, or the document is expired

The application gets the worst result of its documents. If the cross-document checks fail, it is at least
"needs review". **The AI never decides alone**: the reviewer sees the result as a recommendation and makes
the decision. If the reviewer decides differently, a reason is required and the override is written to the
audit log (`ai_override`), so it can be used to improve the prompts in Phase 4.

## 3. Guardrails against hallucination

| Guardrail | Where |
|---|---|
| Prompts say: use only CONTEXT and DOCUMENT, return `null` / `unknown` if information is missing, JSON only | `prompts/*.md` |
| Extracted values that do not appear in the document text are removed (with a warning) | `guardrails.clean_fields` |
| Only the fixed statuses `passed`, `failed`, `unknown` are accepted | `guardrails.clean_checks` |
| Source ids that were not retrieved are removed | `guardrails.clean_checks` |
| Confidence is clamped to 0..1 | `guardrails.clamp` |
| "Verified" is only allowed when no check is unknown or failed and the confidence is high enough | `guardrails.final_result` |
| If the model fails or returns invalid JSON, the result is "needs review", never "verified" | `pipeline.py` |

The tests include a fake model that invents a score and a source id. The guardrails remove both and the
result becomes "needs review" (`ai-service/tests/test_pipeline.py`).

## 4. Traceability

Every AI report stored in the database contains the provider, the model, the embedding model, the prompt
versions and the knowledge base sources used. The audit log has one entry per AI run, for example:

```
ai_verification | result=rejected, model=claude-haiku-5-5, prompts: classify=v1, extract=v1, verify=v2, report=v1
```

## 5. Configuration

All settings are environment variables (see `.env.example`):

| Variable | Default | Meaning |
|---|---|---|
| `LLM_PROVIDER` | `auto` | `auto` (Claude if a key is set, else mock), `anthropic`, `ollama`, `mock` |
| `ANTHROPIC_API_KEY` | empty | API key for Claude. Never commit it, put it in `.env` |
| `LLM_MODEL` | `claude-haiku-5-5` | Claude model |
| `OLLAMA_URL`, `OLLAMA_MODEL` | `http://ollama:11434`, `llama3.1:8b` | open-source model (`docker compose --profile ollama up`) |
| `EMBEDDING_PROVIDER` | `fastembed` | `fastembed` or `hash` |
| `PROMPT_VERSIONS` | empty | override the active prompt versions, e.g. `verify=v1` |
| `TOP_K` | `4` | chunks per search query |

## 6. Limitations

- The knowledge base and all sample documents are synthetic. Real rules (e.g. anabin) would be much larger.
- The offline mock model only follows simple rules. It is meant for tests and demos without an API key.
- OCR quality depends on the scan. Blurry photos give little text and end as "needs review".
- Signs of manipulation in the image itself (edited pixels, fonts) are not checked, only the content.
- The quality of the AI checks is measured in Phase 4 with a labelled test dataset.
