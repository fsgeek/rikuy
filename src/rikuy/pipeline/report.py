"""Markdown report generation from JSONL review output."""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path


def jsonl_to_markdown(jsonl_path: Path) -> str:
    """Convert a JSONL review file to a readable markdown report."""
    records = []
    with open(jsonl_path) as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))

    provenance = None
    judge_results = []
    findings = []

    for rec in records:
        rt = rec.get("record_type")
        if rt == "provenance":
            provenance = rec
        elif rt == "judge_result":
            judge_results.append(rec)
        elif rt == "finding":
            findings.append(rec)

    parts = []

    # Header
    project = provenance.get("project_name", "Review") if provenance else "Review"
    parts.append(f"# {project}\n")

    if provenance:
        ts = provenance.get("timestamp", "")
        if ts:
            try:
                dt = datetime.fromisoformat(ts)
                parts.append(f"**Date**: {dt.strftime('%Y-%m-%d %H:%M UTC')}\n")
            except ValueError:
                parts.append(f"**Date**: {ts}\n")

        doc_path = provenance.get("document_path", "")
        if doc_path:
            parts.append(f"**Document**: `{Path(doc_path).name}`\n")

        model = provenance.get("model", "")
        if model:
            parts.append(f"**Model**: {model}\n")

        venue = provenance.get("venue", {})
        if venue.get("name"):
            parts.append(f"**Venue**: {venue['name']} ({venue.get('type', '')})\n")

        sections = provenance.get("sections", [])
        if sections:
            total = provenance.get("total_words", 0)
            parts.append(f"**Sections**: {len(sections)} ({total:,} words)\n")

    # Summary
    parts.append("\n---\n")
    parts.append("## Summary\n")

    n_fatal = sum(1 for f in findings if f.get("severity") == "FATAL")
    n_major = sum(1 for f in findings if f.get("severity") == "MAJOR")
    n_minor = sum(1 for f in findings if f.get("severity") == "MINOR")

    parts.append(f"| Severity | Count |")
    parts.append(f"|----------|-------|")
    if n_fatal:
        parts.append(f"| FATAL | {n_fatal} |")
    parts.append(f"| MAJOR | {n_major} |")
    parts.append(f"| MINOR | {n_minor} |")
    parts.append(f"| **Total** | **{len(findings)}** |")
    parts.append("")

    # Per-judge summary
    judges_seen = []
    for jr in judge_results:
        name = jr.get("judge_name", "?")
        n = jr.get("n_findings", len([f for f in findings if f.get("judge") == name]))
        status = "OK" if jr.get("success") else "FAILED"
        tokens = jr.get("prompt_tokens", 0) + jr.get("completion_tokens", 0)
        judges_seen.append(name)
        parts.append(f"- **{name}**: {n} findings, {tokens:,} tokens ({status})")
    parts.append("")

    # FATAL findings first (most important for the reader)
    fatal = [f for f in findings if f.get("severity") == "FATAL"]
    if fatal:
        parts.append("\n---\n")
        parts.append("## FATAL Findings\n")
        parts.append("These issues must be addressed before submission.\n")
        for f in fatal:
            _render_finding(parts, f)
    else:
        parts.append("\nNo FATAL findings.\n")

    # Group remaining findings by judge
    by_judge: dict[str, list[dict]] = defaultdict(list)
    for f in findings:
        if f.get("severity") != "FATAL":
            by_judge[f.get("judge", "unknown")].append(f)

    # Build judge description lookup
    judge_descriptions = {}
    for jr in judge_results:
        desc = jr.get("description", "")
        if desc:
            judge_descriptions[jr.get("judge_name", "")] = desc

    for judge_name in judges_seen:
        judge_findings = by_judge.get(judge_name, [])
        if not judge_findings:
            continue

        parts.append("\n---\n")
        parts.append(f"## {judge_name.replace('_', ' ').title()}\n")

        desc = judge_descriptions.get(judge_name, "")
        if desc:
            parts.append(f"*{desc}*\n")

        # MAJOR first, then MINOR
        major = [f for f in judge_findings if f.get("severity") == "MAJOR"]
        minor = [f for f in judge_findings if f.get("severity") == "MINOR"]

        if major:
            parts.append(f"### Major ({len(major)})\n")
            for f in major:
                _render_finding(parts, f)

        if minor:
            parts.append(f"### Minor ({len(minor)})\n")
            for f in minor:
                _render_finding(parts, f)

    # Judge assessments (clean up unparsed JSON from truncated runs)
    assessments = []
    for jr in judge_results:
        text = jr.get("assessment", "").strip()
        if not text:
            continue
        text = _clean_assessment(text)
        if text:
            assessments.append((jr.get("judge_name", "?"), text))
    if assessments:
        parts.append("\n---\n")
        parts.append("## Judge Assessments\n")
        for name, text in assessments:
            parts.append(f"### {name.replace('_', ' ').title()}\n")
            parts.append(text.strip())
            parts.append("")

    # Footer
    parts.append("\n---\n")
    parts.append(f"*Generated by [Rikuy](https://github.com/fsgeek/rikuy) from `{jsonl_path.name}`*\n")

    return "\n".join(parts)


def _clean_assessment(text: str) -> str:
    """Remove JSON fragments from assessment text, keeping only prose."""
    lines = text.split("\n")
    clean = []
    in_json = False

    for line in lines:
        stripped = line.strip()

        # Detect JSON block boundaries
        if stripped.startswith("```json"):
            in_json = True
            continue
        if in_json and stripped.startswith("```"):
            in_json = False
            continue
        if in_json:
            continue

        # Skip lines that look like JSON structure
        if stripped.startswith(("{", "[", "]", "}", '"')) and not stripped.endswith("."):
            continue

        if stripped:
            clean.append(line)

    return "\n".join(clean).strip()


def _render_finding(parts: list[str], f: dict):
    """Render a single finding as markdown."""
    fid = f.get("finding_id", "?")
    severity = f.get("severity", "?")
    location = f.get("location", "")
    judge = f.get("judge", "")

    # Header line
    header = f"**[{fid}]**"
    if location:
        header += f" {location}"

    reviewer = f.get("metadata", {}).get("reviewer", "")
    if reviewer:
        header += f" _{reviewer}_"

    parts.append(header)
    parts.append("")

    claim = f.get("claim", "")
    if claim:
        parts.append(f"> {claim}")
        parts.append("")

    analysis = f.get("analysis", "")
    if analysis:
        parts.append(analysis)
        parts.append("")

    suggestion = f.get("suggestion", "")
    if suggestion:
        parts.append(f"**Suggestion**: {suggestion}")
        parts.append("")
