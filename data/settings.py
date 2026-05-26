"""Paths and environment config (§13.1 / §13.3).

The ONLY place that resolves where things live. Secrets/paths come from the
environment (optionally a gitignored .env), never hardcoded, never committed.
A future sanctioned ERP connection would add its credentials here.
"""

from __future__ import annotations

import os

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)


def _load_dotenv() -> None:
    """Minimal .env loader (no hard dependency on python-dotenv)."""
    path = os.path.join(_ROOT, ".env")
    if not os.path.exists(path):
        return
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())


_load_dotenv()


def data_dir() -> str:
    """Folder holding the four exports. Override with GT_DATA_DIR."""
    return os.environ.get(
        "GT_DATA_DIR",
        os.path.join(_ROOT, "fixtures", "sample_data"),
    )


def audit_log_path() -> str:
    return os.environ.get(
        "GT_AUDIT_LOG",
        os.path.join(_ROOT, "data", "logs", "runs.jsonl"),
    )


def default_role() -> str:
    """Least-privileged by default (§13.2)."""
    return os.environ.get("GT_DEFAULT_ROLE", "viewer")
