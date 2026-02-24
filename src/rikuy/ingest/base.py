"""Base document abstraction for all ingestion formats."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Section:
    """A section of a document."""

    name: str
    text: str
    source_file: str = ""
    index: int = 0
    sha256: str = ""
    metadata: dict = field(default_factory=dict)

    @property
    def line_count(self) -> int:
        return len(self.text.splitlines())

    @property
    def char_count(self) -> int:
        return len(self.text)

    @property
    def word_count(self) -> int:
        return len(self.text.split())


@dataclass
class Document:
    """A document composed of ordered sections.

    This is the universal interface that all judges operate on.
    Format-specific ingestion produces Document instances.
    """

    title: str
    sections: list[Section]
    source_path: str = ""
    format: str = ""  # "latex", "pdf", "plaintext"
    metadata: dict = field(default_factory=dict)

    @property
    def full_text(self) -> str:
        """Concatenate all sections into a single string."""
        separator = "=" * 72
        parts = []
        for i, section in enumerate(self.sections):
            parts.append(f"\n{separator}")
            parts.append(f"SECTION {i + 1}: {section.name}")
            parts.append(f"{separator}\n")
            parts.append(section.text)
            parts.append("")

        parts.append(f"\n{separator}")
        parts.append("END OF DOCUMENT")
        parts.append(f"{separator}\n")
        return "\n".join(parts)

    @property
    def total_chars(self) -> int:
        return sum(s.char_count for s in self.sections)

    @property
    def total_words(self) -> int:
        return sum(s.word_count for s in self.sections)

    def section_by_name(self, name: str) -> Section | None:
        """Find a section by name (case-insensitive substring match)."""
        name_lower = name.lower()
        for s in self.sections:
            if name_lower in s.name.lower():
                return s
        return None
