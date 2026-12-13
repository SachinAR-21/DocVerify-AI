# Sprint 3

**Dates:** 13.12.2026
**Milestone:** Sprint 3

## Sprint planning

**Sprint goal:** Add the AI part to DocVerify AI. After an applicant submits, the system reads the documents,
checks them against a knowledge base with RAG and shows the reviewer a report with Verified / Needs review /
Rejected, a confidence score, explanations and the sources it used.

Decisions made in the planning:

- The AI part becomes a **separate service** (`ai-service`) with its own container, so the model and the
  prompts can be changed without touching the backend.
- **Text extraction:** `pypdf` for normal PDFs, **Tesseract OCR** for scans and photos.
- **LLM:** Claude through the Anthropic API, configurable with environment variables. Ollama as an option
  for an open-source model. An **offline rule-based mock** is used when no API key is set, so the tests,
  the CI pipeline and a demo work without costs.
- **Embeddings:** FastEmbed with `bge-small-en-v1.5`, which runs locally and is free. **Qdrant** as vector
  database (already in the Docker setup since Phase 2).
- **Knowledge base:** synthetic Markdown documents (admission rules, language requirements, grade conversion,
  recognized institutions, document templates, verification guidelines).
- **Prompts** as versioned files, structured JSON output, guardrails in the prompts and again in code.
- Dates, completeness and name comparisons are checked in **code**, not by the LLM, because code is more
  reliable for this.
- The AI result is only a recommendation and is **only shown to reviewers and admins**.

## Sprint backlog

| Issue | Title | Type |
|---|---|---|
| task | Text extraction with PDF parsing and OCR | task |
| task | AI service with a configurable LLM | task |
| task | RAG knowledge base with Qdrant | task |
| task | Versioned prompt templates and guardrails | task |
| task | AI results in the reviewer dashboard | task |
| task | RAG architecture and prompt documentation | task |
| #21 | US-21 Explainable verification report | story |
| #7 | US-07 Confidence score and reasons for flags | story |
| #11 | US-11 Consistency across all documents | story |
| #20 | US-20 Warning when the detected document type differs | story |
| #23 | US-23 Knowledge base documents | story |
| #24 | US-24 Prompt versions | story |
| #6 | US-06 Extracted data next to the document | story |
| #10 | US-10 Override an AI decision with a justification | story |

## Pull requests (planned order)

1. `docs/sprint-3-planning` - this plan
2. `feature/ai-service-setup` - AI service with text extraction, LLM providers, prompts, guardrails, sample documents
3. `feature/rag-pipeline` - knowledge base in Qdrant, retrieval and the verification pipeline
4. `feature/ai-backend-integration` - backend calls the AI service and stores the reports, end-to-end test in CI
5. `feature/ai-report-ui` - AI report for reviewers, knowledge base and prompts for admins
6. `docs/rag-architecture-and-prompts` - architecture description with diagrams, prompt documentation, README
7. `docs/sprint-3-review` - sprint review and retrospective
