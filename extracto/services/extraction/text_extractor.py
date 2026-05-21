"""Text extraction from uploaded files.

Handles:
- PDF → text via PyMuPDF (fitz), falls back to Tesseract OCR for scanned PDFs
- Images (PNG/JPG) → text via Tesseract OCR
- Plain text / Markdown → passthrough

The extracted text is what gets sent to the LLM for structured extraction.
"""

from __future__ import annotations

import structlog

from extracto.core.exceptions import UnsupportedFileType

logger = structlog.get_logger()

SUPPORTED_MIME_TYPES = frozenset(
    {
        "application/pdf",
        "image/png",
        "image/jpeg",
        "image/tiff",
        "text/plain",
    }
)


def extract_text(content: bytes, mime_type: str) -> str:
    """Extract plain text from file bytes based on MIME type."""
    if mime_type not in SUPPORTED_MIME_TYPES:
        raise UnsupportedFileType(
            f"Unsupported file type: {mime_type}. "
            f"Supported: {', '.join(sorted(SUPPORTED_MIME_TYPES))}"
        )

    if mime_type == "application/pdf":
        return _extract_from_pdf(content)
    elif mime_type.startswith("image/"):
        return _extract_from_image(content)
    else:
        return content.decode("utf-8", errors="replace")


def _extract_from_pdf(content: bytes) -> str:
    """Extract text from PDF. Uses PyMuPDF first, Tesseract as fallback."""
    import fitz

    doc = fitz.open(stream=content, filetype="pdf")
    pages: list[str] = []
    has_text = False

    for page_num, page in enumerate(doc, start=1):
        text = page.get_text("text").strip()
        if text:
            has_text = True
            pages.append(f"[Page {page_num}]\n{text}")

    doc.close()

    if has_text:
        return "\n\n".join(pages)

    # Scanned PDF — no text layer. Fall back to OCR on rendered images.
    logger.info("pdf_no_text_layer, falling back to OCR")
    return _ocr_pdf(content)


def _ocr_pdf(content: bytes) -> str:
    """Render each PDF page as an image and OCR it."""
    import fitz
    from PIL import Image
    import io
    import pytesseract

    doc = fitz.open(stream=content, filetype="pdf")
    pages: list[str] = []

    for page_num, page in enumerate(doc, start=1):
        # Render page at 300 DPI for OCR quality
        pix = page.get_pixmap(dpi=300)
        img = Image.open(io.BytesIO(pix.tobytes("png")))
        text = pytesseract.image_to_string(img).strip()
        if text:
            pages.append(f"[Page {page_num}]\n{text}")

    doc.close()
    return "\n\n".join(pages)


def _extract_from_image(content: bytes) -> str:
    """OCR an image file."""
    import io

    import pytesseract
    from PIL import Image

    img = Image.open(io.BytesIO(content))
    return pytesseract.image_to_string(img).strip()
