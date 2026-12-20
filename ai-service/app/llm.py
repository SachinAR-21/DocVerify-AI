"""LLM providers. The rest of the service only calls provider.generate(task, template, variables).

- AnthropicProvider: Claude through the Anthropic API (needs ANTHROPIC_API_KEY)
- OllamaProvider:    an open-source model (e.g. Llama 3.1) running in Ollama
- MockProvider:      offline rule-based stand-in, so the system and the CI work without an API key
"""

import json
import logging
import re

import httpx

from app.config import get_settings
from app.prompts import PromptTemplate

log = logging.getLogger(__name__)


class LLMError(Exception):
    pass


def parse_json(text: str) -> dict:
    """Takes the JSON object out of the model answer (models sometimes add text around it)."""
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise LLMError("the model did not return JSON")
    try:
        return json.loads(text[start : end + 1])
    except json.JSONDecodeError as exc:
        raise LLMError(f"invalid JSON from the model: {exc}") from exc


class LLMProvider:
    name = "base"
    model = ""

    def __init__(self):
        # counted for the evaluation (processing cost per document)
        self.usage = {"calls": 0, "input_tokens": 0, "output_tokens": 0}

    def count(self, input_tokens: int = 0, output_tokens: int = 0) -> None:
        self.usage["calls"] += 1
        self.usage["input_tokens"] += input_tokens or 0
        self.usage["output_tokens"] += output_tokens or 0

    def complete(self, system: str, user: str) -> str:
        raise NotImplementedError

    def generate(self, task: str, template: PromptTemplate, variables: dict) -> dict:
        system, user = template.render(**variables)
        try:
            answer = self.complete(system, user)
        except Exception as exc:  # network problems, wrong API key, rate limits, ...
            raise LLMError(f"{self.name} request failed: {exc}") from exc
        return parse_json(answer)


class AnthropicProvider(LLMProvider):
    name = "anthropic"

    def __init__(self, api_key: str, model: str, timeout: int):
        import anthropic

        super().__init__()
        self.model = model
        self.client = anthropic.Anthropic(api_key=api_key, timeout=timeout)

    def complete(self, system: str, user: str) -> str:
        response = self.client.messages.create(
            model=self.model,
            max_tokens=1500,
            temperature=0,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        self.count(response.usage.input_tokens, response.usage.output_tokens)
        return "".join(block.text for block in response.content if block.type == "text")


class OllamaProvider(LLMProvider):
    name = "ollama"

    def __init__(self, url: str, model: str, timeout: int, num_ctx: int = 8192):
        super().__init__()
        self.url, self.model, self.timeout, self.num_ctx = url.rstrip("/"), model, timeout, num_ctx

    def complete(self, system: str, user: str) -> str:
        response = httpx.post(
            f"{self.url}/api/chat",
            json={
                "model": self.model,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                "format": "json",
                "stream": False,
                "options": {"temperature": 0, "num_ctx": self.num_ctx},
            },
            timeout=self.timeout,
        )
        response.raise_for_status()
        body = response.json()
        self.count(body.get("prompt_eval_count", 0), body.get("eval_count", 0))
        return body["message"]["content"]


# ---------------------------------------------------------------- offline mock

LABELS = {
    "full_name": ["full name", "name of holder", "candidate name", "student name", "name"],
    "date_of_birth": ["date of birth", "dob", "born on"],
    "institution": ["institution", "university", "issued by"],
    "degree": ["degree awarded", "degree"],
    "field_of_study": ["field of study", "subject"],
    "issue_date": ["date of issue", "issue date", "issued on"],
    "final_grade": ["final grade", "overall grade"],
    "programme": ["programme", "program", "course of study"],
    "gpa": ["cumulative gpa", "gpa", "cgpa"],
    "grading_scale": ["grading scale", "scale"],
    "total_ects": ["total ects", "total credits", "ects"],
    "test_name": ["test name", "test", "examination"],
    "overall_score": ["overall band score", "overall score", "total score"],
    "test_date": ["test date", "date of test"],
    "expiry_date": ["date of expiry", "expiry date", "valid until"],
    "certificate_number": ["test report form number", "certificate number", "trf number"],
    "document_number": ["passport number", "document number", "id number"],
    "nationality": ["nationality"],
}


def _find_label(text: str, labels: list[str]) -> str | None:
    for label in labels:
        match = re.search(rf"^\s*{re.escape(label)}\s*[:\-]\s*(.+?)\s*$", text, re.IGNORECASE | re.MULTILINE)
        if match:
            return match.group(1)
    return None


class MockProvider(LLMProvider):
    """Rule-based answers in the same JSON format as the real models. Not intelligent, but deterministic."""

    name = "mock"
    model = "mock-rules-v1"

    def generate(self, task: str, template: PromptTemplate, variables: dict) -> dict:
        template.render(**variables)  # still check that the template and variables fit together
        self.count()  # no tokens: the mock does not use a model
        return getattr(self, f"_{task}")(variables)

    def _classify(self, v: dict) -> dict:
        text = v["text"].lower()
        rules = [
            ("transcript", ["transcript of records", "transcript"]),
            ("language_certificate", ["ielts", "toefl", "testdaf", "band score", "language test"]),
            ("id_document", ["passport", "identity card"]),
            ("degree_certificate", ["degree certificate", "has been awarded", "bachelor", "master of"]),
            ("cv", ["curriculum vitae"]),
        ]
        for doc_type, keywords in rules:
            if any(k in text for k in keywords):
                return {"document_type": doc_type, "confidence": 0.9, "reason": "keyword match"}
        return {"document_type": "other", "confidence": 0.4, "reason": "no known keywords"}

    def _extract(self, v: dict) -> dict:
        text = v["text"]
        fields = {name: _find_label(text, LABELS.get(name, [name.replace("_", " ")])) for name in v["field_list"]}
        if "test_name" in fields and not fields["test_name"]:
            for test in ["IELTS", "TOEFL", "TestDaF"]:
                if test.lower() in text.lower():
                    fields["test_name"] = test
        return {"fields": fields}

    def _verify(self, v: dict) -> dict:
        fields, doc_type, chunks = v["fields"], v["document_type_key"], v["chunks"]
        checks = []

        if doc_type == "language_certificate" and fields.get("overall_score") and fields.get("test_name"):
            test = str(fields["test_name"]).split()[0].upper()
            for chunk in chunks:
                match = re.search(rf"{test}[^\n]*?minimum[^\n]*?(\d+(?:\.\d+)?)", chunk["text"], re.IGNORECASE)
                if match:
                    minimum, score = (
                        float(match.group(1)),
                        float(re.findall(r"\d+(?:\.\d+)?", fields["overall_score"])[0]),
                    )
                    ok = score >= minimum
                    verdict = "meets" if ok else "is below"
                    checks.append(
                        {
                            "name": "compliance",
                            "status": "passed" if ok else "failed",
                            "explanation": f"{test} score {score} {verdict} the minimum of {minimum}.",
                            "sources": [chunk["id"]],
                        }
                    )
                    break

        if doc_type in {"degree_certificate", "transcript"} and fields.get("institution"):
            name = fields["institution"].lower()
            listed = [c for c in chunks if name in c["text"].lower()]
            bad = next((c for c in listed if "not recognized" in c["text"].lower()), None)
            good = next((c for c in listed if c is not bad and "recognized institutions" in c["text"].lower()), None)
            if bad:
                status, explanation, hit = "failed", "The institution is listed as not recognized.", bad
            elif good:
                status, explanation, hit = (
                    "passed",
                    "The institution is on the list of recognized institutions.",
                    good,
                )
            else:
                status, explanation, hit = (
                    "unknown",
                    "The institution was not found in the knowledge base.",
                    None,
                )
            checks.append(
                {
                    "name": "compliance",
                    "status": status,
                    "explanation": explanation,
                    "sources": [hit["id"]] if hit else [],
                }
            )

        statuses = {c["status"] for c in checks}
        if "failed" in statuses:
            result, confidence = (
                (
                    "rejected"
                    if any(c["name"] == "compliance" and c["status"] == "failed" for c in checks)
                    else "needs_review"
                ),
                0.85,
            )
        elif "unknown" in statuses:
            result, confidence = "needs_review", 0.6
        else:
            result, confidence = "verified", 0.9
        return {
            "result": result,
            "confidence": confidence,
            "summary": "Rule-based check (offline mock model).",
            "checks": checks,
        }

    def _report(self, v: dict) -> dict:
        entries = json.loads(v["documents_json"])
        documents = [e for e in entries if e["filename"] != "application"]
        issues = [
            f"{e['filename']}: {problem}"
            for e in entries
            if e["result"] != "verified"
            for problem in e["failed_checks"]
        ]
        if not issues:
            return {"summary": "All documents passed the automatic checks.", "key_issues": []}
        attention = sum(1 for d in documents if d["result"] != "verified")
        if attention:
            summary = f"{attention} of {len(documents)} documents need attention."
        else:
            summary = "Every document passed on its own, but there are problems across the documents."
        return {"summary": summary, "key_issues": issues}


def get_provider() -> LLMProvider:
    s = get_settings()
    provider = s.llm_provider.lower()
    if provider == "auto":
        provider = "anthropic" if s.anthropic_api_key else "mock"
    if provider == "anthropic":
        if not s.anthropic_api_key:
            raise LLMError("LLM_PROVIDER=anthropic but ANTHROPIC_API_KEY is not set")
        return AnthropicProvider(s.anthropic_api_key, s.llm_model, s.llm_timeout_seconds)
    if provider == "ollama":
        return OllamaProvider(s.ollama_url, s.ollama_model, s.llm_timeout_seconds, s.ollama_num_ctx)
    return MockProvider()
