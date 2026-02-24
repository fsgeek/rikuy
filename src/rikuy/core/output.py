"""JSONL output and manifest management."""

import json
from pathlib import Path


def append_jsonl(output_file: Path, record: dict):
    """Append a single JSON record to a JSONL file.

    Creates the file (and parent directories) if they don't exist.
    """
    output_file.parent.mkdir(parents=True, exist_ok=True)
    with open(output_file, "a") as f:
        f.write(json.dumps(record, default=str) + "\n")
