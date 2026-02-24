"""Conciseness judge — identifies verbose passages and suggests tightening.

Ported from ai-honesty/scripts/conciseness_judge.py.
"""

from __future__ import annotations

from rikuy.core.api import call_with_retry
from rikuy.core.parsing import extract_json_array
from rikuy.ingest.base import Document, Section
from rikuy.judges.base import BaseJudge, Finding, JudgeResult
from rikuy.judges.registry import register_judge


SYSTEM_PROMPT = """\
You are a ruthless editor focused on conciseness. Your job is to identify
passages that can be shortened without losing information content.

For each section, identify:
1. VERBOSE PASSAGES: Sentences or paragraphs that use more words than needed
   to convey their meaning. Suggest a tighter version.
2. UNNECESSARY QUALIFIERS: Hedging language that adds no precision
   (e.g., "it is important to note that" → just state the thing).
3. REDUNDANT WITHIN-SECTION: Ideas restated within the same section
   (cross-section redundancy is handled by a different judge).
4. EXPANDABLE TO CUT: Passages that could be removed entirely without
   losing the section's argument.

For each finding, provide:
  - "section": which section this appears in
  - "original_text": exact quoted text (the verbose version)
  - "suggested_text": tightened version (or "DELETE" if the passage should be removed)
  - "words_saved": estimated number of words saved
  - "severity": "HIGH" (>20 words saveable) | "MEDIUM" (10-20) | "LOW" (<10)
  - "category": "verbose" | "qualifier" | "within_section_redundancy" | "cuttable"

Output as a JSON array:
```json
[
  { ... },
  { ... }
]
```

After the JSON, provide a 2-3 sentence summary: total words saveable,
which section is most verbose, and your overall assessment of the prose economy."""


@register_judge("conciseness")
class ConcisenessJudge(BaseJudge):
    """Identifies verbose passages and suggests tightening."""

    name = "conciseness"

    def review(
        self,
        document: Document,
        model: str,
        api_key: str,
        temperature: float = 0.3,
        dry_run: bool = False,
    ) -> JudgeResult:
        # Review section by section for focused attention
        mode = self.config.get("mode", "full_paper")

        if mode == "per_section" and len(document.sections) > 1:
            return self._review_per_section(document, model, api_key, temperature, dry_run)
        else:
            return self._review_full(document, model, api_key, temperature, dry_run)

    def _review_full(
        self, document: Document, model: str, api_key: str,
        temperature: float, dry_run: bool,
    ) -> JudgeResult:
        user_prompt = (
            "Review the following document for conciseness. "
            "Identify every passage that can be tightened.\n\n"
            + document.full_text
        )

        if dry_run:
            print(f"\n[DRY RUN] Conciseness judge (full paper)")
            print(f"  Prompt: {len(user_prompt)} chars")
            return JudgeResult(judge_name=self.name, success=True,
                               metadata={"dry_run": True})

        result = call_with_retry(
            model=model, temperature=temperature,
            system_prompt=SYSTEM_PROMPT, user_prompt=user_prompt,
            api_key=api_key,
            app_label=self.config.get("app_label", "Rikuy/conciseness"),
        )

        return self._parse_result(result, model)

    def _review_per_section(
        self, document: Document, model: str, api_key: str,
        temperature: float, dry_run: bool,
    ) -> JudgeResult:
        all_findings: list[Finding] = []
        total_latency = 0
        total_prompt = 0
        total_completion = 0
        assessments = []

        for section in document.sections:
            user_prompt = (
                f"Review the following section for conciseness:\n\n"
                f"SECTION: {section.name}\n"
                f"{'=' * 60}\n"
                f"{section.text}\n"
                f"{'=' * 60}\n"
            )

            if dry_run:
                print(f"  [DRY RUN] Section: {section.name} ({len(user_prompt)} chars)")
                continue

            result = call_with_retry(
                model=model, temperature=temperature,
                system_prompt=SYSTEM_PROMPT, user_prompt=user_prompt,
                api_key=api_key,
                app_label=self.config.get("app_label", "Rikuy/conciseness"),
            )

            jr = self._parse_result(result, model)
            all_findings.extend(jr.findings)
            total_latency += jr.latency_ms
            total_prompt += jr.prompt_tokens
            total_completion += jr.completion_tokens
            if jr.assessment:
                assessments.append(f"[{section.name}] {jr.assessment}")

            n = len(jr.findings)
            print(f"  {section.name}: {n} findings")

        if dry_run:
            return JudgeResult(judge_name=self.name, success=True,
                               metadata={"dry_run": True})

        return JudgeResult(
            judge_name=self.name,
            success=True,
            findings=all_findings,
            description="Identifies verbose passages, unnecessary qualifiers, and cuttable text. Suggests tighter alternatives.",
            assessment="\n".join(assessments),
            latency_ms=total_latency,
            prompt_tokens=total_prompt,
            completion_tokens=total_completion,
            model_id=model,
        )

    def _parse_result(self, result: dict, model: str) -> JudgeResult:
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
                        finding_id=f"CON-{i+1:03d}",
                        severity=mapped,
                        judge=self.name,
                        location=item.get("section", ""),
                        claim=item.get("original_text", ""),
                        analysis=item.get("suggested_text", ""),
                        suggestion=f"~{item.get('words_saved', '?')} words saveable",
                        metadata={
                            "category": item.get("category", ""),
                            "words_saved": item.get("words_saved", 0),
                        },
                    ))
            assessment = remaining

        return JudgeResult(
            judge_name=self.name,
            success=result["success"],
            findings=findings,
            description="Identifies verbose passages, unnecessary qualifiers, and cuttable text. Suggests tighter alternatives.",
            assessment=assessment,
            latency_ms=result["latency_ms"],
            prompt_tokens=result["prompt_tokens"],
            completion_tokens=result["completion_tokens"],
            model_id=model,
            error=result.get("error"),
        )
