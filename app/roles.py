"""Field-level visibility / role tiers (§13.2).

Visibility is configurable from day one and defaults to least-privileged.
Implemented as a role -> allowed-columns map at the UI layer (no business
logic here). The hook for restricted fields (cost/margin) exists now even
though those columns are absent, so adding them later needs no re-architecting.
"""

from __future__ import annotations

import pandas as pd

# Columns the operational "viewer" tier may see.
VIEWER_COLS = {
    "mfr", "sku", "band", "days_to_stockout", "physical_net", "position_net",
    "open_po_qty", "reliable_monthly", "daily", "buy_qty", "exposure_kind",
    "consolidation_type", "blocked", "notes", "status", "basis", "n_lines",
    "total_qty",
}

# Additional columns the "buyer" tier may see (vendor terms, lead times, etc.).
BUYER_EXTRA_COLS = {
    "lead_time", "target_days", "pack", "raw_need", "reorder_point",
    "order_up_to", "mtd", "mtd_projected", "txn_count", "one_mo_ago",
    "blended_now", "recency_base", "ytd_sold", "qoh", "commit", "po_qty",
    "total_lb", "threshold",
}

# Restricted fields (vendor pricing / cost / margin) -- gated to admin only.
# None exist in the current build; listed so they are gated automatically if
# ever added (§13.2).
RESTRICTED_FIELDS = {
    "cost", "unit_cost", "extended_cost", "margin", "gross_margin", "price",
}

ROLES = ("viewer", "buyer", "admin")


def allowed_columns(role: str) -> set[str] | None:
    """Return the allowed-column set for a role, or None for 'all' (admin)."""
    role = (role or "viewer").lower()
    if role == "admin":
        return None  # everything, including restricted fields
    if role == "buyer":
        return VIEWER_COLS | BUYER_EXTRA_COLS
    return set(VIEWER_COLS)  # default least-privileged


def filter_columns(df: pd.DataFrame, role: str) -> pd.DataFrame:
    """Drop columns the role may not see (preserving order)."""
    if df is None or df.empty:
        return df
    allowed = allowed_columns(role)
    if allowed is None:
        return df
    cols = [
        c for c in df.columns
        if c in allowed and c.lower() not in RESTRICTED_FIELDS
    ]
    return df[cols]
