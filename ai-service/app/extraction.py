"""Text extraction: direct PDF text, or OCR with Tesseract for scans and photos."""

import io
import logging
from pathlib import Path

from PIL import Image
from pypdf import PdfReader

log = logging.getLogger(__name__)

MIN_TEXT_CHARS = 30  # below this a PDF is treated as a scan


def _ocr_image(image: Image.Image) -> str:
    import pytesseract  # imported here so the service still starts without Tesseract

    return pytesseract.image_to_string(image.convert("L"))


def _ocr_pdf(data: bytes, max_pages: int = 5) -> str:
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(data)
    texts = []
    for index in range(min(len(pdf), max_pages)):
        image = pdf[index].render(scale=2).to_pil()
        texts.append(_ocr_image(image))
    return "\n".join(texts)


def extract_text(filename: str, data: bytes) -> tuple[str, str]:
    """Returns (text, method). method is pdf-text, ocr or none."""
    ext = Path(filename).suffix.lower()
    try:
        if ext == ".pdf":
            reader = PdfReader(io.BytesIO(data))
            text = "\n".join(page.extract_text() or "" for page in reader.pages)
            if len(text.strip()) >= MIN_TEXT_CHARS:
                return text.strip(), "pdf-text"
            return _ocr_pdf(data).strip(), "ocr"
        if ext in {".png", ".jpg", ".jpeg"}:
            return _ocr_image(Image.open(io.BytesIO(data))).strip(), "ocr"
        if ext in {".txt", ".md"}:
            return data.decode("utf-8", errors="ignore").strip(), "plain-text"
    except Exception as exc:  # broken file, missing tesseract, ...
        log.warning("text extraction failed for %s: %s", filename, exc)
    return "", "none"
