"""Narrative coherence judge — checks argumentative flow across sections.

Ported from ai-honesty/scripts/narrative_coherence_judge.py.
"""

from __future__ import annotations

from rikuy.core.api import call_with_retry
from rikuy.core.parsing import extract_json_array
from rikuy.ingest.base import Document
from rikuy.judges.base import BaseJudge, Finding, JudgeResult
from rikuy.judges.registry import register_judge


SYSTEM_PROMPT = """\
You are reviewing an academic paper for narrative coherence. Your job is to
evaluate whether the paper tells a clear, logical story from problem statement
through to conclusions.

Analyze:
1. ARGUMENT FLOW: Does each section follow logically from the previous one?
   Are there jumps or gaps in the argumentative chain?
2. PROMISE-DELIVERY: Does the introduction promise things the paper delivers?
   Does the paper deliver things the introduction didn't promise?
3. SECTION TRANSITIONS: Are the transitions between sections smooth? Does
   the reader understand why they're moving from one section to the next?
4. NARRATIVE ARC: Is there a clear problem → approach → results → implications
   structure? Or does the paper meander?
5. READER MODEL: At each point, does the paper assume the reader knows things
   that haven't been established yet?

For each issue, provide:
  - "finding_id": "NAR-NNN"
  - "severity": "MAJOR" | "MINOR"
  - "location": which section(s) are involved
  - "issue": what the narrative problem is (2-3 sentences)
  - "suggestion": how to fix it (1-2 sentences)

Output as a JSON array:
```json
[
  { ... },
  { ... }
]
```

After the JSON, provide a 2-3 sentence overall assessment of the paper's
narrative coherence."""


@register_judge("narrative")
class NarrativeJudge(BaseJudge):
    """Checks argumentative flow and narrative coherence."""

    name = "narrative"

    def review(
        self,
        document: Document,
        model: str,
        api_key: str,
        temperature: float = 0.3,
        dry_run: bool = False,
    ) -> JudgeResult:
        user_prompt = (
            "Analyze the following document for narrative coherence. "
            "Focus on the argumentative flow between sections.\n\n"
            + document.full_text
        )

        if dry_run:
            print(f"\n[DRY RUN] Narrative judge")
            print(f"  Prompt: {len(user_prompt)} chars")
            return JudgeResult(judge_name=self.name, success=True,
                               metadata={"dry_run": True})

        result = call_with_retry(
            model=model, temperature=temperature,
            system_prompt=SYSTEM_PROMPT, user_prompt=user_prompt,
            api_key=api_key,
            app_label=self.config.get("app_label", "Rikuy/narrative"),
        )

        findings = []
        assessment = ""

        if result["success"] and result["response_text"]:
            parsed, remaining = extract_json_array(result["response_text"])
            if parsed:
                for i, item in enumerate(parsed):
                    if not isinstance(item, dict):
                        continue
                    severity = str(item.get("severity", "MINOR")).upper()
                    if severity not in ("FATAL", "MAJOR", "MINOR"):
                        severity = "MINOR"

                    findings.append(Finding(
                        finding_id=item.get("finding_id", f"NAR-{i+1:03d}"),
                        severity=severity,
                        judge=self.name,
                        location=item.get("location", ""),
                        analysis=item.get("issue", ""),
                        suggestion=item.get("suggestion", ""),
                    ))
            assessment = remaining

        return JudgeResult(
            judge_name=self.name,
            success=result["success"],
            findings=findings,
            description="Evaluates argumentative flow, promise-delivery alignment, section transitions, and narrative arc.",
            assessment=assessment,
            latency_ms=result["latency_ms"],
            prompt_tokens=result["prompt_tokens"],
            completion_tokens=result["completion_tokens"],
            model_id=model,
            error=result.get("error"),
        )
