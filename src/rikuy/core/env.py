"""Environment variable loading from .env files."""

import os
from pathlib import Path


def load_env_file(env_path: Path | None = None):
    """Load key=value pairs from a .env file into os.environ.

    Uses setdefault so existing environment variables take precedence.
    Skips blank lines and comments (lines starting with #).

    If env_path is None, searches upward from cwd for a .env file.
    """
    if env_path is None:
        env_path = _find_env_file()
    if env_path is None or not env_path.exists():
        return

    with open(env_path) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, _, value = line.partition("=")
                os.environ.setdefault(key.strip(), value.strip())


def _find_env_file() -> Path | None:
    """Search upward from cwd for a .env file."""
    current = Path.cwd()
    for _ in range(10):  # don't climb forever
        candidate = current / ".env"
        if candidate.exists():
            return candidate
        parent = current.parent
        if parent == current:
            break
        current = parent
    return None
