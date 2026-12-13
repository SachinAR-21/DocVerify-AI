from tests.conftest import sample


def test_health(client):
    body = client.get("/health").json()
    assert body["status"] == "ok"
    assert body["llm"]["provider"] == "mock"


def test_extract_endpoint(client):
    body = client.post("/extract", files={"file": ("degree_valid.pdf", sample("degree_valid.pdf"))}).json()
    assert body["method"] == "pdf-text" and "Priya Raman" in body["text"]


def test_prompts_endpoints(client):
    assert client.get("/prompts").json()["verify"]["active"] == "v2"
    assert "JSON only" in client.get("/prompts/verify/v2").json()["system"]
    assert client.get("/prompts/../manifest").status_code == 404
    assert client.get("/prompts/verify/v99").status_code == 404
