# API documentation

DocVerify AI has two APIs. Both are built with FastAPI, so the interactive OpenAPI docs are generated from
the code and are always up to date:

- Backend: http://localhost:8000/docs (used by the frontend)
- AI service: http://localhost:8001/docs (internal, only called by the backend)

## Authentication

1. `POST /api/auth/login` with email and password returns a JWT (valid for 60 minutes).
2. Every other request sends it as the header `Authorization: Bearer <token>`.
3. After 5 wrong passwords the account is locked for 15 minutes.

The role in the token decides what a user may do. A request with the wrong role gets `403`, a request
without a valid token `401`.

```bash
TOKEN=$(curl -s -X POST http://localhost:8000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"reviewer@example.com","password":"Review12345"}' | python3 -c "import sys,json;print(json.load(sys.stdin)['access_token'])")

curl -s http://localhost:8000/api/review/queue -H "Authorization: Bearer $TOKEN"
```

## Backend endpoints

### Health and authentication

| Method | Path | Role | Body | Description |
|---|---|---|---|---|
| GET | `/api/health` | - | | status of the backend, the database and the vector database |
| POST | `/api/auth/register` | - | `{email, full_name, password}` | create an applicant account (201) |
| POST | `/api/auth/login` | - | `{email, password}` | returns `{access_token, token_type, user}` |
| GET | `/api/auth/me` | any | | the logged-in user |

### Applicant

| Method | Path | Body | Description |
|---|---|---|---|
| GET | `/api/document-types` | | active document types (for the upload form) |
| GET | `/api/applications` | | own applications |
| POST | `/api/applications` | `{programme}` | create an application (status `draft`) |
| GET | `/api/applications/{id}` | | application with its documents and decisions. The AI result is not included for applicants |
| POST | `/api/applications/{id}/documents` | multipart: `file`, `document_type_id`, `notes` | upload a document (PDF, JPG, PNG, max 10 MB) |
| DELETE | `/api/documents/{id}` | | delete a document while the application can still be changed (204) |
| GET | `/api/documents/{id}/file` | | download the file (also reviewers and admins; their views are logged) |
| POST | `/api/applications/{id}/submit` | | submit; starts the AI verification in the background |

### Reviewer (reviewer and admin)

| Method | Path | Body / query | Description |
|---|---|---|---|
| GET | `/api/review/queue` | query: `status`, `programme`, `mine`, `sort` (`oldest`, `newest`, `ai` = problems first) | applications to review, with the latest AI result |
| POST | `/api/review/applications/{id}/start` | | assign the application to me, status `in_review` |
| POST | `/api/review/applications/{id}/decision` | `{decision, comment}`, decision = `accept`, `reject` or `request_documents` | final decision. A comment is required for reject / request documents, and always when the decision differs from the AI result (logged as `ai_override`) |
| POST | `/api/review/applications/{id}/verify` | | run the AI verification again (a new AI report is stored) |

### Admin

| Method | Path | Body / query | Description |
|---|---|---|---|
| GET | `/api/admin/users` | | all users |
| POST | `/api/admin/users` | `{email, full_name, password, role}` | create a reviewer or admin |
| PATCH | `/api/admin/users/{id}` | `{role?, is_active?}` | change role, deactivate |
| GET | `/api/admin/document-types` | | all document types |
| POST | `/api/admin/document-types` | `{name, description, is_required}` | add a document type |
| PATCH | `/api/admin/document-types/{id}` | | change a document type |
| GET | `/api/admin/audit-log` | query: `action`, `limit` (1-1000) | audit log, newest first |
| GET | `/api/admin/stats` | | numbers for the dashboard |
| GET | `/api/admin/ai/status` | | AI provider, model, embeddings, number of chunks |
| GET | `/api/admin/knowledge-base` | | files in the knowledge base |
| POST | `/api/admin/knowledge-base` | multipart: `file` | upload a rule document (indexed directly) |
| POST | `/api/admin/knowledge-base/reindex` | | rebuild the vector index |
| GET | `/api/admin/prompts` | | prompt templates, versions and which one is active |
| GET | `/api/admin/prompts/{name}/{version}` | | text of one prompt version |

## AI service endpoints (internal)

| Method | Path | Description |
|---|---|---|
| GET | `/health` | status, provider, model, embedding model, number of chunks |
| POST | `/verify-application` | verify all documents of an application, returns the report (result, confidence, checks with sources, fields, summary, model, prompt versions) |
| POST | `/extract` | only text extraction / OCR of one file (for debugging) |
| GET | `/search?q=...` | search the knowledge base (for debugging the retrieval) |
| GET / POST | `/knowledge-base` | list / upload rule documents |
| POST | `/knowledge-base/reindex` | rebuild the index |
| GET | `/prompts`, `/prompts/{name}/{version}` | prompt templates |

## Error format

Errors use the FastAPI format `{"detail": "message"}`, for example
`400 {"detail": "Only PDF, JPG and PNG files are allowed"}`. Validation errors (`422`) list the fields.
