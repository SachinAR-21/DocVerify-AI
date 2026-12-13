from app.guardrails import clamp, clean_checks, clean_fields, final_result
from app.schemas import Check

TEXT = "Name: Priya Raman\nDate of birth: 12.03.2000\nOverall band score: 7.0"


def test_invented_values_are_removed():
    warnings = []
    fields = clean_fields(
        {
            "fields": {
                "full_name": "Priya Raman",
                "overall_score": "8.5",
                "date_of_birth": "2000-03-12",
                "x": "1",
            }
        },
        ["full_name", "overall_score", "date_of_birth"],
        TEXT,
        warnings,
    )
    assert fields == {"full_name": "Priya Raman", "overall_score": None, "date_of_birth": "2000-03-12"}
    assert "x" not in fields
    assert len(warnings) == 1 and "overall_score" in warnings[0]


def test_null_like_values_become_none():
    assert clean_fields({"fields": {"full_name": "unknown"}}, ["full_name"], TEXT, []) == {"full_name": None}


def test_invented_sources_and_bad_status_are_cleaned():
    warnings = []
    checks = clean_checks(
        {"checks": [{"name": "compliance", "status": "OK!", "sources": ["S1", "S9"]}]}, {"S1", "S2"}, warnings
    )
    assert checks[0].status == "unknown"
    assert checks[0].sources == ["S1"]
    assert "S9" in warnings[0]


def test_verified_needs_all_checks_passed_and_enough_confidence():
    passed = [Check(name="a", status="passed")]
    assert final_result("verified", 0.9, passed, 0.75) == "verified"
    assert final_result("verified", 0.5, passed, 0.75) == "needs_review"
    assert final_result("verified", 0.9, passed + [Check(name="b", status="unknown")], 0.75) == "needs_review"
    assert final_result("verified", 0.9, passed + [Check(name="b", status="failed")], 0.75) == "needs_review"
    assert final_result("something else", 0.9, passed, 0.75) == "needs_review"


def test_expired_document_is_always_rejected():
    checks = [Check(name="validity", status="failed", origin="rule")]
    assert final_result("verified", 1.0, checks, 0.75) == "rejected"


def test_clamp():
    assert clamp(1.7) == 1.0
    assert clamp(-1) == 0.0
    assert clamp("abc") == 0.5
