"""PDF document ingestion via PyMuPDF."""

from __future__ import annotations

import re
from pathlib import Path

from rikuy.core.provenance import sha256_of_file
from rikuy.ingest.base import Document, Section


def load_pdf_document(
    pdf_path: Path,
    section_pattern: str | None = None,
    fallback_chunk_pages: int = 5,
) -> Document:
    """Load a PDF document, detecting section boundaries.

    Section detection strategy (in order of preference):
    1. Font-size based: headings are typically larger than body text.
    2. Regex pattern: if section_pattern is provided, match against extracted text.
    3. Fallback: chunk by page groups.

    Args:
        pdf_path: Path to the PDF file.
        section_pattern: Optional regex for detecting section headings in text.
        fallback_chunk_pages: Number of pages per chunk if no sections detected.

    Returns:
        A Document with detected sections.
    """
    import fitz  # pymupdf

    doc = fitz.open(str(pdf_path))
    file_hash = sha256_of_file(pdf_path)

    # First pass: extract all text blocks with font metadata
    page_texts = []
    all_blocks = []
    for page_num in range(len(doc)):
        page = doc[page_num]
        blocks = page.get_text("dict", flags=fitz.TEXT_PRESERVE_WHITESPACE)["blocks"]
        page_text_parts = []
        for block in blocks:
            if block.get("type") != 0:  # skip images
                continue
            for line in block.get("lines", []):
                line_text = ""
                max_size = 0
                for span in line.get("spans", []):
                    line_text += span.get("text", "")
                    max_size = max(max_size, span.get("size", 0))
                if line_text.strip():
                    all_blocks.append({
                        "text": line_text.strip(),
                        "size": max_size,
                        "page": page_num,
                        "bold": any(
                            "bold" in span.get("font", "").lower()
                            for line_inner in block.get("lines", [])
                            for span in line_inner.get("spans", [])
                        ),
                    })
                    page_text_parts.append(line_text.strip())
        page_texts.append("\n".join(page_text_parts))

    doc.close()

    if not all_blocks:
        return Document(
            title=pdf_path.stem,
            sections=[],
            source_path=str(pdf_path),
            format="pdf",
            metadata={"sha256": file_hash},
        )

    # Determine body text size (most common font size)
    size_counts: dict[float, int] = {}
    for b in all_blocks:
        s = round(b["size"], 1)
        size_counts[s] = size_counts.get(s, 0) + len(b["text"])
    body_size = max(size_counts, key=size_counts.get) if size_counts else 12.0

    # Section detection strategy: prefer explicit pattern when provided
    sections = []

    if section_pattern:
        sections = _detect_sections_by_regex(page_texts, section_pattern)

    if not sections:
        sections = _detect_sections_by_font(all_blocks, body_size)

    if not sections:
        sections = _chunk_by_pages(page_texts, fallback_chunk_pages, pdf_path.stem)

    # Assign hashes and indices
    for i, s in enumerate(sections):
        s.index = i
        s.source_file = pdf_path.name

    return Document(
        title=pdf_path.stem,
        sections=sections,
        source_path=str(pdf_path),
        format="pdf",
        metadata={"sha256": file_hash, "num_pages": len(page_texts)},
    )


def _detect_sections_by_font(
    blocks: list[dict], body_size: float
) -> list[Section]:
    """Detect sections using font size — headings are larger than body."""
    heading_threshold = body_size * 1.15  # 15% larger than body text

    # Find candidate headings
    headings = []
    for i, b in enumerate(blocks):
        if b["size"] >= heading_threshold and len(b["text"]) < 200:
            # Likely a heading
            headings.append(i)

    if len(headings) < 2:
        return []

    sections = []
    for h_idx, block_idx in enumerate(headings):
        name = blocks[block_idx]["text"]
        # Collect text until next heading
        end_idx = headings[h_idx + 1] if h_idx + 1 < len(headings) else len(blocks)
        text_parts = [blocks[j]["text"] for j in range(block_idx + 1, end_idx)]
        text = "\n".join(text_parts)

        if text.strip():
            sections.append(Section(name=name, text=text))

    return sections


def _detect_sections_by_regex(
    page_texts: list[str], pattern: str
) -> list[Section]:
    """Detect sections using a regex pattern applied to page text."""
    compiled = re.compile(pattern, re.MULTILINE)
    full_text = "\n\n".join(page_texts)

    matches = list(compiled.finditer(full_text))
    if len(matches) < 2:
        return []

    # Build all candidate sections
    candidates = []
    for i, match in enumerate(matches):
        name = match.group(0).strip()
        start = match.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(full_text)
        text = full_text[start:end].strip()

        if text:
            # Try to enrich the section name with the following line
            # (e.g., "Chapter 1\nIntroduction" → "Chapter 1: Introduction")
            first_line = text.split("\n")[0].strip()
            if first_line and len(first_line) < 100 and not first_line[0].isdigit():
                name = f"{name}: {first_line}"
                text = "\n".join(text.split("\n")[1:]).strip()

            candidates.append(Section(name=name, text=text))

    # When the same heading appears multiple times (e.g., ToC entry + actual
    # chapter), keep only the longest instance of each heading.
    best: dict[str, Section] = {}
    for s in candidates:
        if s.name not in best or len(s.text) > len(best[s.name].text):
            best[s.name] = s

    # Filter very short sections (likely ToC fragments or stray matches)
    min_words = 200
    sections = [s for s in best.values() if s.word_count >= min_words]

    # Sort by position in the original text
    sections.sort(key=lambda s: full_text.index(s.text[:50]) if s.text[:50] in full_text else 0)

    return sections


def _chunk_by_pages(
    page_texts: list[str], chunk_size: int, doc_name: str
) -> list[Section]:
    """Fallback: chunk document by groups of pages."""
    sections = []
    for start in range(0, len(page_texts), chunk_size):
        end = min(start + chunk_size, len(page_texts))
        text = "\n\n".join(page_texts[start:end])
        if text.strip():
            name = f"{doc_name} pp. {start + 1}-{end}"
            sections.append(Section(name=name, text=text))

    return sections
