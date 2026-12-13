from datetime import date

from app import rules
from app.textutil import parse_date, same_name

TODAY = date(2026, 12, 1)


def test_parse_common_date_formats():
    for value in ["2000-03-12", "12.03.2000", "12/03/2000", "12 March 2000", "12 Mar 2000", "March 12, 2000"]:
        assert parse_date(value) == date(2000, 3, 12), value


def test_names_match_in_any_order_and_without_accents():
    assert same_name("RAMAN Priya", "Priya Raman")
    assert same_name("José Pérez", "jose perez")
    assert not same_name("Priya Raman", "Priya Ramanathan")


def test_expired_document():
    check = rules.validity({"expiry_date": "09 Jan 2025"}, "id_document", TODAY)[0]
    assert check.status == "failed"


def test_language_certificate_older_than_two_years():
    assert rules.validity({"test_date": "20/05/2023"}, "language_certificate", TODAY)[0].status == "failed"
    assert rules.validity({"test_date": "10/03/2026"}, "language_certificate", TODAY)[0].status == "passed"


def test_date_in_the_future_is_not_plausible():
    checks = rules.validity({"issue_date": "2030-01-01"}, "degree_certificate", TODAY)
    assert checks[0].name == "plausibility" and checks[0].status == "failed"


def test_consistency_across_documents():
    docs = [
        {"filename": "a.pdf", "fields": {"full_name": "Priya Raman", "date_of_birth": "2000-03-12"}},
        {"filename": "b.pdf", "fields": {"full_name": "RAMAN Priya", "date_of_birth": "12.03.2000"}},
        {"filename": "c.pdf", "fields": {"full_name": "Priya Ramanathan", "date_of_birth": "13.03.2000"}},
    ]
    name_check, dob_check = rules.consistency(docs, "Priya Raman")
    assert name_check.status == "failed" and "c.pdf" in name_check.explanation and "b.pdf" not in name_check.explanation
    assert dob_check.status == "failed"


def test_unreadable_document():
    assert rules.readability("   ").status == "failed"
