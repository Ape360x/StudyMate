"""
Simple PDF text extraction.
"""

from typing import Optional
from io import BytesIO

try:
    from pypdf import PdfReader
    HAS_PYPDF = True
except ImportError:
    HAS_PYPDF = False


def extract_text_from_pdf(file_bytes: bytes) -> str:
    if not HAS_PYPDF:
        return "Error: pypdf is not installed. Run: pip install pypdf"

    try:
        reader = PdfReader(BytesIO(file_bytes))
        pages = []
        for i, page in enumerate(reader.pages):
            text = page.extract_text() or ""
            if text.strip():
                pages.append(f"--- Page {i+1} ---\n{text.strip()}")
        full = "\n\n".join(pages)
        return full if full.strip() else "No readable text found in this PDF."
    except Exception as e:
        return f"Error reading PDF: {e}"


def truncate_text(text: str, max_chars: int = 12000) -> str:
    """Keep the prompt under typical context limits for free models."""
    if len(text) <= max_chars:
        return text
    return text[:max_chars] + "\n\n[... content truncated for length ...]"
