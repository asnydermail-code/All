"""Graceful staleness check (§13.4).

A shared/live dashboard must not silently present old data. Compare the
export's latest activity to the calendar and warn loudly if it looks stale
(the observed 0700-export-returned-yesterday's-snapshot problem, §10).
"""

from __future__ import annotations

import pandas as pd

# Default: warn if the newest POS activity is more than this many days behind.
DEFAULT_STALE_AFTER_DAYS = 2


def staleness_report(
    data: dict,
    as_of: pd.Timestamp | None = None,
    stale_after_days: int = DEFAULT_STALE_AFTER_DAYS,
) -> dict:
    as_of = (as_of or pd.Timestamp.today()).normalize()
    pos = data["pos"]
    valid = pos.dropna(subset=["invoice_date"])

    warnings: list[str] = []
    latest_invoice = valid["invoice_date"].max() if not valid.empty else None
    days_behind = None
    if latest_invoice is not None:
        days_behind = int((as_of - latest_invoice.normalize()).days)
        if days_behind > stale_after_days:
            warnings.append(
                f"POS data looks STALE: newest invoice is {latest_invoice.date()} "
                f"({days_behind} days behind {as_of.date()}). The export pipeline "
                f"may have returned an old snapshot -- refresh before trusting."
            )

    # Billing day sanity within the latest month.
    billing_day = None
    if latest_invoice is not None:
        same_month = valid[
            (valid["invoice_date"].dt.year == latest_invoice.year)
            & (valid["invoice_date"].dt.month == latest_invoice.month)
        ]
        days = same_month["billing_day"].dropna()
        billing_day = int(days.max()) if not days.empty else None

    return {
        "is_stale": bool(warnings),
        "warnings": warnings,
        "latest_invoice_date": None if latest_invoice is None else str(latest_invoice.date()),
        "billing_day": billing_day,
        "days_behind": days_behind,
        "checked_at": str(as_of.date()),
    }
