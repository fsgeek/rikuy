# CLAUDE.md — Rikuy

## What This Is

Rikuy ("to look at / to examine / to observe" in Quechua) is a transferable academic paper review pipeline. It runs multiple AI reviewer personas against any academic document (LaTeX, PDF, plain text) and produces structured, actionable findings.

Born from the SOSP paper review pipeline in `ai-honesty/scripts/`, extracted to be document-agnostic, configuration-driven, and usable by other researchers.

## Quick Start

```bash
uv sync
paper-review --config configs/sosp_paper.yaml review --dry-run
paper-review list --judges
paper-review list --personas
```

## Architecture

- **Core** (`core/`): Deduplicated OpenRouter client, JSONL output, .env loading, SHA256 provenance, JSON parsing. Extracted from 5 copies across ai-honesty.
- **Ingest** (`ingest/`): Document ABC with Section dataclass. Format-specific loaders for LaTeX, PDF (PyMuPDF), and plain text. Auto-detection from extension.
- **Judges** (`judges/`): BaseJudge ABC. Each judge operates on a Document and produces a JudgeResult with Findings. Registry via `@register_judge` decorator.
- **Personas** (`personas/`): YAML files with `{venue_name}` and `{venue_type}` template variables. Builtin personas in `personas/builtin/`.
- **Pipeline** (`pipeline/`): Orchestrates judges, writes JSONL provenance + findings, prints summaries.
- **CLI** (`cli.py`): Click-based. `paper-review --config CONFIG review [--judge NAME] [--dry-run]`

## Judges

| Judge | What it does | Personas |
|-------|-------------|----------|
| `adversarial` | Hostile-but-competent reviewers | methods, theory, significance |
| `redundancy` | Cross-section semantic redundancy | (inline prompt) |
| `conciseness` | Verbose passages, unnecessary qualifiers | (inline prompt) |
| `copy_editor` | Grammar, spelling, style consistency | copy_editor.yaml |
| `narrative` | Argumentative flow between sections | (inline prompt) |

## Configuration

One YAML file per document/project. See `configs/sosp_paper.yaml` for a complete example.

Key fields:
- `document.path`: Path to document or directory
- `document.format`: "latex", "pdf", "plaintext" (or auto-detect)
- `venue.name` / `venue.type`: Used in persona template substitution
- `judges`: List of judges to run, with optional per-judge config

## Adding a New Persona

Create a YAML file in `src/rikuy/personas/builtin/` (or any directory):

```yaml
name: "My Custom Reviewer"
reviewer_key: my_reviewer
finding_prefix: "MY"
system_prompt: |
  You are reviewing a paper submitted to {venue_name} ({venue_type}).
  ...
```

## Dependencies

click, pyyaml, requests, pymupdf. No torch. No numpy. This is infrastructure.

## Provenance

- `OPENROUTER_API_KEY` required (from .env or environment)
- All outputs include SHA256 hashes of input documents
- JSONL records include timestamps, model IDs, token counts

## Part of the Research Program

Thread 6 (Pedagogy) in `~/projects/research-program/blueprint.md`.
