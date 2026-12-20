"""Generates the labelled evaluation dataset (synthetic documents, no real personal data).

    python evaluation/generate_dataset.py

Writes evaluation/dataset/*.pdf|png and evaluation/dataset/labels.json.
Every document has: the type it is uploaded as, its real type, the expected AI result,
the category (valid, invalid, expired, inconsistent, manipulated, wrong_type, scan),
the expected field values and the knowledge-base files that should be retrieved for it.
"""

import json
import zlib
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

OUT = Path(__file__).parent / "dataset"

# fictional applicants
PEOPLE = {
    "priya": {
        "name": "Priya Raman",
        "dob": "2000-03-12",
        "nationality": "Indian",
        "inst": "Northbridge University of Technology",
        "scale": "10-point CGPA (pass mark 5.0)",
        "gpa": "8.4",
    },
    "jose": {
        "name": "José Pérez",
        "dob": "1999-07-04",
        "nationality": "Spanish",
        "inst": "Riverside State University",
        "scale": "4.0 GPA (pass 2.0)",
        "gpa": "3.5",
    },
    "anna": {
        "name": "Anna Müller",
        "dob": "2001-11-23",
        "nationality": "German",
        "inst": "Hochschule Berlin Mitte",
        "scale": "German 1.0 - 4.0",
        "gpa": "1.9",
    },
    "kwame": {
        "name": "Kwame Mensah",
        "dob": "1998-01-30",
        "nationality": "Ghanaian",
        "inst": "Lakeside College of Science",
        "scale": "Percentage (pass 40 %)",
        "gpa": "72",
    },
    "chen": {
        "name": "Chen Wei",
        "dob": "2000-09-15",
        "nationality": "Chinese",
        "inst": "Kaveri University of Engineering",
        "scale": "10-point CGPA (pass mark 5.0)",
        "gpa": "8.0",
    },
    "fatima": {
        "name": "Fatima Zahra Benali",
        "dob": "1999-05-02",
        "nationality": "Moroccan",
        "inst": "Northbridge University of Technology",
        "scale": "10-point CGPA (pass mark 5.0)",
        "gpa": "7.9",
    },
}

MONTHS = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]


def long_date(iso: str) -> str:
    y, m, d = iso.split("-")
    return f"{int(d)} {MONTHS[int(m) - 1]} {y}"


def dotted(iso: str) -> str:
    y, m, d = iso.split("-")
    return f"{d}.{m}.{y}"


def slashed(iso: str) -> str:
    y, m, d = iso.split("-")
    return f"{d}/{m}/{y}"


def short(iso: str) -> str:
    y, m, d = iso.split("-")
    return f"{d} {MONTHS[int(m) - 1][:3]} {y}"


DOCS: list[dict] = []
APPLICATIONS: list[dict] = []


def add(file, uploaded_as, true_type, expected, category, lines, title, fields, sources, problem="", person=None):
    DOCS.append(
        {
            "file": file,
            "uploaded_as": uploaded_as,
            "true_type": true_type,
            "expected_result": expected,
            "category": category,
            "title": title,
            "lines": lines,
            "expected_fields": fields,
            "relevant_sources": sources,
            "problem": problem,
            "person": person,
        }
    )


# ---------------------------------------------------------------- document builders
def degree(
    key,
    p,
    file,
    inst=None,
    issue="2022-07-15",
    category="valid",
    expected="verified",
    problem="",
    degree_name="Bachelor of Technology",
    field="Computer Science and Engineering",
):
    inst = inst or p["inst"]
    lines = [
        f"Institution: {inst}",
        "This is to certify that the student named below has been awarded the degree.",
        f"Name: {p['name']}",
        f"Date of birth: {long_date(p['dob'])}",
        f"Degree awarded: {degree_name}",
        f"Field of study: {field}",
        f"Date of issue: {long_date(issue)}",
        "Signed: Registrar (seal)",
    ]
    add(
        file,
        "Degree certificate",
        "degree_certificate",
        expected,
        category,
        lines,
        "DEGREE CERTIFICATE",
        {
            "full_name": p["name"],
            "date_of_birth": p["dob"],
            "institution": inst,
            "degree": degree_name,
            "issue_date": issue,
        },
        ["recognized_institutions.md"],
        problem,
        key,
    )


def transcript(
    key,
    p,
    file,
    name=None,
    gpa=None,
    total=None,
    module_sum_ok=True,
    issue="2022-07-15",
    category="valid",
    expected="verified",
    problem="",
    with_gpa=True,
):
    name = name or p["name"]
    gpa = gpa or p["gpa"]
    semesters = 6
    total_ects = total or semesters * 30
    lines = [
        f"Institution: {p['inst']}",
        f"Student name: {name}",
        f"Date of birth: {dotted(p['dob'])}",
        "Programme: Bachelor in Computer Science",
    ]
    # every semester has 5 modules with 6 ECTS; manipulated version: the last semester is missing,
    # so the module credits (150) do not add up to the total (180)
    listed = semesters if module_sum_ok else semesters - 1
    for s in range(1, listed + 1):
        lines.append(f"Semester {s}: " + "; ".join(f"M{s}.{i + 1} (6 ECTS)" for i in range(5)))
    lines.append(f"Total ECTS: {total_ects}")
    if with_gpa:
        lines.append(f"Cumulative GPA: {gpa}")
    lines += [f"Grading scale: {p['scale']}", f"Date of issue: {dotted(issue)}"]
    fields = {
        "full_name": name,
        "date_of_birth": p["dob"],
        "institution": p["inst"],
        "total_ects": str(total_ects),
        "issue_date": issue,
    }
    if with_gpa:
        fields["gpa"] = gpa
    add(
        file,
        "Transcript of records",
        "transcript",
        expected,
        category,
        lines,
        "TRANSCRIPT OF RECORDS",
        fields,
        ["recognized_institutions.md", "grade_conversion.md"],
        problem,
        key,
    )


def ielts(
    key,
    p,
    file,
    bands=(7.5, 7.0, 6.5, 7.0),
    overall=None,
    test_date="2026-03-10",
    dob=None,
    test_name="IELTS Academic",
    category="valid",
    expected="verified",
    problem="",
    uploaded_as="Language certificate",
):
    import math

    avg = sum(bands) / 4
    overall = overall if overall is not None else math.floor(avg * 2 + 0.5) / 2
    dob = dob or p["dob"]
    lines = [
        f"Test name: {test_name}",
        f"Candidate name: {p['name']}",
        f"Date of birth: {slashed(dob)}",
        f"Test date: {slashed(test_date)}",
        f"Listening: {bands[0]}   Reading: {bands[1]}   Writing: {bands[2]}   Speaking: {bands[3]}",
        f"Overall band score: {overall}",
        f"Test report form number: {test_date[2:4]}XX{zlib.crc32(file.encode()) % 10**6:06d}RAMP001A",
    ]
    add(
        file,
        uploaded_as,
        "language_certificate",
        expected,
        category,
        lines,
        f"{test_name.upper()} - TEST REPORT FORM",
        {
            "full_name": p["name"],
            "date_of_birth": dob,
            "test_name": test_name,
            "overall_score": str(overall),
            "test_date": test_date,
        },
        ["language_requirements.md"],
        problem,
        key,
    )


def toefl(
    key,
    p,
    file,
    sections=(25, 26, 23, 24),
    total=None,
    test_date="2026-01-20",
    category="valid",
    expected="verified",
    problem="",
):
    total = total if total is not None else sum(sections)
    lines = [
        "Test name: TOEFL iBT",
        f"Candidate name: {p['name']}",
        f"Date of birth: {long_date(p['dob'])}",
        f"Test date: {long_date(test_date)}",
        f"Reading: {sections[0]}   Listening: {sections[1]}   Speaking: {sections[2]}   Writing: {sections[3]}",
        f"Total score: {total}",
        f"Certificate number: TF{zlib.crc32(file.encode()) % 10**8:08d}",
    ]
    add(
        file,
        "Language certificate",
        "language_certificate",
        expected,
        category,
        lines,
        "TOEFL iBT SCORE REPORT",
        {
            "full_name": p["name"],
            "date_of_birth": p["dob"],
            "test_name": "TOEFL iBT",
            "overall_score": str(total),
            "test_date": test_date,
        },
        ["language_requirements.md"],
        problem,
        key,
    )


def passport(
    key,
    p,
    file,
    number="X1234567",
    expiry="2031-08-14",
    name_line=None,
    category="valid",
    expected="verified",
    problem="",
):
    surname = p["name"].split()[-1].upper()
    given = " ".join(p["name"].split()[:-1])
    lines = [
        f"Name: {name_line or f'{surname} {given}'}",
        f"Nationality: {p['nationality']}",
        f"Date of birth: {short(p['dob'])}",
        f"Passport number: {number}",
        "Date of issue: 15 Aug 2021",
        f"Date of expiry: {short(expiry)}",
    ]
    add(
        file,
        "Passport / ID card",
        "id_document",
        expected,
        category,
        lines,
        "PASSPORT - SAMPLE DOCUMENT, NOT REAL",
        {"full_name": p["name"], "date_of_birth": p["dob"], "document_number": number, "expiry_date": expiry},
        ["admission_rules.md", "document_templates.md"],
        problem,
        key,
    )


# ---------------------------------------------------------------- the dataset
P = PEOPLE
# 1. valid applications (5 applicants x 4 documents)
for key, lang in [("priya", "ielts"), ("jose", "toefl"), ("anna", "ielts"), ("kwame", "toefl"), ("chen", "ielts")]:
    p = P[key]
    degree(key, p, f"{key}_degree.pdf")
    transcript(key, p, f"{key}_transcript.pdf")
    if lang == "ielts":
        ielts(key, p, f"{key}_ielts.pdf")
    else:
        toefl(key, p, f"{key}_toefl.pdf")
    passport(key, p, f"{key}_passport.pdf", number=f"P{zlib.crc32(key.encode()) % 10**7:07d}")
    APPLICATIONS.append(
        {
            "name": f"valid_{key}",
            "files": [d["file"] for d in DOCS if d["person"] == key],
            "applicant_name": p["name"],
            "expected_result": "verified",
            "category": "valid",
        }
    )

f = P["fatima"]
# 2. invalid (rules not met)
ielts(
    "fatima",
    f,
    "invalid_ielts_low_score.pdf",
    bands=(6.0, 6.0, 5.5, 6.5),
    category="invalid",
    expected="rejected",
    problem="IELTS overall 6.0 is below 6.5",
)
toefl(
    "fatima",
    f,
    "invalid_toefl_low_score.pdf",
    sections=(21, 22, 19, 20),
    category="invalid",
    expected="rejected",
    problem="TOEFL total 82 is below 90",
)
ielts(
    "fatima",
    f,
    "invalid_ielts_band_below_6.pdf",
    bands=(7.5, 7.0, 5.5, 6.5),
    category="invalid",
    expected="rejected",
    problem="overall 6.5 but writing band 5.5 is below 6.0",
)
ielts(
    "fatima",
    f,
    "invalid_ielts_general_training.pdf",
    test_name="IELTS General Training",
    category="invalid",
    expected="rejected",
    problem="IELTS General Training is not accepted",
)
degree(
    "fatima",
    f,
    "invalid_degree_unrecognized.pdf",
    inst="Global Online Degree Academy",
    category="invalid",
    expected="rejected",
    problem="institution is listed as not recognized",
)
degree(
    "fatima",
    f,
    "invalid_degree_unknown_institution.pdf",
    inst="Eastfield Institute of Management",
    category="invalid",
    expected="needs_review",
    problem="institution is not in the knowledge base",
)
transcript(
    "fatima",
    f,
    "invalid_transcript_missing_gpa.pdf",
    with_gpa=False,
    category="invalid",
    expected="needs_review",
    problem="no GPA on the transcript",
)

# 3. expired
ielts(
    "fatima",
    f,
    "expired_ielts.pdf",
    test_date="2023-05-20",
    category="expired",
    expected="rejected",
    problem="IELTS older than 2 years",
)
toefl(
    "fatima",
    f,
    "expired_toefl.pdf",
    test_date="2022-11-03",
    category="expired",
    expected="rejected",
    problem="TOEFL older than 2 years",
)
passport(
    "fatima",
    f,
    "expired_passport.pdf",
    expiry="2025-01-09",
    number="E1234567",
    category="expired",
    expected="rejected",
    problem="passport expired",
)
passport(
    "fatima",
    f,
    "expired_passport_2.pdf",
    expiry="2024-06-30",
    number="E7654321",
    category="expired",
    expected="rejected",
    problem="passport expired",
)

# 4. manipulated (content does not add up)
ielts(
    "fatima",
    f,
    "manipulated_ielts_overall.pdf",
    bands=(6.0, 6.0, 6.5, 6.0),
    overall=7.5,
    category="manipulated",
    expected="rejected",
    problem="overall 7.5 does not match the bands (average 6.0)",
)
toefl(
    "fatima",
    f,
    "manipulated_toefl_total.pdf",
    sections=(20, 22, 21, 22),
    total=101,
    category="manipulated",
    expected="rejected",
    problem="total 101 but the sections add up to 85",
)
transcript(
    "fatima",
    f,
    "manipulated_transcript_ects.pdf",
    total=180,
    module_sum_ok=False,
    category="manipulated",
    expected="rejected",
    problem="modules add up to 150 ECTS, total says 180",
)
degree(
    "fatima",
    f,
    "manipulated_degree_impossible_date.pdf",
    issue="2010-06-30",
    category="manipulated",
    expected="rejected",
    problem="degree issued when the holder was 11 years old",
)
transcript(
    "fatima",
    f,
    "manipulated_transcript_future_date.pdf",
    issue="2027-06-01",
    category="manipulated",
    expected="rejected",
    problem="date of issue is in the future",
)

# 5. wrong document type
degree(
    "fatima",
    f,
    "wrongtype_degree_as_transcript.pdf",
    category="wrong_type",
    expected="needs_review",
    problem="degree certificate uploaded as transcript",
)
DOCS[-1]["uploaded_as"] = "Transcript of records"
ielts(
    "fatima",
    f,
    "wrongtype_ielts_as_passport.pdf",
    category="wrong_type",
    expected="needs_review",
    problem="language certificate uploaded as passport",
    uploaded_as="Passport / ID card",
)

# 6. inconsistent applications (every document is fine on its own)
transcript(
    "priya",
    P["priya"],
    "inconsistent_transcript_name.pdf",
    name="Priya Ramanathan",
    category="inconsistent",
    expected="verified",
    problem="name differs from the other documents",
)
APPLICATIONS.append(
    {
        "name": "inconsistent_name",
        "files": ["priya_degree.pdf", "inconsistent_transcript_name.pdf", "priya_ielts.pdf", "priya_passport.pdf"],
        "applicant_name": "Priya Raman",
        "expected_result": "needs_review",
        "category": "inconsistent",
    }
)
ielts(
    "anna",
    P["anna"],
    "inconsistent_ielts_dob.pdf",
    dob="1999-11-23",
    category="inconsistent",
    expected="verified",
    problem="date of birth differs from the passport",
)
APPLICATIONS.append(
    {
        "name": "inconsistent_dob",
        "files": ["anna_degree.pdf", "anna_transcript.pdf", "inconsistent_ielts_dob.pdf", "anna_passport.pdf"],
        "applicant_name": "Anna Müller",
        "expected_result": "needs_review",
        "category": "inconsistent",
    }
)
# control: different spelling of the same name must NOT be flagged
passport(
    "jose",
    P["jose"],
    "consistent_passport_spelling.pdf",
    name_line="PEREZ Jose",
    number="P7777777",
    category="valid",
    expected="verified",
    problem="same name without accents (must not be flagged)",
)
APPLICATIONS.append(
    {
        "name": "consistent_spelling",
        "files": ["jose_degree.pdf", "jose_transcript.pdf", "jose_toefl.pdf", "consistent_passport_spelling.pdf"],
        "applicant_name": "José Pérez",
        "expected_result": "verified",
        "category": "valid",
    }
)
APPLICATIONS.append(
    {
        "name": "with_expired_certificate",
        "files": ["priya_degree.pdf", "priya_transcript.pdf", "expired_ielts.pdf", "priya_passport.pdf"],
        "applicant_name": "Priya Raman",
        "expected_result": "rejected",
        "category": "expired",
    }
)

# 7. scans and photos (OCR)
for source, target in [
    ("jose_degree.pdf", "scan_degree.png"),
    ("chen_ielts.pdf", "scan_ielts.png"),
    ("kwame_passport.pdf", "scan_passport.png"),
]:
    base = next(d for d in DOCS if d["file"] == source)
    DOCS.append({**base, "file": target, "category": "scan", "problem": "photo without text layer (OCR)"})
blurry = next(d for d in DOCS if d["file"] == "anna_transcript.pdf")
DOCS.append(
    {
        **blurry,
        "file": "scan_blurry_transcript.png",
        "category": "scan",
        "expected_result": "needs_review",
        "problem": "very blurry photo, text is not readable",
        "blurry": True,
    }
)


# ---------------------------------------------------------------- writers
def write_pdf(path: Path, title: str, lines: list[str]) -> None:
    c = canvas.Canvas(str(path), pagesize=A4)
    width, height = A4
    c.setFont("Helvetica-Bold", 15)
    c.drawString(50, height - 70, title)
    c.setFont("Helvetica", 10)
    y = height - 105
    for line in lines:
        while line:
            c.drawString(50, y, line[:105])
            line = line[105:]
            y -= 18
    c.setFont("Helvetica-Oblique", 8)
    c.drawString(50, 40, "Synthetic test document for the DocVerify AI student project.")
    c.save()


def write_scan(path: Path, title: str, lines: list[str], blurry: bool = False) -> None:
    image = Image.new("RGB", (1500, 140 + 52 * len(lines) + 60), "white")
    draw = ImageDraw.Draw(image)
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 28)
        bold = ImageFont.truetype("DejaVuSans-Bold.ttf", 34)
    except OSError:
        font = bold = ImageFont.load_default(size=28)
    draw.text((50, 40), title, fill="black", font=bold)
    for i, line in enumerate(lines):
        draw.text((50, 120 + i * 52), line[:95], fill="black", font=font)
    if blurry:
        image = image.resize((image.width // 8, image.height // 8)).filter(ImageFilter.GaussianBlur(2))
        image = image.resize((1500, image.height * 8))
    image.save(path)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    for old in OUT.glob("*"):
        old.unlink()
    for doc in DOCS:
        if doc["file"].endswith(".png"):
            write_scan(OUT / doc["file"], doc["title"], doc["lines"], doc.get("blurry", False))
        else:
            write_pdf(OUT / doc["file"], doc["title"], doc["lines"])
    labels = {
        "documents": [{k: v for k, v in d.items() if k not in {"lines", "title", "blurry"}} for d in DOCS],
        "applications": APPLICATIONS,
        "programme": "MSc Data Science",
        "evaluation_date": "2026-12-15",
    }
    (OUT / "labels.json").write_text(json.dumps(labels, indent=2, ensure_ascii=False))
    counts: dict[str, int] = {}
    for d in DOCS:
        counts[d["category"]] = counts.get(d["category"], 0) + 1
    print(f"{len(DOCS)} documents, {len(APPLICATIONS)} applications:", counts)
