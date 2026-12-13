import pytest

from app import ai_client
from tests.conftest import create_complete_application


def fake_report(result="rejected"):
    return {
        "result": result,
        "confidence": 0.85,
        "summary": "1 of 4 documents need attention.",
        "key_issues": ["ielts.pdf: rejected"],
        "checks": [
            {
                "name": "name consistency",
                "status": "passed",
                "explanation": "",
                "sources": [],
                "origin": "rule",
            }
        ],
        "documents": [],
        "model": "mock-rules-v1",
        "provider": "mock",
        "prompt_versions": {"classify": "v1", "extract": "v1", "verify": "v2", "report": "v1"},
        "embedding_model": "hash-384",
    }


@pytest.fixture()
def fake_ai(monkeypatch):
    calls = []

    def fake_call(payload, files):
        calls.append((payload, files))
        return fake_report()

    monkeypatch.setattr(ai_client, "call_ai_service", fake_call)
    return calls


def submit(client, applicant, programme="MSc Data Science"):
    app_id = create_complete_application(client, applicant, programme)
    assert client.post(f"/api/applications/{app_id}/submit", headers=applicant).status_code == 200
    return app_id


def test_submit_sends_all_documents_to_the_ai_service(client, applicant, reviewer, fake_ai):
    app_id = submit(client, applicant)
    payload, files = fake_ai[0]
    assert payload["programme"] == "MSc Data Science"
    assert payload["applicant_name"] == "Priya Raman"
    assert len(payload["documents"]) == len(files) == 4
    assert files[0][1].startswith(b"%PDF")

    detail = client.get(f"/api/applications/{app_id}", headers=reviewer).json()
    assert detail["ai_status"] == "done"
    assert detail["ai_report"]["result"] == "rejected"
    assert detail["ai_report"]["report"]["key_issues"] == ["ielts.pdf: rejected"]
    assert "verify=v2" in detail["ai_report"]["prompt_versions"]


def test_applicant_never_sees_the_ai_result(client, applicant, fake_ai):
    app_id = submit(client, applicant)
    detail = client.get(f"/api/applications/{app_id}", headers=applicant).json()
    assert detail["ai_report"] is None and detail["ai_result"] is None
    assert client.get("/api/applications", headers=applicant).json()[0]["ai_result"] is None


def test_ai_service_down_is_stored_as_error(client, applicant, reviewer):
    app_id = submit(client, applicant)  # no fake: the AI service URL is not reachable
    report = client.get(f"/api/applications/{app_id}", headers=reviewer).json()["ai_report"]
    assert report["status"] == "error"
    assert report["error"]


def test_queue_shows_ai_result_and_sorts_problems_first(client, applicant, reviewer, monkeypatch):
    results = iter(["verified", "rejected"])
    monkeypatch.setattr(ai_client, "call_ai_service", lambda payload, files: fake_report(next(results)))
    first = submit(client, applicant, "MSc Computer Science")
    second = submit(client, applicant, "MSc Data Science")
    queue = client.get("/api/review/queue?sort=ai", headers=reviewer).json()
    assert [(a["id"], a["ai_result"]) for a in queue] == [(second, "rejected"), (first, "verified")]


def test_override_of_ai_result_needs_a_reason_and_is_logged(client, applicant, reviewer, admin, fake_ai):
    app_id = submit(client, applicant)
    url = f"/api/review/applications/{app_id}/decision"
    response = client.post(url, headers=reviewer, json={"decision": "accept"})
    assert response.status_code == 400
    assert "rejected" in response.json()["detail"]

    response = client.post(url, headers=reviewer, json={"decision": "accept", "comment": "TOEFL result is fine."})
    assert response.status_code == 200
    log = client.get("/api/admin/audit-log?action=ai_override", headers=admin).json()
    assert "AI: rejected, reviewer: accept" in log[0]["details"]


def test_same_decision_as_ai_needs_no_extra_reason(client, applicant, reviewer, monkeypatch):
    monkeypatch.setattr(ai_client, "call_ai_service", lambda payload, files: fake_report("verified"))
    app_id = submit(client, applicant)
    response = client.post(f"/api/review/applications/{app_id}/decision", headers=reviewer, json={"decision": "accept"})
    assert response.status_code == 200


def test_ai_run_is_in_the_audit_log(client, applicant, admin, fake_ai):
    submit(client, applicant)
    entry = client.get("/api/admin/audit-log?action=ai_verification", headers=admin).json()[0]
    assert "model=mock-rules-v1" in entry["details"] and "verify=v2" in entry["details"]


def test_reviewer_can_run_the_check_again(client, applicant, reviewer, fake_ai):
    app_id = submit(client, applicant)
    response = client.post(f"/api/review/applications/{app_id}/verify", headers=reviewer)
    assert response.status_code == 200
    assert len(fake_ai) == 2
    assert client.post(f"/api/review/applications/{app_id}/verify", headers=applicant).status_code == 403


def test_admin_ai_pages_when_service_is_down(client, admin):
    assert client.get("/api/admin/knowledge-base", headers=admin).status_code == 503


def test_admin_knowledge_base_upload_is_logged(client, admin, reviewer, monkeypatch):
    from app.routers import admin as admin_router

    monkeypatch.setattr(admin_router, "ai_request", lambda method, path, **kw: {"source": "rules.md", "chunks": 3})
    response = client.post(
        "/api/admin/knowledge-base", headers=admin, files={"file": ("rules.md", b"# Rules", "text/markdown")}
    )
    assert response.json() == {"source": "rules.md", "chunks": 3}
    log = client.get("/api/admin/audit-log?action=knowledge_base_updated", headers=admin).json()
    assert "rules.md (3 chunks)" in log[0]["details"]
    assert client.get("/api/admin/prompts", headers=reviewer).status_code == 403
