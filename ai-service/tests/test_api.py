import json

from tests.conftest import sample


def test_health(client):
    body = client.get("/health").json()
    assert body["status"] == "ok"
    assert body["llm"]["provider"] == "mock"
    assert body["knowledge_base_chunks"] > 0


def test_verify_application_endpoint(client):
    payload = {
        "programme": "MSc Data Science",
        "applicant_name": "Priya Raman",
        "documents": [{"id": 7, "filename": "ielts_valid.pdf", "document_type": "Language certificate"}],
    }
    response = client.post(
        "/verify-application",
        data={"payload": json.dumps(payload)},
        files=[("files", ("ielts_valid.pdf", sample("ielts_valid.pdf"), "application/pdf"))],
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["documents"][0]["document_id"] == 7
    assert body["provider"] == "mock"
    assert body["result"] == "verified"


def test_verify_rejects_wrong_number_of_files(client):
    payload = {
        "documents": [
            {"filename": "a.pdf", "document_type": "Other"},
            {"filename": "b.pdf", "document_type": "Other"},
        ]
    }
    response = client.post(
        "/verify-application",
        data={"payload": json.dumps(payload)},
        files=[("files", ("a.pdf", b"%PDF", "application/pdf"))],
    )
    assert response.status_code == 422


def test_extract_endpoint(client):
    body = client.post("/extract", files={"file": ("degree_valid.pdf", sample("degree_valid.pdf"))}).json()
    assert body["method"] == "pdf-text" and "Priya Raman" in body["text"]


def test_knowledge_base_upload_and_search(client):
    response = client.post(
        "/knowledge-base",
        files={"file": ("portfolio_rules.md", b"# Portfolio\nAt least 10 design projects.")},
    )
    assert response.json() == {"source": "portfolio_rules.md", "chunks": 1}
    hits = client.get("/search", params={"q": "At least 10 design projects"}).json()
    assert "portfolio_rules.md" in [h["source"] for h in hits]
    assert any(d["source"] == "portfolio_rules.md" for d in client.get("/knowledge-base").json())
    assert client.post("/knowledge-base", files={"file": ("x.exe", b"abc")}).status_code == 400


def test_prompts_endpoints(client):
    assert client.get("/prompts").json()["verify"]["active"] == "v2"
    assert "JSON only" in client.get("/prompts/verify/v2").json()["system"]
    assert client.get("/prompts/../manifest").status_code == 404
    assert client.get("/prompts/verify/v99").status_code == 404
