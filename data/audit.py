"""Run audit log (§13.4).

Log each run -- timestamp, which export files, row counts -- so a stale-data
run is detectable after the fact, not just live. Append-only JSONL, gitignored.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone

from . import settings


def log_run(data: dict, result_count: int, staleness: dict | None = None,
            log_path: str | None = None) -> dict:
    log_path = log_path or settings.audit_log_path()
    files = data.get("files", {})
    record = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "files": {k: (os.path.basename(v) if v else None) for k, v in files.items()},
        "row_counts": {
            "lpf": int(len(data["lpf"])),
            "pos": int(len(data["pos"])),
            "lead": int(len(data["lead"])),
            "terms": int(len(data["terms"])),
        },
        "managed_results": int(result_count),
        "stale": bool(staleness.get("is_stale")) if staleness else None,
        "latest_invoice_date": staleness.get("latest_invoice_date") if staleness else None,
    }
    os.makedirs(os.path.dirname(log_path), exist_ok=True)
    with open(log_path, "a") as f:
        f.write(json.dumps(record) + "\n")
    return record


def recent_runs(n: int = 20, log_path: str | None = None) -> list[dict]:
    log_path = log_path or settings.audit_log_path()
    if not os.path.exists(log_path):
        return []
    with open(log_path) as f:
        lines = f.readlines()
    return [json.loads(x) for x in lines[-n:]]
