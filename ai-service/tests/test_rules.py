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


IELTS_TEXT = "Listening: {}   Reading: {}   Writing: {}   Speaking: {}\nOverall band score: {}"


def test_ielts_overall_must_match_the_bands():
    fields = {"test_name": "IELTS Academic", "overall_score": "7.0"}
    ok = rules.authenticity(IELTS_TEXT.format(7.5, 7.0, 6.5, 7.0, 7.0), fields, "language_certificate")
    assert ok[0].status == "passed"
    fields["overall_score"] = "7.5"
    bad = rules.authenticity(IELTS_TEXT.format(6.0, 6.0, 6.5, 6.0, 7.5), fields, "language_certificate")
    assert bad[0].status == "failed" and "6.0" in bad[0].explanation


def test_ielts_rounding_to_half_bands():
    # average 6.25 is rounded up to 6.5, average 6.125 down to 6.0
    fields = {"test_name": "IELTS", "overall_score": "6.5"}
    assert (
        rules.authenticity(IELTS_TEXT.format(6.0, 6.5, 6.0, 6.5, 6.5), fields, "language_certificate")[0].status
        == "passed"
    )
    fields["overall_score"] = "6.0"
    assert (
        rules.authenticity(IELTS_TEXT.format(6.0, 6.0, 6.5, 6.0, 6.0), fields, "language_certificate")[0].status
        == "passed"
    )


def test_toefl_total_must_be_the_sum_of_sections():
    text = "Reading: 20 Listening: 22 Speaking: 21 Writing: 22"
    assert (
        rules.authenticity(text, {"test_name": "TOEFL iBT", "overall_score": "85"}, "language_certificate")[0].status
        == "passed"
    )
    assert (
        rules.authenticity(text, {"test_name": "TOEFL iBT", "overall_score": "101"}, "language_certificate")[0].status
        == "failed"
    )


def test_transcript_credits_must_add_up():
    text = "Semester 1: M1 (6 ECTS); M2 (6 ECTS)\nSemester 2: M3 (6 ECTS)"
    assert rules.authenticity(text, {"total_ects": "18"}, "transcript")[0].status == "passed"
    assert rules.authenticity(text, {"total_ects": "30"}, "transcript")[0].status == "failed"
    assert rules.authenticity("no course list", {"total_ects": "30"}, "transcript") == []


def test_degree_can_not_be_issued_to_a_child():
    check = rules.authenticity("", {"date_of_birth": "2000-03-12", "issue_date": "2010-06-30"}, "degree_certificate")[0]
    assert check.status == "failed" and "10 years" in check.explanation
