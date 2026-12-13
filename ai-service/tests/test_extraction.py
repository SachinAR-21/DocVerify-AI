import shutil

import pytest

from app.extraction import extract_text
from tests.conftest import sample


def test_pdf_text():
    text, method = extract_text("degree_valid.pdf", sample("degree_valid.pdf"))
    assert method == "pdf-text"
    assert "Northbridge University of Technology" in text


@pytest.mark.skipif(shutil.which("tesseract") is None, reason="Tesseract is not installed")
def test_ocr_on_image():
    text, method = extract_text("degree_scan.png", sample("degree_scan.png"))
    assert method == "ocr"
    assert "Priya Raman" in text


def test_broken_file_returns_empty_text():
    assert extract_text("broken.pdf", b"%PDF-not really") == ("", "none")


def test_unknown_extension():
    assert extract_text("file.docx", b"abc") == ("", "none")
