import json

import pytest

from app.llm import LLMError, LLMProvider, MockProvider, parse_json
from app.pipeline import verify_application
from app.schemas import VerifyPayload
from tests.conftest import sample

GOOD_SET = [
    ("degree_valid.pdf", "Degree certificate"),
    ("transcript_valid.pdf", "Transcript of records"),
    ("ielts_valid.pdf", "Language certificate"),
    ("passport_sample.pdf", "Passport / ID card"),
]


def run(kb, docs, llm=None):
    payload = VerifyPayload(
        programme="MSc Data Science",
        applicant_name="Priya Raman",
        documents=[{"id": i, "filename": f, "document_type": t} for i, (f, t) in enumerate(docs)],
    )
    return verify_application(llm or MockProvider(), kb, payload, [sample(f) for f, _ in docs])


def test_valid_application_is_verified(kb):
    report = run(kb, GOOD_SET)
    assert report.result == "verified"
    assert [d.result for d in report.documents] == ["verified"] * 4
    ielts = report.documents[2]
    assert ielts.extracted_fields["overall_score"] == "7.0"
    compliance = next(c for c in ielts.checks if c.name == "compliance")
    assert compliance.sources and compliance.sources[0] in {s.id for s in ielts.sources}
    assert report.prompt_versions["verify"] == "v2"


@pytest.mark.parametrize(
    ("filename", "doc_type", "expected", "failed_check"),
    [
        ("ielts_low_score.pdf", "Language certificate", "rejected", "compliance"),
        ("ielts_expired.pdf", "Language certificate", "rejected", "validity"),
        ("passport_expired.pdf", "Passport / ID card", "rejected", "validity"),
        ("degree_unrecognized.pdf", "Degree certificate", "rejected", "compliance"),
        ("degree_valid.pdf", "Transcript of records", "needs_review", "document type"),
    ],
)
def test_problem_documents(kb, filename, doc_type, expected, failed_check):
    document = run(kb, [(filename, doc_type)]).documents[0]
    assert document.result == expected
    assert failed_check in [c.name for c in document.checks if c.status == "failed"]


def test_name_mismatch_is_found_across_documents(kb):
    report = run(
        kb,
        [
            ("degree_valid.pdf", "Degree certificate"),
            ("transcript_name_mismatch.pdf", "Transcript of records"),
        ],
    )
    assert report.result == "needs_review"
    assert any(c.name == "name consistency" and c.status == "failed" for c in report.checks)


class HallucinatingProvider(LLMProvider):
    """Pretends to be a model that invents values and sources."""

    name, model = "fake", "fake-1"

    def complete(self, system, user):
        if "classify" in system.lower() or "possible document types" in system.lower():
            return '{"document_type": "language_certificate", "confidence": 0.9}'
        if "extract data" in system.lower():
            return 'Sure! {"fields": {"full_name": "Priya Raman", "overall_score": "9.0", "test_name": "IELTS"}}'
        if "verification" in system.lower():
            return json.dumps(
                {
                    "result": "verified",
                    "confidence": 0.99,
                    "summary": "ok",
                    "checks": [{"name": "compliance", "status": "passed", "sources": ["S42"]}],
                }
            )
        return '{"summary": "s", "key_issues": []}'


def test_guardrails_stop_a_hallucinating_model(kb):
    document = run(kb, [("ielts_valid.pdf", "Language certificate")], HallucinatingProvider()).documents[0]
    assert document.extracted_fields["overall_score"] is None  # 9.0 is not in the document
    assert all("S42" not in c.sources for c in document.checks)
    assert document.result == "needs_review"  # verified is not allowed with missing values
    assert len(document.warnings) == 2


class BrokenProvider(LLMProvider):
    name, model = "broken", "broken-1"

    def complete(self, system, user):
        raise ConnectionError("API not reachable")


def test_model_errors_lead_to_needs_review(kb):
    report = run(kb, [("ielts_valid.pdf", "Language certificate")], BrokenProvider())
    assert report.result == "needs_review"
    assert any("failed" in w for w in report.documents[0].warnings)


def test_parse_json_ignores_text_around_it():
    assert parse_json('Here you go: {"a": 1} hope this helps') == {"a": 1}
    with pytest.raises(LLMError):
        parse_json("no json here")
