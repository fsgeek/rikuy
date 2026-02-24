"""Judge registry — discover and instantiate judges by name."""

from __future__ import annotations

from typing import Any, Type

from rikuy.judges.base import BaseJudge

_REGISTRY: dict[str, Type[BaseJudge]] = {}


def register_judge(name: str):
    """Decorator to register a judge class."""
    def decorator(cls: Type[BaseJudge]):
        cls.name = name
        _REGISTRY[name] = cls
        return cls
    return decorator


def get_judge(name: str, config: dict[str, Any] | None = None) -> BaseJudge:
    """Get a judge instance by name."""
    # Lazy import to trigger registration
    _ensure_loaded()

    if name not in _REGISTRY:
        available = ", ".join(sorted(_REGISTRY.keys()))
        raise ValueError(f"Unknown judge '{name}'. Available: {available}")

    return _REGISTRY[name](config=config)


def list_judges() -> list[str]:
    """List all registered judge names."""
    _ensure_loaded()
    return sorted(_REGISTRY.keys())


_loaded = False


def _ensure_loaded():
    """Import all judge modules to trigger registration."""
    global _loaded
    if _loaded:
        return
    _loaded = True

    # Import each judge module — the @register_judge decorator handles the rest
    from rikuy.judges import adversarial  # noqa: F401
    from rikuy.judges import redundancy  # noqa: F401
    from rikuy.judges import conciseness  # noqa: F401
    from rikuy.judges import copy_editor  # noqa: F401
    from rikuy.judges import narrative  # noqa: F401
