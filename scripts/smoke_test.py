"""End-to-end test of the running system (used in the CI pipeline after `docker compose up`).

An applicant registers, uploads the four sample documents and submits. Then the script waits until the
AI check is finished and checks the result as the reviewer. Only the Python standard library is used.

Run:  python scripts/smoke_test.py [base url, default http://localhost:8080]
"""

import json
import sys
import time
import urllib.request
import uuid
from pathlib import Path

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8080").rstrip("/") + "/api"
SAMPLES = Path(__file__).parent.parent / "samples"
DOCUMENTS = {
    "Degree certificate": "degree_valid.pdf",
    "Transcript of records": "transcript_valid.pdf",
    "Language certificate": "ielts_valid.pdf",
    "Passport / ID card": "passport_sample.pdf",
}


def request(method, path, token=None, body=None, files=None, fields=None):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    data = None
    if files:
        boundary = uuid.uuid4().hex
        parts = []
        for name, value in (fields or {}).items():
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode())
        for name, (filename, content) in files.items():
            parts.append(
                f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; filename="{filename}"\r\n'
                f"Content-Type: application/octet-stream\r\n\r\n".encode()
                + content
                + b"\r\n"
            )
        data = b"".join(parts) + f"--{boundary}--\r\n".encode()
        headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
    elif body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=60) as response:
        return json.loads(response.read() or "null")


def login(email, password):
    return request("POST", "/auth/login", body={"email": email, "password": password})["access_token"]


def main():
    email = f"smoke-{uuid.uuid4().hex[:8]}@example.com"
    request("POST", "/auth/register", body={"email": email, "full_name": "Priya Raman", "password": "Smoke12345"})
    applicant = login(email, "Smoke12345")
    app_id = request("POST", "/applications", applicant, body={"programme": "MSc Data Science"})["id"]

    types = {t["name"]: t["id"] for t in request("GET", "/document-types", applicant)}
    for type_name, filename in DOCUMENTS.items():
        request(
            "POST",
            f"/applications/{app_id}/documents",
            applicant,
            files={"file": (filename, (SAMPLES / filename).read_bytes())},
            fields={"document_type_id": types[type_name], "notes": ""},
        )
    request("POST", f"/applications/{app_id}/submit", applicant)
    print(f"application {app_id} submitted, waiting for the AI check...")

    reviewer = login("reviewer@example.com", "Review12345")
    for _ in range(60):
        detail = request("GET", f"/applications/{app_id}", reviewer)
        report = detail["ai_report"]
        if report and report["status"] != "running":
            break
        time.sleep(3)
    print(json.dumps({k: report[k] for k in ("status", "result", "confidence", "provider", "model", "error")}))

    assert report["status"] == "done", f"AI check did not finish: {report.get('error')}"
    assert report["result"] == "verified", f"expected verified, got {report['result']}"
    assert len(report["report"]["documents"]) == 4
    assert request("GET", f"/applications/{app_id}", applicant)["ai_report"] is None, "applicant must not see AI"
    print("smoke test passed")


if __name__ == "__main__":
    main()
