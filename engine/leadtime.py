"""Lead-time computation and open-PO extraction (§6, §2.3)."""

from __future__ import annotations

import pandas as pd

from . import config


def _median(values: pd.Series) -> float | None:
    return float(values.median()) if len(values) else None


def realized_lines(lead: pd.DataFrame) -> pd.DataFrame:
    """NON + EDI lines with a received date and non-negative realized lead."""
    df = lead[lead["purchase_type"].isin(config.VENDOR_PURCHASE_TYPES)].copy()
    df = df.dropna(subset=["rcvd_date", "po_date"])
    df["lead_days"] = (df["rcvd_date"] - df["po_date"]).dt.days
    return df[df["lead_days"] >= 0]


def lead_time_per_mfr(
    lead: pd.DataFrame,
    form_estimates: dict[str, float],
    as_of: pd.Timestamp | None = None,
) -> dict[str, dict]:
    """Per-mfr lead time with the recent/all/form blend (§6).

    Returns {mfr: {lead, basis, n_recent, n_all, form_est, realized_median,
    divergence_flag}}.
    """
    as_of = as_of or pd.Timestamp.today()
    recent_cutoff = as_of - pd.Timedelta(days=config.LEAD_RECENT_WINDOW_DAYS)
    realized = realized_lines(lead)

    out: dict[str, dict] = {}
    mfrs = set(realized["mfr"].unique()) | set(form_estimates.keys())
    for mfr in mfrs:
        sub = realized[realized["mfr"] == mfr]
        recent = sub[sub["po_date"] >= recent_cutoff]
        form_est = form_estimates.get(mfr)
        med_all = _median(sub["lead_days"])
        med_recent = _median(recent["lead_days"])

        if len(recent) >= config.LEAD_RECENT_MIN_LINES:
            wr, wa = config.LEAD_RECENT_BLEND
            lead_val = wr * med_recent + wa * med_all
            basis = "recent+all"
        elif len(sub) >= config.LEAD_ALL_MIN_LINES and form_est is not None:
            wa, wf = config.LEAD_ALL_BLEND
            lead_val = wa * med_all + wf * form_est
            basis = "all+form"
        elif form_est is not None:
            lead_val = form_est
            basis = "form"
        else:
            lead_val = config.LEAD_FALLBACK_DAYS
            basis = "fallback"

        divergence = (
            form_est is not None
            and med_all is not None
            and abs(med_all - form_est) > config.LEAD_DIVERGENCE_FLAG_DAYS
        )

        out[mfr] = {
            "lead": float(lead_val),
            "basis": basis,
            "n_recent": int(len(recent)),
            "n_all": int(len(sub)),
            "form_est": form_est,
            "realized_median": med_all,
            "divergence_flag": bool(divergence),
        }
    return out


def open_pos(lead: pd.DataFrame, as_of: pd.Timestamp | None = None) -> pd.DataFrame:
    """Genuine open POs: vendor lines with no RcvdDate from the last 90 days (§2.3).

    Stale (>90 day) unreceived lines are abandoned, not real -- excluded.
    Coverage math should still trust LPF POQty; this is for tracking only.
    """
    as_of = as_of or pd.Timestamp.today()
    cutoff = as_of - pd.Timedelta(days=config.OPEN_PO_MAX_AGE_DAYS)
    df = lead[lead["purchase_type"].isin(config.VENDOR_PURCHASE_TYPES)].copy()
    df = df[df["rcvd_date"].isna()]
    df = df.dropna(subset=["po_date"])
    return df[df["po_date"] >= cutoff]


def open_po_qty_per_sku(lead: pd.DataFrame, as_of: pd.Timestamp | None = None) -> pd.Series:
    """Open-PO quantity per (mfr, sku) for Stockout-Alarm context (§7.1)."""
    op = open_pos(lead, as_of)
    if op.empty:
        return pd.Series(dtype=float)
    return op.groupby(["mfr", "sku"])["qty_ordered"].sum()
