"""Copy editor judge — grammar, spelling, style consistency.

New judge (not ported from ai-honesty). Tier 1 clerk work.
"""

from __future__ import annotations

from rikuy.core.api import call_with_retry
from rikuy.core.parsing import extract_json_array
from rikuy.ingest.base import Document
from rikuy.judges.base import BaseJudge, Finding, JudgeResult
from rikuy.judges.registry import register_judge
from rikuy.personas.loader import load_persona


@register_judge("copy_editor")
class CopyEditorJudge(BaseJudge):
    """Grammar, spelling, punctuation, and style consistency."""

    name = "copy_editor"

    def review(
        self,
        document: Document,
        model: str,
        api_key: str,
        temperature: float = 0.2,
        dry_run: bool = False,
    ) -> JudgeResult:
        template_vars = self.config.get("template_vars", {})

        try:
            persona = load_persona("copy_editor", template_vars=template_vars)
        except FileNotFoundError:
            return JudgeResult(
                judge_name=self.name, success=False,
                error="copy_editor persona not found",
            )

        # Review section by section for focused attention
        all_findings: list[Finding] = []
        total_latency = 0
        total_prompt = 0
        total_completion = 0
        assessments = []

        for section in document.sections:
            user_prompt = (
                f"Review the following section for grammar, spelling, and "
                f"style issues:\n\n"
                f"SECTION: {section.name}\n"
                f"{'=' * 60}\n"
                f"{section.text}\n"
                f"{'=' * 60}\n"
            )

            if dry_run:
                print(f"  [DRY RUN] Copy edit: {section.name} ({len(user_prompt)} chars)")
                continue

            result = call_with_retry(
                model=model, temperature=temperature,
                system_prompt=persona["system_prompt"],
                user_prompt=user_prompt,
                api_key=api_key,
                app_label=self.config.get("app_label", "Rikuy/copy_editor"),
            )

            if result["success"] and result["response_text"]:
                parsed, remaining = extract_json_array(result["response_text"])
                if parsed:
                    for i, item in enumerate(parsed):
                        if not isinstance(item, dict):
                            continue
                        severity = str(item.get("severity", "MINOR")).upper()
                        if severity not in ("MAJOR", "MINOR"):
                            severity = "MINOR"

                        all_findings.append(Finding(
                            finding_id=f"EDIT-{len(all_findings)+1:03d}",
                            severity=severity,
                            judge=self.name,
                            location=item.get("location", section.name),
                            claim=item.get("original_text", ""),
                            analysis=item.get("issue", ""),
                            suggestion=item.get("corrected_text", ""),
                        ))
                if remaining:
                    assessments.append(f"[{section.name}] {remaining}")

            total_latency += result["latency_ms"]
            total_prompt += result["prompt_tokens"]
            total_completion += result["completion_tokens"]

            n = len([f for f in all_findings if section.name in f.location])
            print(f"  {section.name}: {n} copy edits")

        if dry_run:
            return JudgeResult(judge_name=self.name, success=True,
                               metadata={"dry_run": True})

        return JudgeResult(
            judge_name=self.name,
            success=True,
            findings=all_findings,
            description="Grammar, spelling, punctuation, and style consistency. Per-section mechanical review.",
            assessment="\n".join(assessments),
            latency_ms=total_latency,
            prompt_tokens=total_prompt,
            completion_tokens=total_completion,
            model_id=model,
        )
