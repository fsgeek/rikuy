"""Adversarial reviewer judge — hostile-but-competent review personas.

Ported from ai-honesty/scripts/adversarial_judge.py.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from rikuy.core.api import call_with_retry
from rikuy.core.parsing import extract_json_array
from rikuy.ingest.base import Document
from rikuy.judges.base import BaseJudge, Finding, JudgeResult
from rikuy.judges.registry import register_judge
from rikuy.personas.loader import load_persona


DEFAULT_PERSONAS = [
    "adversarial_methods",
    "adversarial_theory",
    "adversarial_significance",
]


@register_judge("adversarial")
class AdversarialJudge(BaseJudge):
    """Simulates hostile-but-competent reviewers."""

    name = "adversarial"

    def review(
        self,
        document: Document,
        model: str,
        api_key: str,
        temperature: float = 0.4,
        dry_run: bool = False,
    ) -> JudgeResult:
        persona_names = self.config.get("personas", DEFAULT_PERSONAS)
        template_vars = self.config.get("template_vars", {})
        search_dirs = [Path(d) for d in self.config.get("persona_search_dirs", [])]

        # Load personas
        personas = []
        for pname in persona_names:
            try:
                persona = load_persona(
                    pname, template_vars=template_vars, search_dirs=search_dirs
                )
                personas.append(persona)
            except FileNotFoundError:
                print(f"  WARNING: Persona '{pname}' not found, skipping")

        if not personas:
            return JudgeResult(
                judge_name=self.name,
                success=False,
                error="No personas loaded",
            )

        paper_text = document.full_text
        user_prompt = self._build_user_prompt(paper_text, template_vars)

        if dry_run:
            self._print_dry_run(personas, user_prompt)
            return JudgeResult(
                judge_name=self.name,
                success=True,
                metadata={"dry_run": True},
            )

        # Run personas in parallel
        all_findings: list[Finding] = []
        total_latency = 0
        total_prompt = 0
        total_completion = 0
        all_assessments = []
        all_success = True

        futures_map = {}
        with ThreadPoolExecutor(max_workers=len(personas)) as executor:
            for persona in personas:
                app_label = self.config.get("app_label", "Rikuy/adversarial")
                future = executor.submit(
                    self._run_persona,
                    persona, user_prompt, model, temperature, api_key,
                    f"{app_label}/{persona.get('reviewer_key', '')}",
                )
                futures_map[future] = persona

            for future in as_completed(futures_map):
                persona = futures_map[future]
                try:
                    result = future.result()
                except Exception as e:
                    all_success = False
                    print(f"  ERROR [{persona['name']}]: {e}")
                    continue

                all_findings.extend(result["findings"])
                total_latency += result["latency_ms"]
                total_prompt += result["prompt_tokens"]
                total_completion += result["completion_tokens"]
                if result["assessment"]:
                    all_assessments.append(
                        f"[{persona['name']}] {result['assessment']}"
                    )

                n = len(result["findings"])
                n_f = sum(1 for f in result["findings"] if f.severity == "FATAL")
                n_m = sum(1 for f in result["findings"] if f.severity == "MAJOR")
                n_i = sum(1 for f in result["findings"] if f.severity == "MINOR")
                print(f"  {persona['name']}: {n} findings "
                      f"(F={n_f}, M={n_m}, m={n_i})")

        return JudgeResult(
            judge_name=self.name,
            success=all_success,
            findings=all_findings,
            description="Hostile-but-competent reviewers who try to find fatal flaws in methodology, theory, and significance. These findings predict what a hostile reviewer will attack — use them to ensure the text provides enough defense for sympathetic reviewers to push back.",
            assessment="\n\n".join(all_assessments),
            latency_ms=total_latency,
            prompt_tokens=total_prompt,
            completion_tokens=total_completion,
            model_id=model,
        )

    def _run_persona(
        self,
        persona: dict,
        user_prompt: str,
        model: str,
        temperature: float,
        api_key: str,
        app_label: str = "Rikuy/adversarial",
    ) -> dict:
        """Run a single persona against the document."""
        result = call_with_retry(
            model=model,
            temperature=temperature,
            system_prompt=persona["system_prompt"],
            user_prompt=user_prompt,
            api_key=api_key,
            app_label=app_label,
        )

        findings = []
        assessment = ""

        if result["success"] and result["response_text"]:
            parsed_array, remaining = extract_json_array(result["response_text"])
            if parsed_array:
                prefix = persona.get("finding_prefix", "ADV")
                reviewer_key = persona.get("reviewer_key", persona["name"])
                for i, item in enumerate(parsed_array):
                    if isinstance(item, dict) and ("attack" in item or "paper_claim" in item):
                        severity = str(item.get("severity", "MAJOR")).upper()
                        if severity not in ("FATAL", "MAJOR", "MINOR"):
                            severity = "MAJOR"
                        fid = item.get("finding_id", f"{prefix}-{i+1:03d}")
                        findings.append(Finding(
                            finding_id=fid,
                            severity=severity,
                            judge=self.name,
                            location=item.get("paper_location", ""),
                            claim=item.get("paper_claim", ""),
                            analysis=item.get("attack", ""),
                            suggestion=item.get("suggested_defense", ""),
                            metadata={"reviewer": reviewer_key},
                        ))
            assessment = remaining

        return {
            "findings": findings,
            "assessment": assessment,
            "latency_ms": result["latency_ms"],
            "prompt_tokens": result["prompt_tokens"],
            "completion_tokens": result["completion_tokens"],
        }

    def _build_user_prompt(self, paper_text: str, template_vars: dict) -> str:
        venue_name = template_vars.get("venue_name", "a top venue")
        venue_type = template_vars.get("venue_type", "academic conference")
        return (
            f"Below is an academic paper submitted to {venue_name} "
            f"({venue_type}), stripped of formatting for readability. "
            f"Each section is delimited by a header line.\n\n"
            f"Read the paper carefully. Then generate your attacks.\n\n"
            f"{paper_text}"
        )

    def _print_dry_run(self, personas: list[dict], user_prompt: str):
        print(f"\n[DRY RUN] Adversarial judge — {len(personas)} personas")
        for p in personas:
            sp = p["system_prompt"]
            print(f"\n--- {p['name']} ({len(sp)} chars) ---")
            print(sp[:500])
            if len(sp) > 500:
                print("[... truncated ...]")
        print(f"\n--- User prompt ({len(user_prompt)} chars) ---")
        print(user_prompt[:1000])
        if len(user_prompt) > 1000:
            print(f"[... {len(user_prompt) - 1000} more chars ...]")
