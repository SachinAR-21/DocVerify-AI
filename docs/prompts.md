# Prompt templates

All prompts are stored as **versioned files** in [`ai-service/prompts/`](../ai-service/prompts), not in the code.
Each file has a short header (name, version, description), a `# system` part and a `# user` part.
Variables are written as `${name}` and filled in by the AI service.

```
ai-service/prompts/
├── manifest.yaml          active version of every prompt
├── classify/v1.md         which kind of document is this?
├── extract/v1.md          extract the fields as JSON
├── verify/v1.md           first version of the verification prompt
├── verify/v2.md           current version (stricter guardrails, example)
└── report/v1.md           summary of the whole application for the reviewer
```

The active versions are set in `manifest.yaml`. They can be changed for an experiment without changing any
file, with the environment variable `PROMPT_VERSIONS` (e.g. `PROMPT_VERSIONS=verify=v1`). Every AI report
stores the versions that produced it, and admins can read all versions in the web interface
(Administration → Prompts).

## Overview

| Prompt | Active | Input variables | Output (JSON) |
|---|---|---|---|
| [classify](../ai-service/prompts/classify/v1.md) | v1 | `text`, `types` | `{"document_type", "confidence", "reason"}` |
| [extract](../ai-service/prompts/extract/v1.md) | v1 | `document_type`, `fields`, `text` | `{"fields": {...}}` with `null` for missing values |
| [verify](../ai-service/prompts/verify/v2.md) | v2 | `programme`, `today`, `document_type`, `fields_json`, `notes`, `context`, `text` | `{"result", "confidence", "summary", "checks": [...]}` |
| [report](../ai-service/prompts/report/v1.md) | v1 | `programme`, `documents_json` | `{"summary", "key_issues"}` |

Document types for classification: `degree_certificate`, `transcript`, `language_certificate`,
`id_document`, `cv`, `other`. The fields for each type are defined in `ai-service/app/doc_types.py`.

## Structured output

All prompts ask for **JSON only** and show the exact format. The service:

1. takes the JSON object out of the answer, even if the model adds text around it,
2. validates it (allowed values, types, source ids),
3. treats invalid JSON or a failed request as an error, and the result becomes "needs review".

The JSON of the verify prompt (v2):

```json
{
  "result": "verified | needs_review | rejected",
  "confidence": 0.0,
  "summary": "1-2 sentences for the reviewer",
  "checks": [
    {"name": "compliance | authenticity", "status": "passed | failed | unknown",
     "explanation": "one or two sentences", "sources": ["S1"]}
  ]
}
```

## Guardrails in the prompts

- "Use ONLY the CONTEXT and the DOCUMENT. Do not use your own knowledge about rules, scores or institutions."
- "If a field is not in the document, use null. Never guess."
- "Only cite ids that appear in the CONTEXT."
- "If the CONTEXT does not contain the rule you need ... set the status to unknown."
- "verified only when all checks passed. In every other case answer needs_review."
- Temperature 0 for all calls, so the answers are as stable as possible.

The same rules are enforced again in code after the answer comes back (see
[rag-architecture.md](rag-architecture.md#3-guardrails-against-hallucination)), because a prompt alone can
not guarantee that the model follows it.

## Versions of the verify prompt

| Version | What changed | Why |
|---|---|---|
| v1 | Zero-shot: compare the document with the CONTEXT and return checks | First working version |
| v2 | Fixed check names, rules against hallucination, "cite only given ids", clear rules for verified / needs review / rejected, one short example (few-shot), completeness and dates moved to code | In v1 the check names and the results were not consistent, and the model sometimes marked documents as verified when a value was missing |

Both versions stay in the repository. In Phase 4 they are compared on the labelled test dataset
(accuracy, precision / recall, hallucination rate), and the results decide which version stays active.

## How to add a new version

1. Copy the current file, e.g. `verify/v2.md` → `verify/v3.md`, and change it.
2. Update the description in the header.
3. Try it without changing the default: `PROMPT_VERSIONS=verify=v3 docker compose up`.
4. If it is better, set it as active in `manifest.yaml`.
5. `pytest` in `ai-service` checks that every version loads and that all variables are filled.
