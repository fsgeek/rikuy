"""Plain text document ingestion."""

from __future__ import annotations

import re
from pathlib import Path

from rikuy.core.provenance import sha256_of_file
from rikuy.ingest.base import Document, Section


def load_plaintext_document(
    text_path: Path,
    section_pattern: str | None = None,
) -> Document:
    """Load a plain text document.

    If section_pattern is provided, uses it to split into sections.
    Otherwise treats the entire file as one section.
    """
    text = text_path.read_text()
    file_hash = sha256_of_file(text_path)

    if section_pattern:
        compiled = re.compile(section_pattern, re.MULTILINE)
        matches = list(compiled.finditer(text))

        if len(matches) >= 2:
            sections = []
            for i, match in enumerate(matches):
                name = match.group(0).strip()
                start = match.end()
                end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
                section_text = text[start:end].strip()
                if section_text:
                    sections.append(Section(
                        name=name,
                        text=section_text,
                        source_file=text_path.name,
                        index=len(sections),
                        sha256=file_hash,
                    ))

            return Document(
                title=text_path.stem,
                sections=sections,
                source_path=str(text_path),
                format="plaintext",
                metadata={"sha256": file_hash},
            )

    # Single section fallback
    return Document(
        title=text_path.stem,
        sections=[Section(
            name=text_path.stem,
            text=text,
            source_file=text_path.name,
            index=0,
            sha256=file_hash,
        )],
        source_path=str(text_path),
        format="plaintext",
        metadata={"sha256": file_hash},
    )
