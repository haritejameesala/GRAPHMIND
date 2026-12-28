from dataclasses import dataclass
from io import BytesIO

from pypdf import PdfReader

MAX_PDF_PAGES = 500
MAX_EXTRACTED_CHARACTERS = 5_000_000


@dataclass(frozen=True, slots=True)
class ExtractedPage:
    page_number: int
    text: str


def sanitize_extracted_text(text: str) -> str:
    """Remove characters PostgreSQL TEXT cannot represent and trim page edges."""
    return text.replace("\x00", "").strip()


def extract_pdf_pages(pdf_bytes: bytes) -> list[ExtractedPage]:
    """Extract text with 1-based PDF page provenance. OCR is intentionally unsupported."""
    reader = PdfReader(BytesIO(pdf_bytes), strict=True)
    if reader.is_encrypted:
        raise ValueError("Encrypted PDFs are not supported")
    if len(reader.pages) > MAX_PDF_PAGES:
        raise ValueError(f"PDF exceeds the {MAX_PDF_PAGES}-page limit")

    pages: list[ExtractedPage] = []
    extracted_characters = 0
    for page_number, page in enumerate(reader.pages, start=1):
        text = sanitize_extracted_text(page.extract_text() or "")
        extracted_characters += len(text)
        if extracted_characters > MAX_EXTRACTED_CHARACTERS:
            raise ValueError("Extracted PDF text exceeds the 5-million-character limit")
        if text:
            pages.append(ExtractedPage(page_number=page_number, text=text))

    if not pages:
        raise ValueError("No extractable text found; scanned PDFs require OCR and are unsupported")

    return pages
