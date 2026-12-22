"""Minimal .env loader — no external dependency.

Reads KEY=VALUE lines from the project-root .env file into os.environ
(existing environment variables are never overwritten). Call load_env()
before reading secrets like HF_TOKEN.
"""

import os
from pathlib import Path

_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
_loaded = False


def load_env() -> None:
    """Load .env into os.environ once per process (idempotent)."""
    global _loaded
    if _loaded:
        return
    _loaded = True

    if not _ENV_PATH.exists():
        return

    with open(_ENV_PATH, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value
