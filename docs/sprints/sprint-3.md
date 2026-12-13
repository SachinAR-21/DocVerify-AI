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

## Sprint review

**Sprint goal reached:** yes.

What was done:

- New container `ai-service` (FastAPI) with:
  - text extraction with `pypdf`, and OCR with Tesseract for images and scanned PDFs
  - LLM providers for Claude, Ollama and an offline mock, chosen with `LLM_PROVIDER`
  - knowledge base: 6 synthetic documents, split into 28 chunks, embedded and stored in Qdrant
  - verification pipeline: classify → extract fields → retrieve rules → verify → rule checks → guardrails
  - 4 prompt templates as versioned files (verify in two versions), JSON output, guardrails
  - 42 tests, including a fake model that invents values and sources to test the guardrails
- Backend: the AI check starts automatically after submitting and runs in the background. The report is stored
  with the model and prompt versions. Reviewers can run it again. Overriding the AI result needs a reason and
  is written to the audit log. Applicants never see the AI result (US-07, US-10, US-11, US-21).
- Frontend: AI report with result, confidence, checks, cited sources and extracted fields (US-06, US-21);
  AI result column and "problems first" sorting in the queue; admin pages for the knowledge base and the
  prompt versions (US-23, US-24).
- 11 synthetic sample documents with known expected results, used in the tests and the demo.
- CI: new AI service job (with Tesseract) and an end-to-end test that uploads the sample documents through the
  running Docker setup and waits for the AI result.
- Documentation: [RAG architecture](../rag-architecture.md) with diagrams and [prompt templates](../prompts.md).

Not finished / moved:

- US-22 AI chat assistant for reviewers is not part of this phase.
- US-24: prompt versions can be read in the web interface, but the active version is still changed in
  `manifest.yaml` or with `PROMPT_VERSIONS`, not with a button.
- US-06: clicking a field does not highlight it in the document yet.
- Measuring the AI quality (accuracy, precision / recall, hallucination rate) and comparing prompt v1 with v2
  is planned for Phase 4.

## Sprint retrospective

**What went well**

- Keeping the AI in its own service made testing easy: all AI tests run offline with Qdrant in memory and
  the mock model, so they are fast and do not need an API key.
- The sample documents with known expected results were useful at every step and will be reused as the
  start of the test dataset in Phase 4.

**What did not go well**

- The embedding model could not be downloaded in one environment. I added a fallback to simple hash
  embeddings, so the service still starts, and the CI uses the fallback on purpose.
- The test with the "hallucinating" fake model showed that a document could still be marked as verified
  when an important value was missing. Completeness is now checked in code instead of by the LLM.
- A test for uploading knowledge base files wrote into the real `knowledge_base` folder. The tests now use a
  temporary copy.
- The first summary counted the cross-document check as an extra document ("2 of 5 documents").

**For the next phase**

- Build the labelled test dataset early and measure the AI checks with real metrics.
- Compare the prompt versions with a real model, not only with the mock.
