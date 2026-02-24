"""YAML configuration loading with template variable substitution."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass
class VenueConfig:
    name: str = ""
    type: str = ""
    description: str = ""


@dataclass
class ModelConfig:
    default: str = "google/gemini-2.5-pro-preview"
    temperature: float = 0.3


@dataclass
class DocumentConfig:
    format: str = ""  # "latex", "pdf", "plaintext", or auto-detect
    path: str = ""
    section_pattern: str | None = None
    fallback_chunk_pages: int = 5
    preferred_order: list[str] | None = None


@dataclass
class OutputConfig:
    directory: str = "./reviews"


@dataclass
class ReviewConfig:
    """Complete configuration for a review run."""

    project_name: str = ""
    document: DocumentConfig = field(default_factory=DocumentConfig)
    venue: VenueConfig = field(default_factory=VenueConfig)
    models: ModelConfig = field(default_factory=ModelConfig)
    judges: list[dict[str, Any]] = field(default_factory=list)
    output: OutputConfig = field(default_factory=OutputConfig)

    @property
    def template_vars(self) -> dict[str, str]:
        """Template variables available for persona substitution."""
        return {
            "venue_name": self.venue.name,
            "venue_type": self.venue.type,
            "venue_description": self.venue.description,
            "project_name": self.project_name,
        }


def load_config(config_path: Path) -> ReviewConfig:
    """Load a YAML config file into a ReviewConfig."""
    with open(config_path) as f:
        raw = yaml.safe_load(f) or {}

    config = ReviewConfig()
    config.project_name = raw.get("project", {}).get("name", "")

    # Document
    doc = raw.get("document", {})
    config.document = DocumentConfig(
        format=doc.get("format", ""),
        path=doc.get("path", ""),
        section_pattern=doc.get("section_pattern"),
        fallback_chunk_pages=doc.get("fallback_chunk_pages", 5),
        preferred_order=doc.get("preferred_order"),
    )

    # Venue
    venue = raw.get("venue", {})
    config.venue = VenueConfig(
        name=venue.get("name", ""),
        type=venue.get("type", ""),
        description=venue.get("description", ""),
    )

    # Models
    models = raw.get("models", {})
    config.models = ModelConfig(
        default=models.get("default", "google/gemini-2.5-pro-preview"),
        temperature=models.get("temperature", 0.3),
    )

    # Judges — can be strings or dicts with config
    config.judges = _parse_judges(raw.get("judges", []))

    # Output
    output = raw.get("output", {})
    config.output = OutputConfig(
        directory=output.get("directory", "./reviews"),
    )

    return config


def _parse_judges(judges_raw: list) -> list[dict[str, Any]]:
    """Parse judge specifications from config.

    Each entry can be:
      - A string: "adversarial" → {"name": "adversarial"}
      - A dict: {"adversarial": {"personas": [...]}} →
                {"name": "adversarial", "personas": [...]}
    """
    result = []
    for entry in judges_raw:
        if isinstance(entry, str):
            result.append({"name": entry})
        elif isinstance(entry, dict):
            for name, judge_config in entry.items():
                spec = {"name": name}
                if isinstance(judge_config, dict):
                    spec.update(judge_config)
                result.append(spec)
    return result
