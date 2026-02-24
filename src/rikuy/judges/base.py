"""Base judge abstraction and data classes."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from rikuy.ingest.base import Document


@dataclass
class Finding:
    """A single finding from a judge."""

    finding_id: str
    severity: str  # "FATAL", "MAJOR", "MINOR", "INFO"
    judge: str
    location: str = ""
    claim: str = ""
    analysis: str = ""
    suggestion: str = ""
    metadata: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        d = {
            "finding_id": self.finding_id,
            "severity": self.severity,
            "judge": self.judge,
            "location": self.location,
            "claim": self.claim,
            "analysis": self.analysis,
            "suggestion": self.suggestion,
        }
        if self.metadata:
            d["metadata"] = self.metadata
        return d


@dataclass
class JudgeResult:
    """Complete result from a judge run."""

    judge_name: str
    success: bool
    findings: list[Finding] = field(default_factory=list)
    description: str = ""  # what this judge was asked to do
    assessment: str = ""
    error: str | None = None
    latency_ms: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    model_id: str = ""
    metadata: dict = field(default_factory=dict)

    @property
    def n_fatal(self) -> int:
        return sum(1 for f in self.findings if f.severity == "FATAL")

    @property
    def n_major(self) -> int:
        return sum(1 for f in self.findings if f.severity == "MAJOR")

    @property
    def n_minor(self) -> int:
        return sum(1 for f in self.findings if f.severity == "MINOR")

    def to_dict(self) -> dict:
        return {
            "judge_name": self.judge_name,
            "success": self.success,
            "description": self.description,
            "n_findings": len(self.findings),
            "n_fatal": self.n_fatal,
            "n_major": self.n_major,
            "n_minor": self.n_minor,
            "findings": [f.to_dict() for f in self.findings],
            "assessment": self.assessment,
            "error": self.error,
            "latency_ms": self.latency_ms,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "model_id": self.model_id,
        }


class BaseJudge(ABC):
    """Abstract base class for all judges.

    Judges operate on Documents and produce JudgeResults.
    """

    name: str = "base"

    def __init__(self, config: dict[str, Any] | None = None):
        self.config = config or {}

    @abstractmethod
    def review(
        self,
        document: Document,
        model: str,
        api_key: str,
        temperature: float = 0.3,
        dry_run: bool = False,
    ) -> JudgeResult:
        """Run the judge on a document.

        Args:
            document: The document to review.
            model: OpenRouter model ID.
            api_key: OpenRouter API key.
            temperature: LLM temperature.
            dry_run: If True, print prompts but don't call API.

        Returns:
            JudgeResult with findings.
        """
        ...
