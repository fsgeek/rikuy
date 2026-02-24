# Rikuy

**Rikuy** (*Quechua: "to look at, to examine, to observe"*) is a configuration-driven academic paper review pipeline. It runs multiple LLM-based judges against a document and produces structured findings in JSONL, with markdown reports for human review.

## Quick Start

```bash
# Install
cd /path/to/rikuy
uv sync

# Run a review
paper-review --config configs/thesis_chapter.yaml review

# See results as markdown
paper-review show

# Dry run (shows prompts, no API calls)
paper-review --config configs/sosp_paper.yaml review --dry-run
```

## Requirements

- Python 3.11+
- An [OpenRouter](https://openrouter.ai/) API key in the environment as `OPENROUTER_API_KEY`
- [uv](https://docs.astral.sh/uv/) for dependency management

## Configuration

Each review is driven by a YAML config file. See `configs/` for examples.

```yaml
project:
  name: "My Paper Review"

document:
  format: pdf                          # pdf, latex, or plaintext
  path: /path/to/document.pdf
  section_pattern: "^Chapter \\d+"     # regex for section detection (PDF)
  fallback_chunk_pages: 5              # if regex fails

venue:
  name: "SOSP 2026"
  type: "systems conference"

models:
  default: "google/gemini-2.5-pro-preview"
  temperature: 0.3

judges:
  - adversarial:
      personas: [adversarial_methods, adversarial_theory, adversarial_significance]
  - redundancy
  - conciseness
  - copy_editor
  - narrative

output:
  directory: ./reviews
```

## Judges

| Judge | What it does |
|-------|-------------|
| **adversarial** | Hostile-but-competent reviewers who try to find fatal flaws in methodology, theory, and significance. Runs multiple personas in parallel. |
| **redundancy** | Finds anxious restatement across sections -- the same claim, result, or argument repeated without adding information. |
| **conciseness** | Identifies verbose passages, unnecessary qualifiers, and cuttable text. Suggests tighter alternatives. |
| **copy_editor** | Grammar, spelling, punctuation, and style consistency. Per-section mechanical review. |
| **narrative** | Evaluates argumentative flow, promise-delivery alignment, section transitions, and narrative arc. |

```bash
# List available judges
paper-review list --judges

# Run a single judge
paper-review --config configs/sosp_paper.yaml review --judge adversarial
```

## Personas

Adversarial and copy editor judges use personas defined as YAML files in `src/rikuy/personas/builtin/`. Template variables like `{venue_name}` are substituted from the config's venue section.

```bash
# List available personas
paper-review list --personas
```

Custom personas can be added by placing YAML files in the builtin directory or by specifying persona names in the judge config.

## Document Formats

- **LaTeX**: Extracts sections from `\input{}` files, strips LaTeX commands to plain text. Supports `preferred_order` to control section ordering.
- **PDF**: Section detection via font-size analysis, regex patterns, or page-based chunking (fallback). Tested on 178-page thesis.
- **Plain text**: Optional regex-based section splitting.

## Output

Reviews are written as JSONL files in the configured output directory. Each file contains:
- A provenance record (document hash, sections, model, timestamp)
- A judge result record per judge (token counts, latency, assessment)
- Individual finding records (severity, location, analysis, suggestion)

```bash
# Render the latest review as markdown
paper-review show

# Render a specific review file
paper-review show --file reviews/review_20260224_002515.jsonl

# Write markdown to a file
paper-review show -o report.md
```

## Origin

Extracted from the review pipeline built for an [epistemic honesty research project](https://github.com/fsgeek/ai-honesty). The original scripts had five copies of the OpenRouter client, were hardcoded to a single paper, and could only ingest LaTeX. Rikuy deduplicates the shared code, adds PDF support, and makes the pipeline configurable for any academic document.
