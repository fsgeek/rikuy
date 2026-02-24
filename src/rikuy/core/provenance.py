"""Provenance tracking — SHA256 hashing and git metadata."""

import hashlib
import subprocess
from pathlib import Path


def sha256_of_file(path: Path) -> str:
    """Compute SHA256 hash of a file's contents."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sha256_of_string(text: str) -> str:
    """Compute SHA256 hash of a string."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def git_metadata(path: Path) -> dict:
    """Get git metadata for a file or directory.

    Returns dict with keys: commit, branch, dirty.
    Returns empty dict if not a git repo or git not available.
    """
    try:
        repo_dir = path if path.is_dir() else path.parent
        commit = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=repo_dir, capture_output=True, text=True, timeout=5,
        )
        branch = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            cwd=repo_dir, capture_output=True, text=True, timeout=5,
        )
        dirty = subprocess.run(
            ["git", "diff", "--quiet"],
            cwd=repo_dir, capture_output=True, timeout=5,
        )
        return {
            "commit": commit.stdout.strip() if commit.returncode == 0 else "",
            "branch": branch.stdout.strip() if branch.returncode == 0 else "",
            "dirty": dirty.returncode != 0,
        }
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return {}
