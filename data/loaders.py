"""Data layer (§13.1): the ONLY place that knows how to read the ERP exports.

Normalizes each input to the dataframe contract the engine consumes, handling
every documented quirk (§2). Swappable: file-drop today, scheduled pull or a
sanctioned ERP connection tomorrow, without touching the engine. No dataset
values are baked into logic -- whatever file is fed, in its format, is read.
"""

from __future__ import annotations

import glob
import os
import re

import numpy as np
import pandas as pd

from engine.config import MONTH_COLS


# --------------------------------------------------------------------------
# File discovery
# --------------------------------------------------------------------------
def _find(data_dir: str, pattern: str) -> str | None:
    matches = sorted(glob.glob(os.path.join(data_dir, pattern)))
    return matches[-1] if matches else None


def discover_files(data_dir: str) -> dict[str, str | None]:
    return {
        "lpf": _find(data_dir, "*LPF_Snapshot*.xlsx"),
        "pos": _find(data_dir, "*POS_Data*.xlsx"),
        "lead": _find(data_dir, "*Lead_Times*.xlsx"),
        "vendor": _find(data_dir, "Vendor_Terms_Input_Form*.xlsx"),
    }


def _norm(s) -> str:
    return str(s).strip().upper()


# --------------------------------------------------------------------------
# 2.1 LPF Snapshot -- GOSPEL for magnitude
# --------------------------------------------------------------------------
def load_lpf(path: str) -> pd.DataFrame:
    df = pd.read_excel(path)
    df.columns = [str(c).strip() for c in df.columns]

    # Drop the unreliable Month_To_Date column if present (§2.1).
    for c in list(df.columns):
        if c.replace(" ", "").lower() == "month_to_date":
            df = df.drop(columns=[c])

    df["mfr"] = df["MfrCode"].map(_norm)
    df["sku"] = df["CatalogNo"].map(_norm)

    numeric = ["QOH Primary Whse", "ComitQty", "POQty", "YTD QTY Sold"] + MONTH_COLS
    for c in numeric:
        if c not in df.columns:
            df[c] = 0.0
        df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0.0)  # NaN -> 0

    df = df.rename(columns={
        "QOH Primary Whse": "qoh",
        "ComitQty": "commit",
        "POQty": "po_qty",
        "YTD QTY Sold": "ytd_sold",
    })
    df["commit"] = df["commit"].abs()  # stored positive; enforce
    return df


# --------------------------------------------------------------------------
# 2.2 POS Data -- reliability filter + billing day (NOT magnitude)
# --------------------------------------------------------------------------
def _parse_billing_day(val) -> int | None:
    """'21C' / '21' / 21 -> 21. Folds closing-batch suffix into the day."""
    if pd.isna(val):
        return None
    m = re.search(r"\d+", str(val))
    return int(m.group()) if m else None


def load_pos(path: str) -> pd.DataFrame:
    df = pd.read_excel(path)
    df.columns = [str(c).strip() for c in df.columns]

    df["mfr"] = df["Mfr"].map(_norm)
    df["sku"] = df["CatalogNo"].map(_norm)
    df["billing_day"] = df["Billing Day"].map(_parse_billing_day)
    df["qty_ship"] = pd.to_numeric(df["QTY Ship"], errors="coerce").fillna(0.0)
    df["invoice_date"] = pd.to_datetime(df["Invoice Date"], errors="coerce")
    return df


# --------------------------------------------------------------------------
# 2.3 Lead Times / Open PO
# --------------------------------------------------------------------------
def load_lead(path: str) -> pd.DataFrame:
    df = pd.read_excel(path)
    df.columns = [str(c).strip() for c in df.columns]

    df["mfr"] = df["Mfr"].map(_norm)
    df["sku"] = df["Catalog #"].map(_norm)
    df["purchase_type"] = df["Purchase Type"].map(_norm)
    df["po_number"] = df["PO#"].astype(str).str.strip()
    df["po_date"] = pd.to_datetime(df["PO Date"], errors="coerce")
    df["rcvd_date"] = pd.to_datetime(df["RcvdDate"], errors="coerce")
    df["qty_ordered"] = pd.to_numeric(df["Qty Ordered"], errors="coerce").fillna(0.0)
    df["qty_received"] = pd.to_numeric(df["Qty Received"], errors="coerce").fillna(0.0)
    return df


# --------------------------------------------------------------------------
# 2.4 Vendor Terms Form -- hand-maintained
# --------------------------------------------------------------------------
def _avg_range(val, default=np.nan) -> float:
    """'45-60' -> 52.5 ; '30' -> 30 ; blank/text -> default."""
    if pd.isna(val):
        return default
    nums = re.findall(r"\d+\.?\d*", str(val))
    if not nums:
        return default
    nums = [float(n) for n in nums]
    return sum(nums) / len(nums)


def load_vendor_terms(path: str) -> dict:
    """Returns {'terms': DataFrame, 'packs': {(mfr,sku): pack_qty}}."""
    xl = pd.ExcelFile(path)

    terms = pd.read_excel(xl, sheet_name="Vendor Terms")
    terms.columns = [str(c).strip() for c in terms.columns]
    terms["mfr"] = terms["Mfr Code"].map(_norm)
    terms["manage_level"] = terms["Manage Level"].map(
        lambda v: _norm(v) if not pd.isna(v) else "OFF"
    )
    terms["lead_time_est"] = terms["LeadTimeEst"].map(_avg_range)
    terms["target_days"] = terms["Target Days OH"].map(_avg_range)
    terms["free_freight_threshold"] = pd.to_numeric(
        terms.get("Free Freight Threshold ($)"), errors="coerce"
    )
    terms["pack_note"] = terms.get("Pack / Spool Size", "").astype(str)
    terms["notes"] = terms.get("Additional Notes", "").astype(str)
    terms["do_not_buy"] = terms["notes"].str.upper().str.contains("DO NOT BUY")

    packs = _load_unit_sheets(xl)
    return {"terms": terms, "packs": packs}


def _load_unit_sheets(xl: pd.ExcelFile) -> dict[tuple[str, str], float]:
    """Per-SKU pack sizes from the SNRAC / IRIDG / PEGSO unit sheets (§2.4)."""
    packs: dict[tuple[str, str], float] = {}

    def add(mfr, sku_col, qty_col, sheet):
        if sheet not in xl.sheet_names:
            return
        d = pd.read_excel(xl, sheet_name=sheet)
        d.columns = [str(c).strip() for c in d.columns]
        if sku_col not in d.columns or qty_col not in d.columns:
            return
        for _, r in d.iterrows():
            sku = r[sku_col]
            qty = pd.to_numeric(r[qty_col], errors="coerce")
            if pd.isna(sku) or pd.isna(qty) or qty <= 0:
                continue
            packs[(_norm(mfr), _norm(sku))] = float(qty)

    add("SNRAC", "SKU", "Standard Package Qty", "SNRAC Units")
    add("IRIDG", "Item #", "Lot Qty", "IRIDG Units")
    add("PEGSO", "Part Number", "Qty Per Box", "PEGSO Units")
    return packs


# --------------------------------------------------------------------------
# Load everything from a directory
# --------------------------------------------------------------------------
def load_all(data_dir: str) -> dict:
    files = discover_files(data_dir)
    missing = [k for k, v in files.items() if v is None]
    if missing:
        raise FileNotFoundError(
            f"Missing input file(s) in {data_dir!r}: {missing}. Found: {files}"
        )
    vendor = load_vendor_terms(files["vendor"])
    return {
        "lpf": load_lpf(files["lpf"]),
        "pos": load_pos(files["pos"]),
        "lead": load_lead(files["lead"]),
        "terms": vendor["terms"],
        "packs": vendor["packs"],
        "files": files,
    }
