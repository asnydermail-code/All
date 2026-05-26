"""Derive the two outputs and supporting panels (§7) from engine results.

Pure: takes the result frame (+ optional freight config) and returns frames.
The freight config (which vendors gate on weight, their thresholds, per-foot
wire weights) is passed in by the data layer -- not baked into the engine.
"""

from __future__ import annotations

import pandas as pd


# --------------------------------------------------------------------------
# 7.1 Stockout Alarm -- PHYSICAL net basis
# --------------------------------------------------------------------------
def stockout_alarm(results: pd.DataFrame) -> pd.DataFrame:
    """At-risk SKUs by physical net; only run rate > 0; alpha by mfr (§7.1)."""
    if results.empty:
        return results
    df = results[results["reliable_monthly"] > 0].copy()
    df = df[df["band"].isin(["RED", "ORANGE", "YELLOW", "GREY"])]
    df["exposure_kind"] = df["open_po_qty"].apply(
        lambda q: "exposed_nothing_inbound" if q <= 0 else "exposed_has_open_po"
    )
    band_order = {"RED": 0, "ORANGE": 1, "YELLOW": 2, "GREY": 3}
    df["_b"] = df["band"].map(band_order)
    df = df.sort_values(["mfr", "_b", "days_to_stockout"]).drop(columns="_b")
    cols = [
        "mfr", "sku", "band", "physical_net", "days_to_stockout", "daily",
        "reliable_monthly", "lead_time", "open_po_qty", "exposure_kind", "notes",
    ]
    return df[cols].reset_index(drop=True)


# --------------------------------------------------------------------------
# 7.2 Daily Buy List -- POSITION net basis
# --------------------------------------------------------------------------
def buy_list(results: pd.DataFrame) -> pd.DataFrame:
    """Pack-rounded, PO-aware buy quantities > 0, alpha by mfr then SKU (§7.2)."""
    if results.empty:
        return results
    df = results[(results["buy_qty"] > 0) & (~results["blocked"])].copy()
    df = df.sort_values(["mfr", "sku"])
    cols = [
        "mfr", "sku", "buy_qty", "pack", "raw_need", "position_net",
        "reorder_point", "order_up_to", "reliable_monthly", "daily",
        "lead_time", "target_days", "txn_count", "mtd", "notes",
    ]
    return df[cols].reset_index(drop=True)


# --------------------------------------------------------------------------
# 7.2 Vendor Totals / "build vs rip" panel
# --------------------------------------------------------------------------
def _wire_weight_lb(sku: str, qty: float, wire_weights: dict[str, float]) -> float | None:
    s = str(sku).strip().upper()
    for prefix, w in wire_weights.items():
        if s.startswith(prefix.upper()) or prefix.upper() in s:
            return qty * w
    return None


def vendor_build_vs_rip(
    results: pd.DataFrame,
    weight_freight_vendors: dict[str, dict] | None = None,
    wire_weights: dict[str, float] | None = None,
) -> pd.DataFrame:
    """Per vendor: accumulated order vs MOQ / free-freight threshold (§7.2).

    `weight_freight_vendors`: {mfr: {"free_lb": x, "min_lb": y|None}} -- which
    vendors gate on weight. `wire_weights`: {catalog_prefix: lb_per_ft}. Both
    supplied by the data layer (vendor-specific, not engine constants).
    """
    if results.empty:
        return results
    weight_freight_vendors = weight_freight_vendors or {}
    wire_weights = wire_weights or {}
    buying = results[results["buy_qty"] > 0]
    rows = []
    for mfr, grp in buying.groupby("mfr"):
        total_qty = float(grp["buy_qty"].sum())
        n_lines = int(len(grp))

        if mfr in weight_freight_vendors:
            cfg = weight_freight_vendors[mfr]
            free_lb = cfg.get("free_lb")
            min_lb = cfg.get("min_lb")
            total_lb = 0.0
            measurable = True
            for _, r in grp.iterrows():
                w = _wire_weight_lb(r["sku"], r["buy_qty"], wire_weights)
                if w is None:
                    measurable = False
                else:
                    total_lb += w
            gate = min_lb if min_lb is not None else free_lb
            if not measurable:
                status = "CHECK (unmapped wire weight)"
            elif free_lb is not None and total_lb >= free_lb:
                status = "RIP — freight-allowed"
            else:
                status = f"BUILD — {total_lb:.0f} lb of {gate} min"
            rows.append({
                "mfr": mfr, "basis": "weight", "n_lines": n_lines,
                "total_qty": total_qty, "total_lb": round(total_lb, 1),
                "threshold": free_lb, "status": status,
            })
        else:
            rows.append({
                "mfr": mfr, "basis": "dollar(eyeball)", "n_lines": n_lines,
                "total_qty": total_qty, "total_lb": None,
                "threshold": None, "status": "eyeball qty vs $ freight threshold",
            })
    return pd.DataFrame(rows).sort_values("mfr").reset_index(drop=True)


# --------------------------------------------------------------------------
# 7.2 Callouts -- consolidations / blocks the engine will NOT auto-buy (§8)
# --------------------------------------------------------------------------
def callouts(results: pd.DataFrame) -> pd.DataFrame:
    if results.empty:
        return results
    df = results[(results["consolidation_type"] != "") | (results["blocked"])].copy()
    cols = ["mfr", "sku", "consolidation_type", "blocked", "reliable_monthly",
            "physical_net", "position_net", "notes"]
    return df[cols].sort_values(["mfr", "sku"]).reset_index(drop=True)
