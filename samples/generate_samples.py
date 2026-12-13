"""Generates the synthetic test documents in this folder (no real personal data).

Run:  pip install reportlab pillow  &&  python samples/generate_samples.py
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

OUT = Path(__file__).parent

NAME = "Priya Raman"

DOCUMENTS = {
    "degree_valid.pdf": (
        "DEGREE CERTIFICATE",
        [
            "Institution: Northbridge University of Technology",
            "This is to certify that the student named below has been awarded the degree.",
            f"Name: {NAME}",
            "Date of birth: 12 March 2000",
            "Degree awarded: Bachelor of Technology",
            "Field of study: Computer Science and Engineering",
            "Final grade: First Class with Distinction (CGPA 8.4)",
            "Date of issue: 15 July 2022",
            "Signed: Registrar (seal)",
        ],
    ),
    "transcript_valid.pdf": (
        "TRANSCRIPT OF RECORDS",
        [
            "Institution: Northbridge University of Technology",
            f"Student name: {NAME}",
            "Date of birth: 12.03.2000",
            "Programme: B.Tech Computer Science and Engineering",
            "Courses: Programming 1 (6 ECTS, 9.0) | Mathematics 1 (6 ECTS, 8.0) | Databases (6 ECTS, 8.5)",
            "Machine Learning (6 ECTS, 9.0) | Statistics (6 ECTS, 7.5) | ... (all 40 courses listed)",
            "Total ECTS: 240",
            "Cumulative GPA: 8.4",
            "Grading scale: 10-point CGPA (pass mark 5.0)",
            "Date of issue: 15.07.2022",
        ],
    ),
    "ielts_valid.pdf": (
        "IELTS ACADEMIC - TEST REPORT FORM",
        [
            "Test name: IELTS Academic",
            f"Candidate name: {NAME}",
            "Date of birth: 12/03/2000",
            "Test date: 10/03/2026",
            "Listening: 7.5   Reading: 7.0   Writing: 6.5   Speaking: 7.0",
            "Overall band score: 7.0",
            "Test report form number: 26IN004512RAMP001A",
        ],
    ),
    "passport_sample.pdf": (
        "PASSPORT - SAMPLE DOCUMENT, NOT REAL",
        [
            "Name: RAMAN Priya",
            "Nationality: Indian",
            "Date of birth: 12 Mar 2000",
            "Passport number: X1234567",
            "Date of issue: 15 Aug 2021",
            "Date of expiry: 14 Aug 2031",
        ],
    ),
    # ------------------------------------------------ documents with problems
    "ielts_low_score.pdf": (
        "IELTS ACADEMIC - TEST REPORT FORM",
        [
            "Test name: IELTS Academic",
            f"Candidate name: {NAME}",
            "Date of birth: 12/03/2000",
            "Test date: 02/02/2026",
            "Listening: 6.0   Reading: 6.0   Writing: 5.5   Speaking: 6.5",
            "Overall band score: 6.0",
            "Test report form number: 26IN000777RAMP002B",
        ],
    ),
    "ielts_expired.pdf": (
        "IELTS ACADEMIC - TEST REPORT FORM",
        [
            "Test name: IELTS Academic",
            f"Candidate name: {NAME}",
            "Date of birth: 12/03/2000",
            "Test date: 20/05/2023",
            "Listening: 7.0   Reading: 7.0   Writing: 6.5   Speaking: 7.0",
            "Overall band score: 7.0",
            "Test report form number: 23IN001234RAMP001A",
        ],
    ),
    "transcript_name_mismatch.pdf": (
        "TRANSCRIPT OF RECORDS",
        [
            "Institution: Northbridge University of Technology",
            "Student name: Priya Ramanathan",
            "Date of birth: 12.03.2000",
            "Programme: B.Tech Computer Science and Engineering",
            "Total ECTS: 240",
            "Cumulative GPA: 8.4",
            "Grading scale: 10-point CGPA (pass mark 5.0)",
            "Date of issue: 15.07.2022",
        ],
    ),
    "degree_unrecognized.pdf": (
        "DEGREE CERTIFICATE",
        [
            "Institution: Global Online Degree Academy",
            "This is to certify that the student named below has been awarded the degree.",
            f"Name: {NAME}",
            "Date of birth: 12 March 2000",
            "Degree awarded: Bachelor of Science",
            "Field of study: Data Analytics",
            "Date of issue: 01 June 2022",
        ],
    ),
    "passport_expired.pdf": (
        "PASSPORT - SAMPLE DOCUMENT, NOT REAL",
        [
            "Name: RAMAN Priya",
            "Nationality: Indian",
            "Date of birth: 12 Mar 2000",
            "Passport number: X7654321",
            "Date of issue: 10 Jan 2015",
            "Date of expiry: 09 Jan 2025",
        ],
    ),
}


def write_pdf(path: Path, title: str, lines: list[str]) -> None:
    c = canvas.Canvas(str(path), pagesize=A4)
    width, height = A4
    c.setFont("Helvetica-Bold", 16)
    c.drawString(60, height - 80, title)
    c.setFont("Helvetica", 11)
    y = height - 120
    for line in lines:
        c.drawString(60, y, line)
        y -= 22
    c.setFont("Helvetica-Oblique", 8)
    c.drawString(60, 40, "Synthetic test document for the DocVerify AI student project.")
    c.save()


def write_scan(path: Path, title: str, lines: list[str]) -> None:
    """A 'photo' of a document (PNG without a text layer), to test OCR."""
    image = Image.new("RGB", (1240, 900), "white")
    draw = ImageDraw.Draw(image)
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 30)
        bold = ImageFont.truetype("DejaVuSans-Bold.ttf", 38)
    except OSError:
        font = bold = ImageFont.load_default(size=30)
    draw.text((60, 50), title, fill="black", font=bold)
    for i, line in enumerate(lines):
        draw.text((60, 140 + i * 50), line, fill="black", font=font)
    image.save(path)


if __name__ == "__main__":
    for filename, (title, lines) in DOCUMENTS.items():
        write_pdf(OUT / filename, title, lines)
    title, lines = DOCUMENTS["degree_valid.pdf"]
    write_scan(OUT / "degree_scan.png", title, [line for line in lines if not line.startswith("This is")])
    print("written:", ", ".join(sorted(p.name for p in OUT.glob("*.p*"))))
