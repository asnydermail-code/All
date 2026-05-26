"""Load editable config (consolidations, freight) from the data layer (§13.1).

These are DATA Andrew maintains, not engine code. The engine receives them as
plain arguments, keeping it portable and dataset-agnostic.
"""

from __future__ import annotations

import json
import os

from engine.consolidation import VALID_TYPES, Consolidation

_HERE = os.path.dirname(os.path.abspath(__file__))
_CONFIG_DIR = os.path.join(_HERE, "config")


def load_consolidations(path: str | None = None) -> list[Consolidation]:
    path = path or os.path.join(_CONFIG_DIR, "consolidations.json")
    if not os.path.exists(path):
        return []
    with open(path) as f:
        blob = json.load(f)
    rules = []
    for r in blob.get("rules", []):
        ctype = str(r["type"]).strip().upper()
        if ctype not in VALID_TYPES:
            raise ValueError(f"Unknown consolidation type {ctype!r} in {path}")
        rules.append(Consolidation(
            type=ctype,
            dying_mfr=r["dying_mfr"], dying_sku=r["dying_sku"],
            successor_mfr=r.get("successor_mfr"),
            successor_sku=r.get("successor_sku"),
            note=r.get("note", ""),
        ))
    return rules


def load_freight_config(path: str | None = None) -> dict:
    path = path or os.path.join(_CONFIG_DIR, "freight.json")
    if not os.path.exists(path):
        return {"weight_freight_vendors": {}, "wire_weights_lb_per_ft": {}}
    with open(path) as f:
        blob = json.load(f)
    return {
        "weight_freight_vendors": {
            str(k).strip().upper(): v
            for k, v in blob.get("weight_freight_vendors", {}).items()
        },
        "wire_weights_lb_per_ft": blob.get("wire_weights_lb_per_ft", {}),
    }
