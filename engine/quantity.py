"""Quantity logic and pack rounding (§5)."""

from __future__ import annotations

import math
import re

from . import config


def order_math(
    reliable_monthly: float,
    position_net: float,
    lead_time: float,
    target_days: float,
) -> dict:
    """Compute reorder point, order-up-to, and RAW need (pre-pack, §5)."""
    daily = reliable_monthly / 30.0
    safety_stock = config.SAFETY_FACTOR * daily * lead_time
    reorder_point = daily * lead_time + safety_stock
    order_up_to = daily * target_days + safety_stock

    if position_net <= reorder_point:
        raw_need = max(0.0, order_up_to - position_net)
    else:
        raw_need = 0.0

    return {
        "daily": daily,
        "safety_stock": safety_stock,
        "reorder_point": reorder_point,
        "order_up_to": order_up_to,
        "raw_need": raw_need,
    }


# --------------------------------------------------------------------------
# 5.1 Pack rounding (priority order)
# --------------------------------------------------------------------------
def _parse_pack_note(note: str) -> float | None:
    """Parse 'boxes of 10', '500 ft spool', '250', etc. -> number."""
    if not note:
        return None
    s = str(note).strip().lower()
    if not s or s in {"nan", "none"}:
        return None
    # "boxes of N", "box of N", "N per box", "spool of N", "N ft spool", bare N
    patterns = [
        r"(?:box(?:es)?|spool|reel|bag|case|carton|roll|bundle)s?\s*of\s*(\d+\.?\d*)",
        r"(\d+\.?\d*)\s*(?:ft|feet|')?\s*(?:spool|reel|box|bag|case|roll|bundle)",
        r"(\d+\.?\d*)\s*per\s*(?:box|spool|case|bag|bundle)",
        r"^(\d+\.?\d*)$",
    ]
    for p in patterns:
        m = re.search(p, s)
        if m:
            return float(m.group(1))
    return None


def resolve_pack(
    mfr: str,
    sku: str,
    pack_note: str,
    unit_sheet_packs: dict[tuple[str, str], float],
) -> float:
    """Pack size in priority order (§5.1):
    1) unit-sheet pack  2) form-note pattern  3) WIRE spool  4) round-to-10."""
    key = (str(mfr).strip().upper(), str(sku).strip().upper())

    # 1) unit sheet
    if key in unit_sheet_packs:
        return unit_sheet_packs[key]

    # 2) form-note pattern
    parsed = _parse_pack_note(pack_note)
    if parsed and parsed > 0:
        return parsed

    # 3) WIRE: 500 ft spools, 315 ft reels for BARESD6SOL
    if str(mfr).strip().upper() == "WIRE":
        if "BARESD6SOL" in str(sku).strip().upper():
            return config.WIRE_BARESD6SOL_REEL_FT
        return config.WIRE_SPOOL_FT

    # 4) blank -> round up to nearest 10
    return config.DEFAULT_PACK_ROUND


def round_up_to_pack(raw_need: float, pack: float) -> float:
    if pack <= 0:
        return math.ceil(raw_need)
    return math.ceil(raw_need / pack) * pack


# --------------------------------------------------------------------------
# 5.2 Suppression (on RAW need, before pack rounding)
# --------------------------------------------------------------------------
def final_quantity(raw_need: float, pack: float) -> float:
    """Suppress sub-threshold RAW need, THEN round up to pack."""
    if raw_need < config.SUPPRESS_RAW_NEED_BELOW:
        return 0.0
    return round_up_to_pack(raw_need, pack)
