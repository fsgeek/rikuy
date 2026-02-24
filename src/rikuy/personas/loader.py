"""YAML persona loading with template variable substitution."""

from __future__ import annotations

from pathlib import Path

import yaml


BUILTIN_DIR = Path(__file__).parent / "builtin"


def load_persona(
    name: str,
    template_vars: dict[str, str] | None = None,
    search_dirs: list[Path] | None = None,
) -> dict:
    """Load a persona by name.

    Searches builtin directory first, then any additional search_dirs.
    Applies template variable substitution to the system_prompt.

    Returns:
        Dict with keys: name, system_prompt, output_schema (optional).
    """
    template_vars = template_vars or {}
    search_dirs = search_dirs or []

    # Search for the YAML file
    persona_path = None
    for search_dir in [BUILTIN_DIR] + search_dirs:
        candidate = search_dir / f"{name}.yaml"
        if candidate.exists():
            persona_path = candidate
            break

    if persona_path is None:
        raise FileNotFoundError(
            f"Persona '{name}' not found. Searched: "
            f"{[str(d) for d in [BUILTIN_DIR] + search_dirs]}"
        )

    with open(persona_path) as f:
        data = yaml.safe_load(f)

    # Apply template substitution to system_prompt
    system_prompt = data.get("system_prompt", "")
    for key, value in template_vars.items():
        system_prompt = system_prompt.replace(f"{{{key}}}", value)

    return {
        "name": data.get("name", name),
        "system_prompt": system_prompt,
        "finding_prefix": data.get("finding_prefix", ""),
        "reviewer_key": data.get("reviewer_key", name),
        "output_schema": data.get("output_schema"),
    }


def list_personas(search_dirs: list[Path] | None = None) -> list[str]:
    """List all available persona names."""
    search_dirs = search_dirs or []
    names = set()

    for search_dir in [BUILTIN_DIR] + search_dirs:
        if search_dir.is_dir():
            for f in search_dir.glob("*.yaml"):
                names.add(f.stem)

    return sorted(names)
