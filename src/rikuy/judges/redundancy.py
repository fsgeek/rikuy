"""Redundancy detection judge — finds anxious restatement across sections.

Ported from ai-honesty/scripts/redundancy_judge.py.
"""

from __future__ import annotations

from rikuy.core.api import call_with_retry
from rikuy.core.parsing import extract_json_array
from rikuy.ingest.base import Document
from rikuy.judges.base import BaseJudge, Finding, JudgeResult
from rikuy.judges.registry import register_judge


SYSTEM_PROMPT = """\
You are reviewing an academic paper for semantic redundancy across sections.

Your task is to find places where the same claim, result, number, or argument
is restated in multiple sections. You must distinguish between two types of
repetition:

1. ANXIOUS RESTATEMENT (FLAG THIS): The same claim or result appears in full
   in multiple sections because the author does not trust the reader to
   remember it. The echo does not add new information, context, or nuance
   that the primary statement lacks. This wastes page budget.

2. INTENTIONAL REFERENCE (DO NOT FLAG): A brief forward or backward reference
   like "As shown in Section 3" or "recall that X holds". These are necessary
   connective tissue and should NOT be flagged. Similarly, an abstract or
   conclusion that briefly summarizes key results is conventional and not
   redundancy.

For each redundancy you find, identify:
  (1) The PRIMARY statement: where the idea first appears in full
  (2) The ECHO: where the idea is restated
  (3) Whether the echo adds anything the primary does not
  (4) Severity: HIGH, MEDIUM, or LOW
  (5) Recommended action: DELETE_ECHO, MERGE_INTO_PRIMARY, SHORTEN_TO_REFERENCE, or KEEP

You MUST output your findings as a JSON array. Each element should be an object
with these fields:
  - "primary_section": section name where the idea first appears
  - "primary_quote": exact quoted text (30-150 words)
  - "echo_section": section name where the restatement appears
  - "echo_quote": exact quoted text (30-150 words)
  - "adds_anything": boolean
  - "what_it_adds": string or null
  - "severity": "HIGH" | "MEDIUM" | "LOW"
  - "estimated_lines_saveable": integer
  - "action": "DELETE_ECHO" | "MERGE_INTO_PRIMARY" | "SHORTEN_TO_REFERENCE" | "KEEP"
  - "explanation": 1-2 sentence justification

Output format:
```json
[
  { ... },
  { ... }
]
```

After the JSON array, provide a brief SUMMARY."""


@register_judge("redundancy")
class RedundancyJudge(BaseJudge):
    """Detects semantic redundancy across document sections."""

    name = "redundancy"

    def review(
        self,
        document: Document,
        model: str,
        api_key: str,
        temperature: float = 0.3,
        dry_run: bool = False,
    ) -> JudgeResult:
        user_prompt = self._build_prompt(document)

        if dry_run:
            print(f"\n[DRY RUN] Redundancy judge")
            print(f"  System prompt: {len(SYSTEM_PROMPT)} chars")
            print(f"  User prompt: {len(user_prompt)} chars")
            return JudgeResult(judge_name=self.name, success=True,
                               metadata={"dry_run": True})

        result = call_with_retry(
            model=model,
            temperature=temperature,
            system_prompt=SYSTEM_PROMPT,
            user_prompt=user_prompt,
            api_key=api_key,
            app_label=self.config.get("app_label", "Rikuy/redundancy"),
        )

        findings = []
        assessment = ""

        if result["success"] and result["response_text"]:
            parsed, remaining = extract_json_array(result["response_text"])
            if parsed:
                for i, item in enumerate(parsed):
                    if not isinstance(item, dict):
                        continue
                    severity = str(item.get("severity", "MEDIUM")).upper()
                    severity_map = {"HIGH": "MAJOR", "MEDIUM": "MINOR", "LOW": "MINOR"}
                    mapped = severity_map.get(severity, "MINOR")

                    findings.append(Finding(
                        finding_id=f"RED-{i+1:03d}",
                        severity=mapped,
                        judge=self.name,
                        location=f"{item.get('primary_section', '?')} → "
                                 f"{item.get('echo_section', '?')}",
                        claim=item.get("primary_quote", ""),
                        analysis=(
                            f"Echo: {item.get('echo_quote', '')}\n"
                            f"Action: {item.get('action', '?')}\n"
                            f"Lines saveable: ~{item.get('estimated_lines_saveable', '?')}"
                        ),
                        suggestion=item.get("explanation", ""),
                        metadata={
                            "original_severity": severity,
                            "action": item.get("action", ""),
                            "adds_anything": item.get("adds_anything"),
                        },
                    ))
            assessment = remaining

        return JudgeResult(
            judge_name=self.name,
            success=result["success"],
            findings=findings,
            description="Finds anxious restatement across sections — the same claim, result, or argument repeated without adding information.",
            assessment=assessment,
            latency_ms=result["latency_ms"],
            prompt_tokens=result["prompt_tokens"],
            completion_tokens=result["completion_tokens"],
            model_id=model,
            error=result.get("error"),
        )

    def _build_prompt(self, document: Document) -> str:
        parts = [
            "Below is an academic paper, presented section by section. "
            "Analyze it for semantic redundancy ACROSS sections. "
            "Do NOT flag redundancy within a single section.\n\n"
            "Pay special attention to:\n"
            "- Numbers or empirical results in multiple sections\n"
            "- The same conceptual claim in both introduction and later sections\n"
            "- Definitions or explanations repeated in multiple places\n\n"
            "Do NOT flag:\n"
            "- Brief cross-references\n"
            "- Abstract summarizing results that appear later\n"
            "- Conclusion summarizing contributions\n\n"
            "Here is the paper:\n",
            document.full_text,
        ]
        return "\n".join(parts)
