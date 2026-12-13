"""Deterministic checks that do not need an LLM (dates, readability, type, cross-document consistency).
They run for every document, whatever model is configured."""

from datetime import date

from app.doc_types import REQUIRED_FIELDS
from app.schemas import Check
from app.textutil import parse_date, same_name

LANGUAGE_CERT_VALID_YEARS = 2  # see knowledge_base/language_requirements.md


def readability(text: str) -> Check:
    ok = len(text.strip()) >= 30
    return Check(
        name="readability",
        status="passed" if ok else "failed",
        explanation="Text could be read from the document."
        if ok
        else "No readable text found. The scan may be too blurry or empty.",
        origin="rule",
    )


def completeness(fields: dict, doc_type: str) -> Check:
    missing = [f.replace("_", " ") for f in REQUIRED_FIELDS.get(doc_type, []) if not fields.get(f)]
    return Check(
        name="completeness",
        status="failed" if missing else "passed",
        explanation=f"Missing or unreadable: {', '.join(missing)}." if missing else "All required fields were found.",
        origin="rule",
    )


def type_match(selected: str, detected: str) -> Check:
    ok = selected == detected or selected == "other"
    return Check(
        name="document type",
        status="passed" if ok else "failed",
        explanation=f"Detected document type: {detected.replace('_', ' ')}."
        if ok
        else f"Uploaded as '{selected.replace('_', ' ')}', but the content looks like '{detected.replace('_', ' ')}'.",
        origin="rule",
    )


def validity(fields: dict, doc_type: str, today: date) -> list[Check]:
    checks = []
    expiry = parse_date(fields.get("expiry_date"))
    if expiry:
        ok = expiry >= today
        checks.append(
            Check(
                name="validity",
                status="passed" if ok else "failed",
                explanation=f"Valid until {expiry.isoformat()}." if ok else f"Expired on {expiry.isoformat()}.",
                origin="rule",
            )
        )
    elif doc_type == "language_certificate":
        test_date = parse_date(fields.get("test_date"))
        if test_date:
            try:
                limit = test_date.replace(year=test_date.year + LANGUAGE_CERT_VALID_YEARS)
            except ValueError:  # 29 February
                limit = test_date.replace(year=test_date.year + LANGUAGE_CERT_VALID_YEARS, day=28)
            ok = limit >= today
            checks.append(
                Check(
                    name="validity",
                    status="passed" if ok else "failed",
                    explanation=f"Test taken on {test_date.isoformat()}, "
                    + (f"valid until {limit.isoformat()}." if ok else f"older than {LANGUAGE_CERT_VALID_YEARS} years."),
                    origin="rule",
                )
            )

    for name in ["issue_date", "test_date", "date_of_birth"]:
        value = parse_date(fields.get(name))
        if value and value > today:
            checks.append(
                Check(
                    name="plausibility",
                    status="failed",
                    explanation=f"{name.replace('_', ' ').capitalize()} {value.isoformat()} is in the future.",
                    origin="rule",
                )
            )
    return checks


def consistency(documents: list[dict], applicant_name: str) -> list[Check]:
    """Compares name and date of birth across all documents of one application."""
    checks = []
    names = [(d["filename"], d["fields"].get("full_name")) for d in documents if d["fields"].get("full_name")]
    if applicant_name:
        names.insert(0, ("application form", applicant_name))
    if len(names) >= 2:
        reference = names[0][1]
        different = [f"{file}: '{name}'" for file, name in names[1:] if not same_name(reference, name)]
        checks.append(
            Check(
                name="name consistency",
                status="failed" if different else "passed",
                explanation=f"Name differs from '{reference}' in " + "; ".join(different)
                if different
                else "The name is the same on all documents.",
                origin="rule",
            )
        )

    births = {}
    for d in documents:
        parsed = parse_date(d["fields"].get("date_of_birth"))
        if parsed:
            births.setdefault(parsed, []).append(d["filename"])
    if len(births) > 1:
        details = "; ".join(f"{day.isoformat()} in {', '.join(files)}" for day, files in births.items())
        checks.append(Check(name="date of birth consistency", status="failed", explanation=details, origin="rule"))
    elif births:
        checks.append(
            Check(
                name="date of birth consistency",
                status="passed",
                explanation="The date of birth is the same on all documents.",
                origin="rule",
            )
        )
    return checks
