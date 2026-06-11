"""
Load and parse existing deviation reports (.doc, .docx) and PDFs.
Extracts text content that the agent uses as style reference.
"""
from __future__ import annotations

from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional, List

from app.config import settings


@dataclass
class DeviationExample:
    """A parsed deviation report used as a style/content reference."""
    filename: str
    full_text: str
    # Rough section mapping - best effort extraction
    sections: dict[str, str] = field(default_factory=dict)


def extract_docx(path: Path) -> str:
    """Extract text from a .docx file."""
    from docx import Document
    doc = Document(str(path))
    paragraphs = []
    for para in doc.paragraphs:
        if para.text.strip():
            paragraphs.append(para.text.strip())
    # Also extract text from tables
    for table in doc.tables:
        for row in table.rows:
            row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
            if row_text:
                paragraphs.append(row_text)
    return "\n".join(paragraphs)


def extract_doc(path: Path) -> str:
    """Extract text from a .doc file (legacy format)."""
    import subprocess
    try:
        # Try antiword first (most reliable for .doc)
        result = subprocess.run(
            ["antiword", str(path)],
            capture_output=True, text=True, timeout=30,
        )
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout.strip()
    except FileNotFoundError:
        pass

    try:
        # Fallback: textutil on macOS
        result = subprocess.run(
            ["textutil", "-convert", "txt", "-stdout", str(path)],
            capture_output=True, text=True, timeout=30,
        )
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout.strip()
    except FileNotFoundError:
        pass

    return f"[Could not extract text from {path.name} - install antiword or use macOS textutil]"


def extract_pdf(path: Path) -> str:
    """Extract text from a PDF file."""
    import fitz  # PyMuPDF
    doc = fitz.open(str(path))
    text_parts = []
    for page in doc:
        text_parts.append(page.get_text())
    doc.close()
    return "\n".join(text_parts)


async def extract_uploaded_file(upload_file) -> tuple[str, str]:
    """Extract text from an uploaded file (UploadFile from FastAPI).
    Returns (filename, extracted_text)."""
    import tempfile
    content = await upload_file.read()
    filename = upload_file.filename or "unknown"
    suffix = Path(filename).suffix.lower()

    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(content)
        tmp_path = Path(tmp.name)

    try:
        if suffix == ".pdf":
            text = extract_pdf(tmp_path)
        elif suffix == ".docx":
            text = extract_docx(tmp_path)
        elif suffix == ".doc":
            text = extract_doc(tmp_path)
        elif suffix in (".txt", ".csv", ".log"):
            text = content.decode("utf-8", errors="replace")
        else:
            text = f"[Unsupported file type: {suffix}]"
    finally:
        tmp_path.unlink(missing_ok=True)

    return filename, text


def load_deviation_examples() -> list[DeviationExample]:
    """Load all deviation examples from the data/examples folder."""
    examples = []
    examples_dir = settings.examples_dir

    if not examples_dir.exists():
        return examples

    for filepath in sorted(examples_dir.iterdir()):
        if filepath.name.startswith("."):
            continue

        text = ""
        if filepath.suffix.lower() == ".docx":
            text = extract_docx(filepath)
        elif filepath.suffix.lower() == ".doc":
            text = extract_doc(filepath)
        elif filepath.suffix.lower() == ".pdf":
            text = extract_pdf(filepath)

        if text:
            examples.append(DeviationExample(
                filename=filepath.name,
                full_text=text,
            ))

    return examples


def load_sop_text() -> str:
    """Load the SOP document text."""
    sop_dir = settings.sop_dir
    for filepath in sop_dir.iterdir():
        if filepath.suffix.lower() == ".pdf":
            return extract_pdf(filepath)
    return ""


def load_template_text() -> str:
    """Load the template document text."""
    template_dir = settings.template_dir
    for filepath in template_dir.iterdir():
        if filepath.suffix.lower() == ".pdf":
            return extract_pdf(filepath)
    return ""


# Singleton cache
_examples_cache: Optional[List[DeviationExample]] = None
_sop_cache: Optional[str] = None


def get_examples() -> list[DeviationExample]:
    global _examples_cache
    if _examples_cache is None:
        _examples_cache = load_deviation_examples()
    return _examples_cache


def get_sop_text() -> str:
    global _sop_cache
    if _sop_cache is None:
        _sop_cache = load_sop_text()
    return _sop_cache
