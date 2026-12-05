"""
Simple PDF text extraction + safe chunking for free-tier LLM limits.
"""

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


def truncate_text(text: str, max_chars: int = 14000) -> str:
    """
    Default ~14k chars to stay under Groq free-tier ~8k TPM input limits.
    """
    if len(text) <= max_chars:
        return text
    return text[:max_chars] + "\n\n[... content truncated for length ...]"


def chunk_text(text: str, chunk_size: int = 10000, overlap: int = 500) -> list:
    """Split long materials into chunks for quiz generation under token limits."""
    text = (text or "").strip()
    if not text:
        return []
    if len(text) <= chunk_size:
        return [text]
    chunks = []
    start = 0
    n = len(text)
    while start < n:
        end = min(start + chunk_size, n)
        chunks.append(text[start:end])
        if end >= n:
            break
        start = max(0, end - overlap)
    return chunks
