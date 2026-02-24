"""Auto-detect document format and load accordingly."""

from __future__ import annotations

from pathlib import Path

from rikuy.ingest.base import Document


def load_document(
    path: Path,
    format: str | None = None,
    section_pattern: str | None = None,
    fallback_chunk_pages: int = 5,
    preferred_order: list[str] | None = None,
) -> Document:
    """Load a document, auto-detecting format from extension if needed.

    Args:
        path: Path to document file or directory (for LaTeX).
        format: Explicit format override ("latex", "pdf", "plaintext").
        section_pattern: Regex for section boundary detection.
        fallback_chunk_pages: Pages per chunk for PDF fallback.
        preferred_order: Section file ordering for LaTeX.
    """
    if format is None:
        format = _detect_format(path)

    if format == "latex":
        from rikuy.ingest.latex import load_latex_document
        doc_path = path if path.is_dir() else path.parent
        return load_latex_document(doc_path, preferred_order=preferred_order)

    elif format == "pdf":
        from rikuy.ingest.pdf import load_pdf_document
        return load_pdf_document(
            path,
            section_pattern=section_pattern,
            fallback_chunk_pages=fallback_chunk_pages,
        )

    elif format == "plaintext":
        from rikuy.ingest.plaintext import load_plaintext_document
        return load_plaintext_document(path, section_pattern=section_pattern)

    else:
        raise ValueError(f"Unknown document format: {format}")


def _detect_format(path: Path) -> str:
    """Detect format from path."""
    if path.is_dir():
        # Directory → LaTeX project
        return "latex"

    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return "pdf"
    elif suffix in (".tex", ".latex"):
        return "latex"
    elif suffix in (".txt", ".md", ".rst"):
        return "plaintext"
    else:
        return "plaintext"
