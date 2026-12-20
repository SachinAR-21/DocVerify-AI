"""Guardrails: never trust the model output blindly.

1. Extraction: drop fields that are not in the schema and values that do not appear in the document
   (protects against invented values).
2. Verification: only allow the fixed check statuses, remove source ids that were not retrieved,
   clamp the confidence and never return "verified" when something is unclear.
"""

import re

from app.doc_types import DATE_FIELDS
from app.schemas import Check
from app.textutil import dates_in_text, normalize, parse_date

RESULT_ORDER = {"verified": 0, "needs_review": 1, "rejected": 2}

# failed rule checks that always lead to "rejected"
REJECTING_RULES = {"validity", "authenticity", "plausibility"}


def worst(*results: str) -> str:
    return max(results, key=lambda r: RESULT_ORDER[r])


def value_in_text(field: str, value: str, text: str) -> bool:
    if field in DATE_FIELDS:
        parsed = parse_date(value)
        if parsed is None:
            # model kept the original format (e.g. "12 March 2001"): look for it literally
            return normalize(value) in normalize(text)
        return parsed in dates_in_text(text)
    numbers = re.findall(r"\d+(?:\.\d+)?", value)
    if numbers and not re.sub(r"[\d.\s/]", "", value):
        return all(n in text for n in numbers)
    return normalize(value) in normalize(text)


def clean_fields(raw: dict, allowed: list[str], text: str, warnings: list[str]) -> dict[str, str | None]:
    fields = raw.get("fields", raw) if isinstance(raw, dict) else {}
    cleaned: dict[str, str | None] = {}
    for name in allowed:
        value = fields.get(name)
        if value in (None, "", "null", "unknown", "N/A"):
            cleaned[name] = None
            continue
        value = str(value).strip()
        if not value_in_text(name, value, text):
            warnings.append(f"'{name}' value '{value}' was not found in the document and was removed")
            cleaned[name] = None
        else:
            cleaned[name] = value
    return cleaned


def clean_checks(raw: dict, allowed_sources: set[str], warnings: list[str]) -> list[Check]:
    checks = []
    for item in raw.get("checks", []) if isinstance(raw, dict) else []:
        if not isinstance(item, dict):
            continue
        status = str(item.get("status", "unknown")).lower()
        if status not in {"passed", "failed", "unknown"}:
            status = "unknown"
        sources = [s for s in item.get("sources", []) or [] if isinstance(s, str)]
        invented = [s for s in sources if s not in allowed_sources]
        if invented:
            warnings.append(f"removed invented source ids {invented}")
        checks.append(
            Check(
                name=str(item.get("name", "check"))[:50],
                status=status,
                explanation=str(item.get("explanation", ""))[:500],
                sources=[s for s in sources if s in allowed_sources],
            )
        )
    return checks


def clamp(value, default: float = 0.5) -> float:
    try:
        return max(0.0, min(1.0, float(value)))
    except (TypeError, ValueError):
        return default


def final_result(model_result: str, confidence: float, checks: list[Check], min_confidence: float) -> str:
    result = model_result if model_result in RESULT_ORDER else "needs_review"
    statuses = {c.status for c in checks}
    rule_failed = any(c.status == "failed" and c.origin == "rule" for c in checks)
    if rule_failed or "failed" in statuses:
        result = worst(result, "needs_review")
    # expired documents and clear signs of manipulation are never accepted (see verification_guidelines.md)
    if any(c.origin == "rule" and c.name in REJECTING_RULES and c.status == "failed" for c in checks):
        result = "rejected"
    if result == "verified" and ("unknown" in statuses or confidence < min_confidence):
        result = "needs_review"
    return result
