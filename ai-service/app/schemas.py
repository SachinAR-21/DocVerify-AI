from typing import Literal

from pydantic import BaseModel, Field

Result = Literal["verified", "needs_review", "rejected"]
Status = Literal["passed", "failed", "unknown"]


class Check(BaseModel):
    name: str
    status: Status
    explanation: str = ""
    sources: list[str] = []  # ids of the knowledge-base sources, e.g. ["S1"]
    origin: Literal["llm", "rule"] = "llm"  # rule = deterministic check in code


class Source(BaseModel):
    id: str
    source: str
    section: str
    text: str
    score: float


class DocumentReport(BaseModel):
    document_id: int | None = None
    filename: str
    selected_type: str
    detected_type: str
    result: Result
    confidence: float = Field(ge=0, le=1)
    summary: str = ""
    checks: list[Check] = []
    sources: list[Source] = []
    extracted_fields: dict[str, str | None] = {}
    text_method: str = ""
    text_length: int = 0
    warnings: list[str] = []


class ApplicationReport(BaseModel):
    result: Result
    confidence: float
    summary: str
    key_issues: list[str] = []
    checks: list[Check] = []
    documents: list[DocumentReport]
    model: str
    provider: str
    prompt_versions: dict[str, str]
    embedding_model: str


class DocumentIn(BaseModel):
    id: int | None = None
    filename: str
    document_type: str  # name from the backend, e.g. "Transcript of records"
    notes: str = ""


class VerifyPayload(BaseModel):
    programme: str = ""
    applicant_name: str = ""
    documents: list[DocumentIn]
