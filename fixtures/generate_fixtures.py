"""Generate synthetic ERP exports matching the handoff's column shapes (§2).

These reproduce the §12 sanity-check SKUs so the engine and tests run
end-to-end before real data arrives. Drop real exports into the same folder
(matching the *LPF_Snapshot*, *POS_Data*, *Lead_Times*, Vendor_Terms_Input_Form
name patterns) and they take over automatically.

As-of frame: May 2026 (month 5), billing day 15 -> w_mtd = 15/21.
"""

from __future__ import annotations

import os

import pandas as pd

MONTH_NUM = 5
BILLING_DAY = 15
COMPLETED = MONTH_NUM - 1  # Jan..Apr -> buckets 1_Mo_Ago..4_Mo_Ago
MONTH_COLS = [f"{i}_Mo_Ago" for i in range(1, 13)]


def _lpf_row(mfr, sku, qoh, commit, po_qty, monthly, mtd_target):
    """Build one LPF row; YTD is back-solved so engine MTD == mtd_target."""
    m = {c: 0.0 for c in MONTH_COLS}
    for i, v in enumerate(monthly, start=1):
        m[f"{i}_Mo_Ago"] = float(v)
    completed_sum = sum(m[f"{i}_Mo_Ago"] for i in range(1, COMPLETED + 1))
    ytd = completed_sum + mtd_target
    return {
        "MfrCode": mfr, "CatalogNo": sku,
        "QOH Primary Whse": qoh, "ComitQty": commit, "POQty": po_qty,
        "YTD QTY Sold": ytd,
        "Month_To_Date": 99999,  # deliberately bogus -> engine must ignore it
        **m,
    }


def build_lpf() -> pd.DataFrame:
    rows = []
    # HEYCO S6405 -- 37 txns, ~10,700/mo mover. mtd_target so MTD_proj ~= 10,700.
    rows.append(_lpf_row("HEYCO", "S6405", qoh=0, commit=0, po_qty=0,
                         monthly=[10700] * 12, mtd_target=10700 * BILLING_DAY / 21))
    # WIRPV red/black -- ~8,000 net, ~6,000/mo, month of cover -> buy ~0, equal.
    for color in ("RED", "BLK"):
        rows.append(_lpf_row("WIRPV", f"2KVPV10STR{color}500", qoh=8000, commit=0,
                             po_qty=0, monthly=[6000] * 12,
                             mtd_target=6000 * BILLING_DAY / 21))
    # IRIDG UFO-CL-01-A1 -- old spike at 3_Mo_Ago, now ~54/mo declining -> ~0.
    rows.append(_lpf_row("IRIDG", "UFO-CL-01-A1", qoh=90, commit=0, po_qty=0,
                         monthly=[54, 54, 5108] + [54] * 9,
                         mtd_target=54 * BILLING_DAY / 21))
    # SWIRE 6103UL -- 1 txn one-off spike, intermittent history -> minimal.
    rows.append(_lpf_row("SWIRE", "6103UL", qoh=0, commit=0, po_qty=0,
                         monthly=[0, 0, 0] + [0] * 9, mtd_target=60))
    # IRIDG GM-BRC2-01-M1 -- 2 txns -> minimal.
    rows.append(_lpf_row("IRIDG", "GM-BRC2-01-M1", qoh=0, commit=0, po_qty=0,
                         monthly=[0, 0, 0] + [0] * 9, mtd_target=45))
    # EZSLR JB-1.2 (dying, FOLD) + JB-1.XL (successor).
    rows.append(_lpf_row("EZSLR", "JB-1.2", qoh=0, commit=0, po_qty=0,
                         monthly=[200] * 12, mtd_target=200 * BILLING_DAY / 21))
    rows.append(_lpf_row("EZSLR", "JB-1.XL", qoh=0, commit=0, po_qty=0,
                         monthly=[0] * 12, mtd_target=0))  # empty own history
    # IRIDG XR-10-168M-US -- physical net -9, 800 open PO -> stockout alarm.
    rows.append(_lpf_row("IRIDG", "XR-10-168M-US", qoh=0, commit=9, po_qty=800,
                         monthly=[100] * 12, mtd_target=100 * BILLING_DAY / 21))
    # A normal steady mover to populate the buy list.
    rows.append(_lpf_row("HEYCO", "S6406", qoh=50, commit=0, po_qty=0,
                         monthly=[400] * 12, mtd_target=400 * BILLING_DAY / 21))
    # A WIRE SKU to exercise weight-based build/rip.
    rows.append(_lpf_row("WIRE", "THHN6BLK", qoh=0, commit=0, po_qty=0,
                         monthly=[3000] * 12, mtd_target=3000 * BILLING_DAY / 21))
    # WATCH vendor SKU (must be excluded).
    rows.append(_lpf_row("QCELL", "Q-PEAK-400", qoh=0, commit=0, po_qty=0,
                         monthly=[5000] * 12, mtd_target=5000))
    # DO NOT BUY vendor SKU (must be blocked).
    rows.append(_lpf_row("DEADV", "OLD-1", qoh=0, commit=0, po_qty=0,
                         monthly=[300] * 12, mtd_target=300))
    return pd.DataFrame(rows)


def build_pos() -> pd.DataFrame:
    """One invoice line per transaction in May 2026; counts drive reliability."""
    txn_counts = {
        ("HEYCO", "S6405"): 37,
        ("WIRPV", "2KVPV10STRRED500"): 5,
        ("WIRPV", "2KVPV10STRBLK500"): 5,
        ("IRIDG", "UFO-CL-01-A1"): 3,
        ("SWIRE", "6103UL"): 1,
        ("IRIDG", "GM-BRC2-01-M1"): 2,
        ("EZSLR", "JB-1.2"): 8,
        ("IRIDG", "XR-10-168M-US"): 6,
        ("HEYCO", "S6406"): 12,
        ("WIRE", "THHN6BLK"): 9,
    }
    rows = []
    inv = 1000
    for (mfr, sku), n in txn_counts.items():
        for k in range(n):
            day = min(BILLING_DAY, 1 + k)
            bd = f"{day}C" if k == 0 else str(day)  # exercise '21C' parsing
            rows.append({
                "Billing Day": bd, "Status": "Posted", "Written By": "AS",
                "InvoiceNumber": inv, "Invoice Date": pd.Timestamp("2026-05-01")
                + pd.Timedelta(days=day - 1),
                "Mfr": mfr, "CatalogNo": sku, "QTY Ship": 10,
                "Price Group Code": "4007", "Price Group Code Description": "BOS",
            })
            inv += 1
    # A return (negative QTY Ship) to exercise netting.
    rows.append({
        "Billing Day": "10", "Status": "Posted", "Written By": "AS",
        "InvoiceNumber": inv, "Invoice Date": pd.Timestamp("2026-05-10"),
        "Mfr": "HEYCO", "CatalogNo": "S6405", "QTY Ship": -5,
        "Price Group Code": "4007", "Price Group Code Description": "BOS",
    })
    return pd.DataFrame(rows)


def build_lead() -> pd.DataFrame:
    rows = []
    # IRIDG realized ~25 (form est 18) -> divergence flag; 6 received lines.
    for i in range(6):
        po_date = pd.Timestamp("2026-03-01") + pd.Timedelta(days=i * 3)
        rows.append({
            "Purchase Type": "NON", "PO#": f"90{5000 + i}", "PO Date": po_date,
            "Mfr": "IRIDG", "Catalog #": "UFO-CL-01-A1",
            "Qty Ordered": 100, "Qty Received": 100,
            "RcvdDate": po_date + pd.Timedelta(days=25),
        })
    # Genuine open PO (last 90 days) for XR-10-168M-US, qty 800, line-level key.
    rows.append({
        "Purchase Type": "NON", "PO#": "905164", "PO Date": pd.Timestamp("2026-04-20"),
        "Mfr": "IRIDG", "Catalog #": "XR-10-168M-US",
        "Qty Ordered": 800, "Qty Received": 0, "RcvdDate": pd.NaT,
    })
    # Stale unreceived line (>90 days) -- must be ignored as abandoned.
    rows.append({
        "Purchase Type": "NON", "PO#": "880001", "PO Date": pd.Timestamp("2024-06-01"),
        "Mfr": "IRIDG", "Catalog #": "GM-BRC2-01-M1",
        "Qty Ordered": 500, "Qty Received": 0, "RcvdDate": pd.NaT,
    })
    # Internal transfer (ST) -- must be excluded from lead-time + open POs.
    rows.append({
        "Purchase Type": "ST", "PO#": "ST-1", "PO Date": pd.Timestamp("2026-05-01"),
        "Mfr": "HEYCO", "Catalog #": "S6405",
        "Qty Ordered": 1000, "Qty Received": 0, "RcvdDate": pd.NaT,
    })
    return pd.DataFrame(rows)


def build_vendor_terms_workbook(path: str) -> None:
    terms = pd.DataFrame([
        # Mfr, Manage, LeadEst, Variability, Target, Freight$, Pack, Terms, Notes, Trend, RunRate
        ("HEYCO", "MANAGE", 14, "low", "30", 25000, "", "Net30", "", "flat", ""),
        ("WIRPV", "MANAGE", 14, "med", "30", 30000, "500 ft spool", "Net30", "", "flat", ""),
        ("IRIDG", "MANAGE", 18, "high", "45-60", 50000, "", "Net30", "", "up", ""),
        ("SWIRE", "MANAGE", 14, "low", "45", 20000, "", "Net30", "", "flat", ""),
        ("EZSLR", "MANAGE", 14, "low", "45", 15000, "boxes of 10", "Net30", "", "flat", ""),
        ("WIRE", "MANAGE", 10, "low", "30", None, "", "Net30", "", "flat", ""),
        ("NSI", "MANAGE", 20, "med", "45", 10000, "", "Net30", "", "flat", ""),
        ("QCELL", "WATCH", 60, "high", "60", 100000, "", "Net30", "panels bought manually", "up", ""),
        ("DEADV", "MANAGE", 14, "low", "45", 5000, "", "Net30", "DO NOT BUY - discontinued line", "down", ""),
    ], columns=[
        "Mfr Code", "Manage Level", "LeadTimeEst", "Lead Time Variability",
        "Target Days OH", "Free Freight Threshold ($)", "Pack / Spool Size",
        "Payment Terms", "Additional Notes", "Trend", "Expected Run Rate",
    ])

    iridg_units = pd.DataFrame([
        ("UFO-CL-01-A1", 10), ("GM-BRC2-01-M1", 25), ("XR-10-168M-US", 10),
    ], columns=["Item #", "Lot Qty"])

    snrac_units = pd.DataFrame([
        ("SR-EXAMPLE", 20, "EA", 400),
    ], columns=["SKU", "Standard Package Qty", "UOM", "Pallet Qty"])

    pegso_units = pd.DataFrame([
        ("PF-SF70", "EA", 50, 1000),
    ], columns=["Part Number", "Unit Type", "Qty Per Box", "Qty Per Pallet"])

    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        terms.to_excel(xw, sheet_name="Vendor Terms", index=False)
        snrac_units.to_excel(xw, sheet_name="SNRAC Units", index=False)
        iridg_units.to_excel(xw, sheet_name="IRIDG Units", index=False)
        pegso_units.to_excel(xw, sheet_name="PEGSO Units", index=False)


def generate(out_dir: str) -> dict[str, str]:
    os.makedirs(out_dir, exist_ok=True)
    paths = {
        "lpf": os.path.join(out_dir, "GT_LPF_Snapshot_2026-05-26.xlsx"),
        "pos": os.path.join(out_dir, "GT_POS_Data_2026-05-26.xlsx"),
        "lead": os.path.join(out_dir, "GT_Lead_Times_2026-05-26.xlsx"),
        "vendor": os.path.join(out_dir, "Vendor_Terms_Input_Form.xlsx"),
    }
    build_lpf().to_excel(paths["lpf"], index=False)
    build_pos().to_excel(paths["pos"], index=False)
    build_lead().to_excel(paths["lead"], index=False)
    build_vendor_terms_workbook(paths["vendor"])
    return paths


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    out = os.path.join(here, "sample_data")
    p = generate(out)
    print("Wrote synthetic fixtures to", out)
    for k, v in p.items():
        print(f"  {k}: {os.path.basename(v)}")
