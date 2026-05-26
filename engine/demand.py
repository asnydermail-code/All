"""Demand logic -- the core (§4).

All functions are pure and take explicit inputs so they can be unit-tested
in isolation and gut-checked against the inputs behind every number.
"""

from __future__ import annotations

import pandas as pd

from . import config


# --------------------------------------------------------------------------
# 4.1 MTD via formula (VALIDATED EXACT against LPF)
# --------------------------------------------------------------------------
def compute_mtd(ytd_sold: float, month_cols: dict[str, float], month_num: int) -> float:
    """MTD = YTD - sum(completed months this calendar year).

    `month_num` is the calendar month (Jan=1). Completed months = month_num-1,
    taken as the most-recent buckets 1_Mo_Ago .. (month_num-1)_Mo_Ago.
    Assumes a January fiscal-year start. Clipped at 0.
    """
    completed = max(0, month_num - 1)
    done_sum = sum(month_cols.get(f"{i}_Mo_Ago", 0.0) for i in range(1, completed + 1))
    return max(0.0, ytd_sold - done_sum)


# --------------------------------------------------------------------------
# 4.2 Net positions -- two definitions
# --------------------------------------------------------------------------
def physical_net(qoh: float, commit: float) -> float:
    """QOH - ComitQty. Ignores open POs -> true exposure for Stockout Alarm."""
    return qoh - commit


def position_net(qoh: float, commit: float, po_qty: float) -> float:
    """QOH - ComitQty + POQty. Includes open POs -> Buy List quantity basis."""
    return qoh - commit + po_qty


# --------------------------------------------------------------------------
# 4.3 Run rate -- month-blend + recency look-back + decline guard
# --------------------------------------------------------------------------
def blended_now(mtd: float, last_month_actual: float, billing_day: int) -> float:
    """Blend live MTD pace with last month's actual to handle month-start reset."""
    day = max(1, int(billing_day))
    w_mtd = min(1.0, day / config.BILLING_DAYS_PER_MONTH)
    mtd_projected = mtd / day * config.BILLING_DAYS_PER_MONTH
    return w_mtd * mtd_projected + (1.0 - w_mtd) * last_month_actual


def mtd_projected_full_month(mtd: float, billing_day: int) -> float:
    day = max(1, int(billing_day))
    return mtd / day * config.BILLING_DAYS_PER_MONTH


def recency_base(series: list[float]) -> float:
    """Recency-weighted average of [blended_now, 1_mo, 2_mo, 3_mo] with the
    decline guard applied (§4.3)."""
    w = config.RECENCY_WEIGHTS
    s = (series + [0.0, 0.0, 0.0, 0.0])[:4]
    base = sum(v * wt for v, wt in zip(s, w))

    # Decline guard: if recent two-period avg < 60% of older two-period avg,
    # cap base at the recent level. A declining SKU must NEVER buy above its
    # recent rate.
    recent_avg = (s[0] + s[1]) / 2.0
    older_avg = (s[2] + s[3]) / 2.0
    if older_avg > 0 and recent_avg < config.DECLINE_GUARD_RATIO * older_avg:
        base = min(base, recent_avg)
    return base


# --------------------------------------------------------------------------
# 4.4 POS = reliability filter (NOT growth)
# --------------------------------------------------------------------------
def reliable_monthly(
    mtd_projected: float,
    recency_weighted_base: float,
    txn_count: int,
    one_mo_ago: float,
) -> float:
    """Scale trust with transaction count; never project above recent rate."""
    trust = min(1.0, txn_count / config.TRUST_SATURATION_TXNS)
    val = trust * mtd_projected + (1.0 - trust) * recency_weighted_base
    ceiling = max(mtd_projected, one_mo_ago, recency_weighted_base)
    return min(val, ceiling)


# --------------------------------------------------------------------------
# Period helpers
# --------------------------------------------------------------------------
def as_of_period(pos: pd.DataFrame) -> tuple[int, int]:
    """(month_num, current_billing_day) inferred from the POS export.

    Month is the latest invoice month present (proxy for the export date);
    billing day is the max billing day observed within that month.
    """
    valid = pos.dropna(subset=["invoice_date"])
    if valid.empty:
        raise ValueError("POS data has no parseable Invoice Date values.")
    latest = valid["invoice_date"].max()
    month_num = int(latest.month)
    same_month = valid[
        (valid["invoice_date"].dt.year == latest.year)
        & (valid["invoice_date"].dt.month == month_num)
    ]
    days = same_month["billing_day"].dropna()
    billing_day = int(days.max()) if not days.empty else config.BILLING_DAYS_PER_MONTH
    return month_num, billing_day


def txn_counts_current_month(pos: pd.DataFrame, month_num: int) -> pd.Series:
    """Transaction (invoice-line) counts per SKU in the current month."""
    valid = pos.dropna(subset=["invoice_date"])
    cur = valid[valid["invoice_date"].dt.month == month_num]
    cur = cur[cur["qty_ship"] != 0]
    return cur.groupby(["mfr", "sku"]).size()
