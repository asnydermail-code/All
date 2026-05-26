"""Live local dashboard over the purchasing engine (§11, §13).

Run:
    streamlit run app/streamlit_app.py

UI layer only (§13.1): reads engine output, applies role-based field
visibility (§13.2), warns loudly on stale data and logs each run (§13.4).
No business logic here.
"""

from __future__ import annotations

import os
import sys
import tempfile

import pandas as pd
import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import engine  # noqa: E402
from data import audit, config_loader, loaders, settings, staleness  # noqa: E402

from app import roles  # noqa: E402

st.set_page_config(page_title="Greentech Purchasing Engine", layout="wide")

BAND_COLORS = {"RED": "#ff4d4d", "ORANGE": "#ff9f40", "YELLOW": "#ffe066", "GREY": "#d9d9d9"}
BAND_RANK = {"RED": 0, "ORANGE": 1, "YELLOW": 2, "GREY": 3}

NUM_FMT = {
    "reliable_monthly": "{:.0f}", "mtd": "{:.0f}", "mtd_projected": "{:.0f}",
    "daily": "{:.1f}", "physical_net": "{:.0f}", "position_net": "{:.0f}",
    "reorder_point": "{:.0f}", "order_up_to": "{:.0f}", "raw_need": "{:.0f}",
    "buy_qty": "{:.0f}", "pack": "{:.0f}", "lead_time": "{:.1f}",
    "days_to_stockout": "{:.1f}", "open_po_qty": "{:.0f}", "target_days": "{:.0f}",
    "qoh": "{:.0f}", "commit": "{:.0f}", "po_qty": "{:.0f}", "ytd_sold": "{:.0f}",
    "blended_now": "{:.0f}", "recency_base": "{:.0f}", "one_mo_ago": "{:.0f}",
    "total_qty": "{:.0f}", "total_lb": "{:.0f}", "threshold": "{:.0f}",
}


@st.cache_data(show_spinner="Computing engine…")
def compute(data_dir: str, as_of_str: str | None):
    data = loaders.load_all(data_dir)
    as_of = pd.Timestamp(as_of_str) if as_of_str else None
    cons = config_loader.load_consolidations()
    freight = config_loader.load_freight_config()
    res = engine.run_engine(data, consolidations=cons, as_of=as_of)
    stale = staleness.staleness_report(data, as_of=as_of)
    record = audit.log_run(data, result_count=len(res), staleness=stale)
    return res, data["files"], freight, stale, record


def _save_uploads(files) -> str | None:
    if not files:
        return None
    tmp = tempfile.mkdtemp(prefix="gt_uploads_")
    for f in files:
        with open(os.path.join(tmp, f.name), "wb") as out:
            out.write(f.getbuffer())
    return tmp


def styled(df: pd.DataFrame, role: str, color: bool = True):
    df = roles.filter_columns(df, role)
    fmt = {k: v for k, v in NUM_FMT.items() if k in df.columns}
    sty = df.style
    if color and "band" in df.columns:
        def _row(r):
            c = BAND_COLORS.get(r.get("band"), "")
            return [f"background-color: {c}" if c else "" for _ in r]
        sty = sty.apply(_row, axis=1)
    return sty.format(fmt, na_rep="")


# --------------------------------------------------------------------------
# Sidebar -- access tier + data source
# --------------------------------------------------------------------------
st.sidebar.title("Access")
role = st.sidebar.selectbox(
    "Role (field visibility)", roles.ROLES,
    index=roles.ROLES.index(settings.default_role()) if settings.default_role() in roles.ROLES else 0,
    help="Viewer = operational picture. Buyer = + terms/lead times. "
         "Admin = everything (incl. any future cost/margin fields).",
)

st.sidebar.title("Data source")
mode = st.sidebar.radio("Load from", ["Folder", "Upload files"], index=0)
if mode == "Folder":
    data_dir = st.sidebar.text_input("Export folder", value=settings.data_dir())
else:
    ups = st.sidebar.file_uploader("Drop the 4 exports", type=["xlsx"],
                                   accept_multiple_files=True)
    data_dir = _save_uploads(ups)

as_of = st.sidebar.text_input("As-of date (optional, YYYY-MM-DD)", value="")
if st.sidebar.button("Reload"):
    st.cache_data.clear()

st.title("Greentech Purchasing Engine")

if not data_dir or not os.path.isdir(data_dir):
    st.info("Select an export folder or upload the four files to begin.")
    st.stop()

try:
    results, files, freight, stale, record = compute(data_dir, as_of or None)
except FileNotFoundError as e:
    st.error(str(e))
    st.stop()

# --- Staleness banner (§13.4): warn loudly ---
if stale["is_stale"]:
    for w in stale["warnings"]:
        st.error("⚠️ " + w)
else:
    st.success(
        f"Data current — newest invoice {stale['latest_invoice_date']} "
        f"(billing day {stale['billing_day']})."
    )

if results.empty:
    st.warning("No MANAGE-level SKUs found. Check the Vendor Terms sheet.")
    st.stop()

with st.expander("Run details (audit)", expanded=False):
    st.json(record)

# --------------------------------------------------------------------------
# Filters
# --------------------------------------------------------------------------
c1, c2, c3 = st.columns([2, 2, 1])
mfrs = sorted(results["mfr"].unique())
sel_mfrs = c1.multiselect("Manufacturer", mfrs, default=[])
search = c2.text_input("Search SKU", value="")
at_risk_top = c3.checkbox("At-risk floats to top", value=True)

view = results.copy()
if sel_mfrs:
    view = view[view["mfr"].isin(sel_mfrs)]
if search:
    view = view[view["sku"].str.contains(search.strip().upper(), na=False)]

m1, m2, m3, m4, m5 = st.columns(5)
m1.metric("Managed SKUs", len(results))
m2.metric("On buy list", int((results["buy_qty"] > 0).sum()))
m3.metric("RED", int((results["band"] == "RED").sum()))
m4.metric("ORANGE", int((results["band"] == "ORANGE").sum()))
m5.metric("YELLOW", int((results["band"] == "YELLOW").sum()))

tab_all, tab_alarm, tab_buy, tab_vendor, tab_callout = st.tabs(
    ["All managed SKUs", "Stockout Alarm", "Daily Buy List", "Build vs Rip", "Callouts"]
)

with tab_all:
    st.caption("Every number carries its inputs (MTD, txn count, run rate, "
               "lead time, nets) so a wrong output is diagnosable. Click any "
               "column to sort.")
    df = view.copy()
    if at_risk_top:
        df["_b"] = df["band"].map(BAND_RANK).fillna(9)
        df = df.sort_values(["_b", "days_to_stockout", "mfr", "sku"]).drop(columns="_b")
    order = [
        "mfr", "sku", "band", "days_to_stockout", "buy_qty", "pack",
        "physical_net", "position_net", "open_po_qty", "reliable_monthly",
        "daily", "mtd", "mtd_projected", "txn_count", "lead_time",
        "target_days", "reorder_point", "order_up_to", "raw_need",
        "consolidation_type", "blocked", "notes",
    ]
    df = df[[c for c in order if c in df.columns]]
    st.dataframe(styled(df, role), use_container_width=True, height=560)

with tab_alarm:
    st.caption("PHYSICAL-net basis (ignores open POs) — true exposure for "
               "stock-transfer triage. Only SKUs with run rate > 0.")
    alarm = engine.outputs.stockout_alarm(view)
    st.dataframe(styled(alarm, role), use_container_width=True, height=520)

with tab_buy:
    st.caption("POSITION-net basis (includes open POs) — pack-rounded, "
               "PO-aware quantities. Sorted by mfr then SKU.")
    buy = engine.outputs.buy_list(view)
    buy_v = roles.filter_columns(buy, role)
    st.dataframe(styled(buy, role, color=False), use_container_width=True, height=520)
    st.download_button("Download buy list (CSV)",
                       buy_v.to_csv(index=False).encode(),
                       file_name="daily_buy_list.csv", disabled=buy_v.empty)

with tab_vendor:
    st.caption("Per vendor: accumulated order vs MOQ / free-freight threshold. "
               "WIRE/COND auto weight-check; dollar vendors are eyeball "
               "(engine has no cost data).")
    bvr = engine.outputs.vendor_build_vs_rip(
        view,
        weight_freight_vendors=freight["weight_freight_vendors"],
        wire_weights=freight["wire_weights_lb_per_ft"],
    )
    st.dataframe(styled(bvr, role, color=False), use_container_width=True)

with tab_callout:
    st.caption("Consolidations and variant drains the engine will NOT "
               "auto-buy, with reasons (§8).")
    st.dataframe(styled(engine.outputs.callouts(view), role, color=False),
                 use_container_width=True)
