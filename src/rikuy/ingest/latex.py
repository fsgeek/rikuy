"""LaTeX document ingestion.

Extracted from ai-honesty/scripts/redundancy_judge.py (strip_latex_to_text)
and adversarial_judge.py (load_tex_files).
"""

from __future__ import annotations

import re
from pathlib import Path

from rikuy.core.provenance import sha256_of_file
from rikuy.ingest.base import Document, Section


def strip_latex_to_text(latex: str) -> str:
    """Strip LaTeX commands to plain text, preserving section structure.

    Keeps section/subsection headings as markdown-style headers.
    Removes commands, environments, comments, and math markup while
    preserving readable text content.
    """
    text = latex

    # Remove LaTeX comments
    text = re.sub(r'(?m)^%.*$', '', text)
    text = re.sub(r'(?<!\\)%.*$', '', text, flags=re.MULTILINE)

    # Section commands → markdown headers
    text = re.sub(r'\\section\*?\{([^}]*)\}', r'\n# \1\n', text)
    text = re.sub(r'\\subsection\*?\{([^}]*)\}', r'\n## \1\n', text)
    text = re.sub(r'\\subsubsection\*?\{([^}]*)\}', r'\n### \1\n', text)

    # Project-specific: \fakepara → bold
    text = re.sub(r'\\fakepara\{([^}]*)\}', r'\n**\1**', text)

    # Labels
    text = re.sub(r'\\label\{[^}]*\}', '', text)

    # References and citations
    text = re.sub(r'\\(?:ref|eqref|autoref)\{[^}]*\}', '[ref]', text)
    text = re.sub(r'\\cite[tp]?\{[^}]*\}', '[citation]', text)
    text = re.sub(r'~\\cite[tp]?\{[^}]*\}', ' [citation]', text)

    # Formatting commands — keep content
    text = re.sub(r'\\(?:emph|textbf|textit|texttt|textsc)\{([^}]*)\}', r'\1', text)
    text = re.sub(
        r'\\(?:small|large|Large|LARGE|footnotesize|scriptsize|tiny|normalsize)\b',
        '', text,
    )
    text = re.sub(r'\{\\(?:bf|it|em|tt|sc|sl)\s+([^}]*)\}', r'\1', text)

    # Math
    text = re.sub(r'\$([^$]+)\$', r' \1 ', text)
    text = re.sub(r'\\\[.*?\\\]', ' [equation] ', text, flags=re.DOTALL)
    text = re.sub(r'\$\$.*?\$\$', ' [equation] ', text, flags=re.DOTALL)

    # Figure/table environments — remove entirely
    text = re.sub(
        r'\\begin\{(?:figure|table)\*?\}.*?\\end\{(?:figure|table)\*?\}',
        '\n[figure/table omitted]\n', text, flags=re.DOTALL,
    )
    # Other environments — strip markers, keep content
    text = re.sub(r'\\begin\{[^}]*\}(?:\[[^\]]*\])?', '', text)
    text = re.sub(r'\\end\{[^}]*\}', '', text)

    # Standalone commands
    text = re.sub(
        r'\\(?:balance|newpage|clearpage|pagebreak|noindent|vspace|hspace|xspace)\b'
        r'(?:\{[^}]*\})?',
        '', text,
    )
    text = re.sub(r'\\(?:vfill|hfill|centering|raggedright|raggedleft)\b', '', text)

    # \item → bullet
    text = re.sub(r'\\item\s*(?:\[[^\]]*\])?\s*', '\n  - ', text)

    # Project-specific short commands
    text = re.sub(r'\\(?:eg|ie|cf)\b', lambda m: m.group(0)[1:] + '.', text)

    # Remaining commands without braces
    text = re.sub(r'\\[a-zA-Z]+(?:\*)?(?=\s|$|[^{a-zA-Z])', '', text)
    # Remaining \command{content} — keep content
    text = re.sub(r'\\[a-zA-Z]+\{([^}]*)\}', r'\1', text)

    # Clean braces
    text = text.replace('{', '').replace('}', '')

    # Escaped special characters
    for escaped, plain in [
        ('\\&', '&'), ('\\%', '%'), ('\\$', '$'), ('\\#', '#'), ('\\_', '_'),
        ('\\textbackslash', '\\'),
    ]:
        text = text.replace(escaped, plain)

    # Dashes and quotes
    text = text.replace('---', '\u2014')
    text = text.replace('--', '\u2013')
    text = text.replace('``', '\u201c')
    text = text.replace("''", '\u201d')
    text = text.replace('~', ' ')

    # Whitespace cleanup
    text = re.sub(r'\n{3,}', '\n\n', text)
    lines = [line.rstrip() for line in text.splitlines()]
    return '\n'.join(lines).strip()


def extract_section_name(latex: str, filename: str) -> str:
    """Extract section name from LaTeX source, falling back to filename."""
    match = re.search(r'\\section\*?\{([^}]*)\}', latex)
    if match:
        name = match.group(1)
        name = name.replace('\\&', '&').replace('\\%', '%')
        name = re.sub(r'\\[a-zA-Z]+\{([^}]*)\}', r'\1', name)
        name = re.sub(r'\\[a-zA-Z]+', '', name)
        return name.strip()
    return Path(filename).stem.replace('_', ' ').title()


def load_latex_document(
    paper_dir: Path,
    preferred_order: list[str] | None = None,
) -> Document:
    """Load a LaTeX paper from a directory of .tex files.

    Args:
        paper_dir: Directory containing .tex files.
        preferred_order: Optional list of filenames in presentation order.
            When provided, acts as a whitelist — only listed files are included.
            When None, discovers files automatically using section headings.

    Returns:
        A Document with one Section per .tex file.
    """
    explicit_whitelist = preferred_order is not None
    if preferred_order is None:
        preferred_order = [
            "abstract.tex", "intro.tex", "background.tex", "formal_proof.tex",
            "design.tex", "eval.tex", "discussion.tex", "related.tex",
            "conclusion.tex",
        ]

    tex_files = sorted(paper_dir.glob("*.tex"))
    if not tex_files:
        return Document(
            title=paper_dir.name,
            sections=[],
            source_path=str(paper_dir),
            format="latex",
        )

    sections = []
    for tf in tex_files:
        raw = tf.read_text()

        # Skip hidden/internal files
        if tf.name.startswith("_") or tf.name.startswith("."):
            continue
        # Skip alternate drafts
        if tf.name.startswith("intro_") or tf.name.startswith("cut_"):
            continue

        is_known = tf.name in preferred_order
        is_main = bool(re.search(r'\\documentclass', raw))
        has_section = bool(
            re.search(r'\\(?:section|subsection|begin\{abstract\})', raw)
        )

        # Skip main wrapper file — its content is \input directives, not prose
        if is_main and not has_section:
            continue

        # When preferred_order is explicitly provided, it's a whitelist.
        # Otherwise, include any file with section headings.
        if is_known or (has_section and not explicit_whitelist):
            plain = strip_latex_to_text(raw)
            section_name = extract_section_name(raw, tf.name)
            sections.append(Section(
                name=section_name,
                text=plain,
                source_file=tf.name,
                sha256=sha256_of_file(tf),
            ))

    # Sort by preferred order, then alphabetically
    order_map = {name: i for i, name in enumerate(preferred_order)}

    def sort_key(s: Section) -> tuple:
        return (order_map.get(s.source_file, 999), s.source_file)

    sections.sort(key=sort_key)
    for i, s in enumerate(sections):
        s.index = i

    # Try to extract title from main .tex file
    title = paper_dir.name
    for tf in tex_files:
        raw = tf.read_text()
        title_match = re.search(r'\\title\{([^}]*)\}', raw)
        if title_match:
            title = strip_latex_to_text(title_match.group(1))
            break

    return Document(
        title=title,
        sections=sections,
        source_path=str(paper_dir),
        format="latex",
    )
