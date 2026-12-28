from io import BytesIO

import pytest
from pypdf import PdfWriter
from pypdf.errors import PdfReadError

from app.ingestion.pdf_loader import extract_pdf_pages, sanitize_extracted_text


def test_empty_pdf_page_is_rejected_as_non_extractable() -> None:
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    output = BytesIO()
    writer.write(output)

    with pytest.raises(ValueError, match="No extractable text"):
        extract_pdf_pages(output.getvalue())


def test_invalid_pdf_is_rejected() -> None:
    with pytest.raises(PdfReadError):
        extract_pdf_pages(b"not a pdf")


def test_sanitizer_removes_nul_bytes_without_changing_other_text() -> None:
    assert sanitize_extracted_text("  QLoRA\x00 uses NF4.  ") == "QLoRA uses NF4."
