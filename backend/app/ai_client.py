"""Talks to the separate AI service (ai-service container)."""

import json
import logging
from pathlib import Path

import httpx
from fastapi import HTTPException

from app.audit import log_action
from app.config import get_settings
from app.database import SessionLocal
from app.models import AIReport, Application, utcnow

log = logging.getLogger(__name__)

RESULT_FOR_DECISION = {"accept": "verified", "reject": "rejected", "request_documents": "needs_review"}


def call_ai_service(payload: dict, files: list[tuple[str, bytes, str]]) -> dict:
    settings = get_settings()
    response = httpx.post(
        f"{settings.ai_service_url}/verify-application",
        data={"payload": json.dumps(payload)},
        files=[("files", f) for f in files],
        timeout=settings.ai_timeout_seconds,
    )
    response.raise_for_status()
    return response.json()


def start_verification(db, app: Application) -> AIReport:
    """Creates a 'running' report. The actual check runs in the background (run_verification)."""
    report = AIReport(application_id=app.id, status="running")
    db.add(report)
    db.commit()
    db.refresh(report)
    return report


def run_verification(report_id: int) -> None:
    """Sends all documents of the application to the AI service and stores the result.
    Runs as a FastAPI background task, so it uses its own database session."""
    settings = get_settings()
    with SessionLocal() as db:
        report = db.get(AIReport, report_id)
        app = report.application
        try:
            payload = {
                "programme": app.programme,
                "applicant_name": app.applicant.full_name,
                "documents": [
                    {
                        "id": d.id,
                        "filename": d.original_filename,
                        "document_type": d.document_type.name,
                        "notes": d.notes,
                    }
                    for d in app.documents
                ],
            }
            files = [
                (
                    d.original_filename,
                    (Path(settings.upload_dir) / d.stored_filename).read_bytes(),
                    d.content_type,
                )
                for d in app.documents
            ]
            data = call_ai_service(payload, files)
            report.status = "done"
            report.result = data["result"]
            report.confidence = data["confidence"]
            report.summary = data.get("summary", "")
            report.report_json = json.dumps(data)
            report.provider = data.get("provider", "")
            report.model = data.get("model", "")
            report.prompt_versions = ", ".join(f"{k}={v}" for k, v in data.get("prompt_versions", {}).items())
            details = f"result={report.result}, model={report.model}, prompts: {report.prompt_versions}"
            log_action(db, None, "ai_verification", "application", app.id, details, commit=False)
        except Exception as exc:  # AI service down, timeout, missing file, ...
            log.warning("AI verification of application %s failed: %s", app.id, exc)
            report.status = "error"
            report.error = str(exc)[:500]
            log_action(db, None, "ai_verification_failed", "application", app.id, report.error, commit=False)
        report.finished_at = utcnow()
        db.commit()


def latest_report(app: Application) -> AIReport | None:
    return app.ai_reports[-1] if app.ai_reports else None


# ---------------------------------------------------------------- admin pages (knowledge base, prompts)
def ai_request(method: str, path: str, **kwargs):
    try:
        response = httpx.request(method, f"{get_settings().ai_service_url}{path}", timeout=120, **kwargs)
    except httpx.HTTPError as exc:
        raise HTTPException(503, "The AI service is not reachable") from exc
    if response.status_code >= 400:
        try:
            detail = response.json().get("detail", response.text)
        except ValueError:
            detail = response.text
        raise HTTPException(response.status_code, detail)
    return response.json()
