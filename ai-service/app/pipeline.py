"""The verification pipeline for one application.

For every document:  extract text -> classify -> extract fields -> retrieve rules (RAG) -> verify
                     -> deterministic checks -> guardrails
For the application:  cross-document consistency -> overall result -> summary for the reviewer
"""

import json
import logging
from datetime import date

from app import guardrails, rules
from app.config import get_settings
from app.doc_types import DOCUMENT_TYPES, FIELDS, type_from_name
from app.extraction import extract_text
from app.llm import LLMError, LLMProvider
from app.prompts import active_versions, get_active
from app.rag import KnowledgeBase
from app.schemas import ApplicationReport, Check, DocumentIn, DocumentReport, Source, VerifyPayload

log = logging.getLogger(__name__)

# what to look up in the knowledge base for each document type
RETRIEVAL_QUERIES = {
    "language_certificate": [
        "minimum language test score requirement {test}",
        "language certificate validity",
    ],
    "degree_certificate": [
        "recognized institutions {institution}",
        "degree requirements admission {programme}",
    ],
    "transcript": [
        "grade conversion {grading_scale}",
        "recognized institutions {institution}",
        "minimum grade ECTS",
    ],
    "id_document": ["passport identity document validity requirements"],
    "cv": ["required documents {programme}"],
    "other": ["required documents {programme}"],
}


def retrieve(kb: KnowledgeBase, doc_type: str, fields: dict, programme: str) -> list[dict]:
    values = {
        "test": fields.get("test_name") or "",
        "institution": fields.get("institution") or "",
        "grading_scale": fields.get("grading_scale") or "",
        "programme": programme,
    }
    seen, merged = set(), []
    for template in RETRIEVAL_QUERIES.get(doc_type, []):
        for hit in kb.search(template.format(**values)):
            key = (hit["source"], hit["text"])
            if key not in seen:
                seen.add(key)
                merged.append(hit)
    merged = merged[: get_settings().top_k * 2]
    for i, hit in enumerate(merged):  # stable ids S1, S2, ... that the model can cite
        hit["id"] = f"S{i + 1}"
    return merged


def format_context(chunks: list[dict]) -> str:
    if not chunks:
        return "(no knowledge base entries found)"
    return "\n\n".join(f"[{c['id']}] ({c['source']} - {c['section']})\n{c['text']}" for c in chunks)


def verify_document(
    llm: LLMProvider, kb: KnowledgeBase, doc: DocumentIn, data: bytes, programme: str, today: date
) -> tuple[DocumentReport, dict]:
    settings = get_settings()
    warnings: list[str] = []
    selected = type_from_name(doc.document_type)
    text, method = extract_text(doc.filename, data)
    excerpt = text[: settings.max_text_chars]
    checks: list[Check] = [rules.readability(text)]

    if checks[0].status == "failed":
        report = DocumentReport(
            document_id=doc.id,
            filename=doc.filename,
            selected_type=selected,
            detected_type="unknown",
            result="needs_review",
            confidence=0.0,
            summary="The document could not be read automatically.",
            checks=checks,
            text_method=method,
            text_length=len(text),
        )
        return report, {}

    # 1. classify
    try:
        raw = llm.generate("classify", get_active("classify"), {"text": excerpt, "types": ", ".join(DOCUMENT_TYPES)})
        detected = raw.get("document_type") if raw.get("document_type") in DOCUMENT_TYPES else "other"
    except LLMError as exc:
        warnings.append(f"classification failed: {exc}")
        detected = selected
    checks.append(rules.type_match(selected, detected))
    # extract the fields of what the document really is (e.g. a degree uploaded as transcript),
    # so the reviewer still sees useful data; the type check above already flags the mismatch
    doc_type = detected if detected != "other" else selected

    # 2. extract fields
    field_list = FIELDS[doc_type]
    try:
        raw = llm.generate(
            "extract",
            get_active("extract"),
            {
                "text": excerpt,
                "document_type": doc_type,
                "fields": "\n".join(f"- {f}" for f in field_list),
                "field_list": field_list,
            },
        )
    except LLMError as exc:
        warnings.append(f"field extraction failed: {exc}")
        raw = {}
    fields = guardrails.clean_fields(raw, field_list, text, warnings)

    # 3. retrieve the relevant rules
    chunks = retrieve(kb, doc_type, fields, programme)

    # 4. verify against the rules
    try:
        raw = llm.generate(
            "verify",
            get_active("verify"),
            {
                "programme": programme or "not specified",
                "today": today.isoformat(),
                "document_type": doc_type.replace("_", " "),
                "document_type_key": doc_type,
                "fields_json": json.dumps(fields, ensure_ascii=False),
                "fields": fields,
                "notes": doc.notes or "-",
                "context": format_context(chunks),
                "chunks": chunks,
                "text": excerpt,
            },
        )
    except LLMError as exc:
        warnings.append(f"verification failed: {exc}")
        raw = {"result": "needs_review", "confidence": 0.0, "summary": "The AI check could not be completed."}

    checks.append(rules.completeness(fields, doc_type))
    checks += guardrails.clean_checks(raw, {c["id"] for c in chunks}, warnings)
    checks += rules.validity(fields, doc_type, today)
    checks += rules.authenticity(text, fields, doc_type)
    confidence = guardrails.clamp(raw.get("confidence"))
    result = guardrails.final_result(str(raw.get("result")), confidence, checks, settings.min_confidence_verified)

    report = DocumentReport(
        document_id=doc.id,
        filename=doc.filename,
        selected_type=selected,
        detected_type=detected,
        result=result,
        confidence=confidence,
        summary=str(raw.get("summary", ""))[:600],
        checks=checks,
        sources=[Source(**{k: c[k] for k in ("id", "source", "section", "text", "score")}) for c in chunks],
        extracted_fields=fields,
        text_method=method,
        text_length=len(text),
        warnings=warnings,
    )
    return report, fields


def verify_application(
    llm: LLMProvider, kb: KnowledgeBase, payload: VerifyPayload, files: list[bytes], today: date | None = None
) -> ApplicationReport:
    today = today or date.today()
    reports, extracted = [], []
    for doc, data in zip(payload.documents, files, strict=True):
        report, fields = verify_document(llm, kb, doc, data, payload.programme, today)
        reports.append(report)
        extracted.append({"filename": doc.filename, "fields": fields})

    app_checks = rules.consistency(extracted, payload.applicant_name)
    results = [r.result for r in reports] or ["needs_review"]
    overall = guardrails.worst(*results)
    if any(c.status == "failed" for c in app_checks):
        overall = guardrails.worst(overall, "needs_review")
    confidence = min((r.confidence for r in reports), default=0.0)

    documents_json = json.dumps(
        [
            {
                "filename": r.filename,
                "result": r.result,
                "failed_checks": [c.explanation for c in r.checks if c.status != "passed"] or [r.result],
            }
            for r in reports
        ]
        + [
            {
                "filename": "application",
                "result": "needs_review" if c.status == "failed" else "verified",
                "failed_checks": [c.explanation],
            }
            for c in app_checks
            if c.status == "failed"
        ],
        ensure_ascii=False,
    )
    try:
        raw = llm.generate(
            "report", get_active("report"), {"programme": payload.programme, "documents_json": documents_json}
        )
        summary = str(raw.get("summary", ""))[:800]
        key_issues = [str(i)[:200] for i in raw.get("key_issues", [])][:10]
    except LLMError as exc:
        log.warning("report generation failed: %s", exc)
        summary, key_issues = "Summary could not be generated.", []

    return ApplicationReport(
        result=overall,
        confidence=confidence,
        summary=summary,
        key_issues=key_issues,
        checks=app_checks,
        documents=reports,
        model=llm.model,
        provider=llm.name,
        prompt_versions=active_versions(),
        embedding_model=kb.embedder.name,
    )
