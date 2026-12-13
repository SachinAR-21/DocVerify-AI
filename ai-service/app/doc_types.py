"""Document types the AI service knows and the fields it extracts for each of them."""

DOCUMENT_TYPES = [
    "degree_certificate",
    "transcript",
    "language_certificate",
    "id_document",
    "cv",
    "other",
]

COMMON_FIELDS = ["full_name", "date_of_birth"]

FIELDS = {
    "degree_certificate": COMMON_FIELDS + ["institution", "degree", "field_of_study", "issue_date", "final_grade"],
    "transcript": COMMON_FIELDS + ["institution", "programme", "gpa", "grading_scale", "total_ects", "issue_date"],
    "language_certificate": COMMON_FIELDS
    + ["test_name", "overall_score", "test_date", "expiry_date", "certificate_number"],
    "id_document": COMMON_FIELDS + ["document_number", "nationality", "expiry_date"],
    "cv": ["full_name"],
    "other": ["full_name"],
}

# fields that must be present, otherwise the completeness check fails
REQUIRED_FIELDS = {
    "degree_certificate": ["full_name", "institution", "degree", "issue_date"],
    "transcript": ["full_name", "institution", "gpa"],
    "language_certificate": ["full_name", "test_name", "overall_score", "test_date"],
    "id_document": ["full_name", "date_of_birth", "document_number", "expiry_date"],
    "cv": [],
    "other": [],
}

DATE_FIELDS = {"date_of_birth", "issue_date", "test_date", "expiry_date"}


def type_from_name(name: str) -> str:
    """Maps the document type name used in the backend (e.g. 'Transcript of records') to a key."""
    lower = (name or "").lower()
    if "transcript" in lower:
        return "transcript"
    if "language" in lower or "ielts" in lower or "toefl" in lower:
        return "language_certificate"
    if "passport" in lower or "id card" in lower or "identity" in lower:
        return "id_document"
    if "degree" in lower or "diploma" in lower:
        return "degree_certificate"
    if lower.strip() in {"cv", "curriculum vitae", "resume"}:
        return "cv"
    return "other"
