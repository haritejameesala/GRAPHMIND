from io import BytesIO

import pytest
from pypdf import PdfWriter
from pypdf.errors import PdfReadError

from app.ingestion.pdf_loader import extract_pdf_pages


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
