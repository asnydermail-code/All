"""Engine orchestration -- PURE (§13.1).

Inputs: normalized dataframes (from the data layer) + consolidation rules.
Output: one fully-explained result row per managed SKU. No file paths, no
credentials, no UI. Every output carries the inputs behind it (MTD, txn count,
run rate, lead time, nets) so a wrong number is diagnosable (§11).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from . import config, consolidation, demand, leadtime, quantity
from .config import MONTH_COLS


@dataclass
class SkuResult:
    mfr: str
    sku: str
    qoh: float = 0.0
    commit: float = 0.0
    po_qty: float = 0.0
    ytd_sold: float = 0.0
    mtd: float = 0.0
    mtd_projected: float = 0.0
    txn_count: int = 0
    one_mo_ago: float = 0.0
    blended_now: float = 0.0
    recency_base: float = 0.0
    reliable_monthly: float = 0.0
    daily: float = 0.0
    lead_time: float = 0.0
    target_days: float = 0.0
    physical_net: float = 0.0
    position_net: float = 0.0
    reorder_point: float = 0.0
    order_up_to: float = 0.0
    raw_need: float = 0.0
    pack: float = 0.0
    buy_qty: float = 0.0
    days_to_stockout: float = float("inf")
    band: str = "GREY"
    open_po_qty: float = 0.0
    blocked: bool = False
    consolidation_type: str = ""
    notes: list[str] = field(default_factory=list)


def _months_dict(row) -> dict[str, float]:
    return {c: float(row.get(c, 0.0)) for c in MONTH_COLS}


def _band(physical_net: float, daily: float) -> tuple[float, str]:
    if physical_net < 0:
        return (0.0 if daily <= 0 else physical_net / daily, "RED")
    if daily <= 0:
        return (float("inf"), "GREY")
    dts = physical_net / daily
    if dts <= 0:
        return dts, "RED"
    if dts < config.BAND_ORANGE_DAYS:
        return dts, "ORANGE"
    if dts < config.BAND_YELLOW_DAYS:
        return dts, "YELLOW"
    return dts, "GREY"


def run_engine(
    data: dict,
    consolidations: list[consolidation.Consolidation] | None = None,
    as_of: pd.Timestamp | None = None,
) -> pd.DataFrame:
    """Compute results for every MANAGE SKU.

    `data` is the data-layer bundle: {lpf, pos, lead, terms, packs}.
    `consolidations` is the editable rule list (data layer); defaults to none.
    """
    consolidations = consolidations or []
    lpf = data["lpf"]
    pos = data["pos"]
    lead = data["lead"]
    terms = data["terms"]
    packs = data["packs"]

    as_of = as_of or pd.Timestamp.today()
    month_num, billing_day = demand.as_of_period(pos)
    txn_counts = demand.txn_counts_current_month(pos, month_num)

    terms_by_mfr = {r["mfr"]: r for _, r in terms.iterrows()}
    form_estimates = {
        m: t["lead_time_est"]
        for m, t in terms_by_mfr.items()
        if pd.notna(t["lead_time_est"])
    }
    lead_by_mfr = leadtime.lead_time_per_mfr(lead, form_estimates, as_of=as_of)
    open_po = leadtime.open_po_qty_per_sku(lead, as_of=as_of)

    consol_lookup = consolidation.build_lookup(consolidations)
    fold_inherit = consolidation.fold_inheritance(consolidations)

    lpf_by_key = {(r["mfr"], r["sku"]): r for _, r in lpf.iterrows()}

    def reliable_for(mfr, sku) -> tuple[float, dict]:
        row = lpf_by_key.get((mfr, sku))
        if row is None:
            return 0.0, {}
        months = _months_dict(row)
        mtd = demand.compute_mtd(row["ytd_sold"], months, month_num)
        mtd_proj = demand.mtd_projected_full_month(mtd, billing_day)
        one_mo = months["1_Mo_Ago"]
        bnow = demand.blended_now(mtd, one_mo, billing_day)
        series = [bnow, one_mo, months["2_Mo_Ago"], months["3_Mo_Ago"]]
        base = demand.recency_base(series)
        txn = int(txn_counts.get((mfr, sku), 0))
        rel = demand.reliable_monthly(mtd_proj, base, txn, one_mo)
        diag = {
            "mtd": mtd, "mtd_projected": mtd_proj, "txn_count": txn,
            "one_mo_ago": one_mo, "blended_now": bnow, "recency_base": base,
        }
        return rel, diag

    results: list[SkuResult] = []
    for _, row in lpf.iterrows():
        mfr, sku = row["mfr"], row["sku"]
        term = terms_by_mfr.get(mfr)

        if term is None or term["manage_level"] != config.MANAGE:
            continue

        res = SkuResult(mfr=mfr, sku=sku)
        res.qoh = float(row["qoh"])
        res.commit = float(row["commit"])
        res.po_qty = float(row["po_qty"])
        res.ytd_sold = float(row["ytd_sold"])
        res.physical_net = demand.physical_net(res.qoh, res.commit)
        res.position_net = demand.position_net(res.qoh, res.commit, res.po_qty)
        res.open_po_qty = float(open_po.get((mfr, sku), 0.0))

        lt = lead_by_mfr.get(mfr, {})
        res.lead_time = float(lt.get("lead", config.LEAD_FALLBACK_DAYS))
        if lt.get("divergence_flag"):
            res.notes.append(
                f"lead-time divergence: realized ~{lt.get('realized_median'):.0f} "
                f"vs form ~{lt.get('form_est'):.0f}"
            )
        tgt = term["target_days"]
        res.target_days = float(tgt) if pd.notna(tgt) else config.DEFAULT_TARGET_DAYS

        rel, diag = reliable_for(mfr, sku)
        consol = consol_lookup.get((mfr, sku))
        if (mfr, sku) in fold_inherit:
            dying = fold_inherit[(mfr, sku)]
            inh_rel, inh_diag = reliable_for(*dying)
            if inh_rel > rel:  # successor history empty -> inherit dying rate
                rel, diag = inh_rel, inh_diag
                res.notes.append(
                    f"FOLD: inherits {dying[0]} {dying[1]} run rate ({inh_rel:.0f}/mo)"
                )
        res.reliable_monthly = rel
        for k, v in diag.items():
            setattr(res, k, v)

        om = quantity.order_math(rel, res.position_net, res.lead_time, res.target_days)
        res.daily = om["daily"]
        res.reorder_point = om["reorder_point"]
        res.order_up_to = om["order_up_to"]
        res.raw_need = om["raw_need"]
        res.pack = quantity.resolve_pack(mfr, sku, term["pack_note"], packs)
        res.buy_qty = quantity.final_quantity(res.raw_need, res.pack)

        res.days_to_stockout, res.band = _band(res.physical_net, res.daily)

        if consol is not None:
            res.consolidation_type = consol.type
            if consol.type in (consolidation.FOLD, consolidation.ZERO):
                res.buy_qty = 0.0
                res.raw_need = 0.0
                res.notes.append(f"{consol.type}: {consol.note}")
            elif consol.type == consolidation.DRAIN:
                res.buy_qty = 0.0
                res.notes.append(f"DRAIN: {consol.note}")

        if bool(term["do_not_buy"]):
            res.blocked = True
            res.buy_qty = 0.0
            res.notes.append("DO NOT BUY (vendor-level block)")

        results.append(res)

    return _to_frame(results)


def _to_frame(results: list[SkuResult]) -> pd.DataFrame:
    rows = []
    for r in results:
        d = r.__dict__.copy()
        d["notes"] = "; ".join(r.notes)
        rows.append(d)
    df = pd.DataFrame(rows)
    if not df.empty:
        df = df.sort_values(["mfr", "sku"]).reset_index(drop=True)
    return df
