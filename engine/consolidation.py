"""Typed consolidation framework -- LOGIC ONLY (§8).

The *rules* (which SKU folds into which) are data Andrew maintains; they are
loaded from editable config by the data layer and passed into the engine.
This module only defines the shape of a rule and how the engine applies it.

Types:
  FOLD  - successor inherits the dying SKU's run rate; dying SKU -> 0 buy.
  ZERO  - successor already carries full demand; just zero the dying SKU.
  DRAIN - callout only; never auto-managed. Each carries an explanatory note.
"""

from __future__ import annotations

from dataclasses import dataclass

FOLD = "FOLD"
ZERO = "ZERO"
DRAIN = "DRAIN"
VALID_TYPES = {FOLD, ZERO, DRAIN}


@dataclass(frozen=True)
class Consolidation:
    type: str
    dying_mfr: str
    dying_sku: str
    successor_mfr: str | None = None
    successor_sku: str | None = None
    note: str = ""


def _key(mfr, sku) -> tuple[str, str]:
    return (str(mfr).strip().upper(), str(sku).strip().upper())


def build_lookup(rules: list[Consolidation]) -> dict[tuple[str, str], Consolidation]:
    """Dying SKU -> Consolidation."""
    return {_key(c.dying_mfr, c.dying_sku): c for c in rules}


def fold_inheritance(rules: list[Consolidation]) -> dict[tuple[str, str], tuple[str, str]]:
    """Successor SKU -> dying SKU, for FOLD rules only."""
    out: dict[tuple[str, str], tuple[str, str]] = {}
    for c in rules:
        if c.type == FOLD and c.successor_mfr and c.successor_sku:
            out[_key(c.successor_mfr, c.successor_sku)] = _key(c.dying_mfr, c.dying_sku)
    return out
