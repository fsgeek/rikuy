"""Pipeline runner — orchestrates judges on a document."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from rikuy.config import ReviewConfig
from rikuy.core.env import load_env_file
from rikuy.core.output import append_jsonl
from rikuy.core.provenance import sha256_of_file
from rikuy.ingest.base import Document
from rikuy.ingest.detect import load_document
from rikuy.judges.base import JudgeResult
from rikuy.judges.registry import get_judge


def run_pipeline(config: ReviewConfig, dry_run: bool = False) -> list[JudgeResult]:
    """Run the full review pipeline from config.

    Returns list of JudgeResults, one per judge.
    """
    # Load environment
    load_env_file()
    api_key = os.environ.get("OPENROUTER_API_KEY", "")
    if not api_key and not dry_run:
        print("ERROR: OPENROUTER_API_KEY not found.")
        print("Set it in .env or as an environment variable.")
        return []

    # Load document
    doc_path = Path(config.document.path)
    if not doc_path.exists():
        print(f"ERROR: Document not found: {doc_path}")
        return []

    print(f"Loading document: {doc_path}")
    document = load_document(
        path=doc_path,
        format=config.document.format or None,
        section_pattern=config.document.section_pattern,
        fallback_chunk_pages=config.document.fallback_chunk_pages,
        preferred_order=config.document.preferred_order,
    )

    print(f"  Title: {document.title}")
    print(f"  Format: {document.format}")
    print(f"  Sections: {len(document.sections)}")
    for i, s in enumerate(document.sections):
        print(f"    {i+1}. {s.name} ({s.word_count} words)")
    print(f"  Total: {document.total_words} words")

    # Setup output
    output_dir = Path(config.output.directory)
    output_dir.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)
    date_str = now.strftime("%Y%m%d_%H%M%S")
    output_file = output_dir / f"review_{date_str}.jsonl"

    # Write provenance record
    provenance = {
        "record_type": "provenance",
        "timestamp": now.isoformat(),
        "run_id": date_str,
        "tool": "rikuy",
        "project_name": config.project_name,
        "document_path": str(doc_path),
        "document_format": document.format,
        "sections": [
            {
                "index": s.index,
                "name": s.name,
                "source_file": s.source_file,
                "word_count": s.word_count,
                "sha256": s.sha256,
            }
            for s in document.sections
        ],
        "total_words": document.total_words,
        "model": config.models.default,
        "temperature": config.models.temperature,
        "venue": {
            "name": config.venue.name,
            "type": config.venue.type,
        },
        "judges": [j["name"] for j in config.judges],
    }
    if not dry_run:
        append_jsonl(output_file, provenance)

    # Run judges
    model = config.models.default
    temperature = config.models.temperature
    template_vars = config.template_vars
    results: list[JudgeResult] = []

    for judge_spec in config.judges:
        judge_name = judge_spec["name"]
        judge_config = {k: v for k, v in judge_spec.items() if k != "name"}
        judge_config["template_vars"] = template_vars

        # App label for OpenRouter dashboard: "Rikuy/{judge}/{project}"
        project_short = config.project_name or document.title or "review"
        judge_config["app_label"] = f"Rikuy/{judge_name}/{project_short}"

        print(f"\n{'=' * 60}")
        print(f"Running judge: {judge_name}")
        print(f"{'=' * 60}")

        try:
            judge = get_judge(judge_name, config=judge_config)
        except ValueError as e:
            print(f"  ERROR: {e}")
            continue

        result = judge.review(
            document=document,
            model=model,
            api_key=api_key,
            temperature=temperature,
            dry_run=dry_run,
        )
        results.append(result)

        # Write results to JSONL
        if not dry_run:
            record = {
                "record_type": "judge_result",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "run_id": date_str,
                **result.to_dict(),
            }
            append_jsonl(output_file, record)

            # Write individual findings
            for finding in result.findings:
                finding_record = {
                    "record_type": "finding",
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "run_id": date_str,
                    **finding.to_dict(),
                }
                append_jsonl(output_file, finding_record)

        # Print summary
        _print_judge_summary(result)

    # Print overall summary
    _print_overall_summary(results, output_file if not dry_run else None)

    return results


def _print_judge_summary(result: JudgeResult):
    """Print summary for a single judge."""
    if not result.success:
        print(f"  FAILED: {result.error}")
        return

    print(f"\n  Findings: {len(result.findings)} "
          f"(F={result.n_fatal}, M={result.n_major}, m={result.n_minor})")

    if result.latency_ms:
        print(f"  Tokens: {result.prompt_tokens}+{result.completion_tokens}, "
              f"Latency: {result.latency_ms}ms")

    # Show FATAL findings
    fatal = [f for f in result.findings if f.severity == "FATAL"]
    for f in fatal:
        print(f"\n  FATAL [{f.finding_id}] {f.location}")
        analysis = f.analysis[:200] + "..." if len(f.analysis) > 200 else f.analysis
        print(f"    {analysis}")


def _print_overall_summary(results: list[JudgeResult], output_file: Path | None):
    """Print overall pipeline summary."""
    print(f"\n{'=' * 60}")
    print("REVIEW PIPELINE SUMMARY")
    print(f"{'=' * 60}")

    total_findings = sum(len(r.findings) for r in results)
    total_fatal = sum(r.n_fatal for r in results)
    total_major = sum(r.n_major for r in results)
    total_minor = sum(r.n_minor for r in results)
    total_tokens = sum(r.prompt_tokens + r.completion_tokens for r in results)

    print(f"\nJudges run: {len(results)}")
    print(f"Total findings: {total_findings} "
          f"(F={total_fatal}, M={total_major}, m={total_minor})")
    print(f"Total tokens: {total_tokens:,}")

    for r in results:
        status = "OK" if r.success else "FAILED"
        print(f"  {r.judge_name}: {status}, {len(r.findings)} findings")

    if output_file:
        print(f"\nResults written to: {output_file}")
