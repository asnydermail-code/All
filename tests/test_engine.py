"""Regression harness for the §12 sanity-check SKUs.

Re-runs the engine on the synthetic fixtures and asserts the validated
behaviors so regressions surface immediately (handoff §11/§12).
"""

import os

import pandas as pd
import pytest

from fixtures import generate_fixtures
from data import config_loader, loaders, staleness  # noqa: F401
from engine import demand, outputs, run_engine

AS_OF = pd.Timestamp("2026-05-26")


@pytest.fixture(scope="module")
def results(tmp_path_factory):
    data_dir = tmp_path_factory.mktemp("sample_data")
    generate_fixtures.generate(str(data_dir))
    data = loaders.load_all(str(data_dir))
    cons = config_loader.load_consolidations()
    return run_engine(data, consolidations=cons, as_of=AS_OF)


def _row(results, mfr, sku):
    r = results[(results["mfr"] == mfr) & (results["sku"] == sku)]
    assert len(r) == 1, f"expected exactly one row for {mfr} {sku}"
    return r.iloc[0]


# --- §12 sanity SKUs -------------------------------------------------------
def test_heyco_real_mover_buys_to_target_not_inflated(results):
    r = _row(results, "HEYCO", "S6405")
    assert 9000 <= r["reliable_monthly"] <= 12000
    # Buys roughly target-days worth; NOT inflated by any growth multiplier.
    assert 8000 <= r["buy_qty"] <= 14000


def test_wirpv_red_black_buy_zero_and_match(results):
    red = _row(results, "WIRPV", "2KVPV10STRRED500")
    blk = _row(results, "WIRPV", "2KVPV10STRBLK500")
    assert red["buy_qty"] == 0
    assert blk["buy_qty"] == 0
    # Near-identical SKUs must produce near-identical results.
    assert red["reliable_monthly"] == pytest.approx(blk["reliable_monthly"])
    assert red["buy_qty"] == blk["buy_qty"]


def test_iridg_old_spike_declining_buys_zero(results):
    r = _row(results, "IRIDG", "UFO-CL-01-A1")
    # Decline guard must cap the rate near the recent ~54/mo, not the old spike.
    assert r["reliable_monthly"] <= 100
    assert r["buy_qty"] == 0


def test_low_transaction_skus_minimal(results):
    swire = _row(results, "SWIRE", "6103UL")
    iridg = _row(results, "IRIDG", "GM-BRC2-01-M1")
    # De-weighted below the raw MTD projection; modest, not hundreds.
    assert swire["reliable_monthly"] < swire["mtd_projected"]
    assert iridg["reliable_monthly"] < iridg["mtd_projected"]
    assert swire["buy_qty"] < 100
    assert iridg["buy_qty"] < 100


def test_ezslr_fold_zero_buy_with_note(results):
    r = _row(results, "EZSLR", "JB-1.2")
    assert r["buy_qty"] == 0
    assert r["consolidation_type"] == "FOLD"
    assert "JB-1.XL" in r["notes"]


def test_fold_successor_inherits_rate(results):
    r = _row(results, "EZSLR", "JB-1.XL")
    assert r["reliable_monthly"] == pytest.approx(200, abs=1)
    assert r["buy_qty"] > 0


def test_xr_appears_on_stockout_alarm_via_physical_net(results):
    r = _row(results, "IRIDG", "XR-10-168M-US")
    assert r["physical_net"] == -9
    assert r["band"] == "RED"
    assert r["open_po_qty"] == 800
    # Position net (with the open PO) is covered -> not bought.
    assert r["buy_qty"] == 0
    alarm = outputs.stockout_alarm(results)
    assert ("XR-10-168M-US" in set(alarm["sku"]))
    hit = alarm[alarm["sku"] == "XR-10-168M-US"].iloc[0]
    assert hit["exposure_kind"] == "exposed_has_open_po"


# --- scope / blocks --------------------------------------------------------
def test_watch_vendor_excluded(results):
    assert results[results["mfr"] == "QCELL"].empty


def test_do_not_buy_blocked(results):
    r = _row(results, "DEADV", "OLD-1")
    assert r["blocked"]
    assert r["buy_qty"] == 0


def test_drain_is_callout_only(results):
    # XR-10-168M (no -US) is a DRAIN; if present it must never auto-buy.
    drain = results[(results["consolidation_type"] == "DRAIN")]
    assert (drain["buy_qty"] == 0).all()


# --- pure-function unit checks --------------------------------------------
def test_mtd_formula():
    months = {f"{i}_Mo_Ago": 100.0 for i in range(1, 13)}
    # May (month 5): completed = Jan..Apr = 4 buckets * 100 = 400.
    assert demand.compute_mtd(ytd_sold=450, month_cols=months, month_num=5) == 50
    assert demand.compute_mtd(ytd_sold=300, month_cols=months, month_num=5) == 0  # clip


def test_decline_guard_caps_base():
    # Old spike in the older window must not inflate the base.
    base = demand.recency_base([54, 54, 54, 5108])
    assert base <= 60


def test_physical_vs_position_net():
    assert demand.physical_net(qoh=10, commit=15) == -5
    assert demand.position_net(qoh=10, commit=15, po_qty=20) == 15


def test_suppression_before_pack():
    from engine import quantity
    # Raw need below 25 -> 0 even with a large pack (don't let pack inflate it).
    assert quantity.final_quantity(raw_need=6, pack=200) == 0
    assert quantity.final_quantity(raw_need=30, pack=200) == 200


def test_pack_note_parser_handles_reference_variety():
    from engine.quantity import _parse_pack_note
    assert _parse_pack_note("Boxes of 100") == 100
    assert _parse_pack_note("boxes of 10") == 10
    assert _parse_pack_note("Bags of 10") == 10
    assert _parse_pack_note("Bundles of 100'") == 100
    assert _parse_pack_note("500' spools") == 500
    assert _parse_pack_note("Boxes of 24") == 24
    assert _parse_pack_note("Boxes of 80") == 80
    assert _parse_pack_note("") is None
    assert _parse_pack_note("nan") is None
    # Free-text with no clear quantity falls through to other pack rules.
    assert _parse_pack_note("See PEGSO Units sheet") is None


def test_billing_day_parse():
    assert loaders._parse_billing_day("21C") == 21
    assert loaders._parse_billing_day("15") == 15
    assert loaders._parse_billing_day(7) == 7


# --- §13 architecture: roles, staleness, config-driven consolidations ------
def test_role_field_visibility(results):
    from app import roles
    viewer = roles.filter_columns(results, "viewer")
    buyer = roles.filter_columns(results, "buyer")
    admin = roles.filter_columns(results, "admin")
    # Least-privileged viewer must not see vendor terms / lead time.
    assert "lead_time" not in viewer.columns
    assert "target_days" not in viewer.columns
    # Buyer sees terms/lead times; admin sees everything.
    assert "lead_time" in buyer.columns
    assert set(admin.columns) == set(results.columns)
    # Operational fields always visible.
    for c in ("mfr", "sku", "band", "buy_qty"):
        assert c in viewer.columns


def test_restricted_fields_gated_even_if_added():
    from app import roles
    df = pd.DataFrame({"mfr": ["X"], "sku": ["Y"], "buy_qty": [10], "unit_cost": [5.0]})
    assert "unit_cost" not in roles.filter_columns(df, "viewer").columns
    assert "unit_cost" not in roles.filter_columns(df, "buyer").columns
    assert "unit_cost" in roles.filter_columns(df, "admin").columns


def test_staleness_flags_old_export(tmp_path):
    from data import staleness
    generate_fixtures.generate(str(tmp_path))
    data = loaders.load_all(str(tmp_path))
    # Fixtures top out at 2026-05; checking as of August must flag stale.
    rep = staleness.staleness_report(data, as_of=pd.Timestamp("2026-08-01"))
    assert rep["is_stale"]
    assert rep["days_behind"] > 2
    # Same-day check is fine.
    fresh = staleness.staleness_report(data, as_of=pd.Timestamp("2026-05-15"))
    assert not fresh["is_stale"]


def test_consolidations_loaded_from_config():
    rules = config_loader.load_consolidations()
    types = {r.type for r in rules}
    assert {"FOLD", "ZERO", "DRAIN"} <= types


def test_engine_pure_without_consolidations(tmp_path):
    # No consolidations passed -> engine applies none (pure, no disk default).
    generate_fixtures.generate(str(tmp_path))
    data = loaders.load_all(str(tmp_path))
    res = run_engine(data, consolidations=None, as_of=AS_OF)
    jb = res[(res["mfr"] == "EZSLR") & (res["sku"] == "JB-1.2")].iloc[0]
    # Without the FOLD rule, the dying SKU is no longer auto-zeroed.
    assert jb["consolidation_type"] == ""
