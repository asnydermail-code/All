"""Algorithmic + structural constants for the purchasing engine (§4-7).

IMPORTANT: nothing here is derived from any specific export/dataset. These are
the validated *rules* from the handoff (tuning weights, band cutoffs, the LPF
column contract, physical wire weights). All vendor/SKU-specific values
(manage levels, lead times, targets, pack notes, consolidations) are read at
runtime from the fed files or editable config -- never hardcoded.
"""

# --- LPF column contract (structural, §2.1) --------------------------------
MONTH_COLS = [f"{i}_Mo_Ago" for i in range(1, 13)]

# --- Calendar / pace -------------------------------------------------------
BILLING_DAYS_PER_MONTH = 21

# --- Run-rate blend (§4.3) -------------------------------------------------
RECENCY_WEIGHTS = (0.50, 0.30, 0.15, 0.05)
DECLINE_GUARD_RATIO = 0.60

# --- POS reliability (§4.4) ------------------------------------------------
TRUST_SATURATION_TXNS = 10

# --- Quantity logic (§5) ---------------------------------------------------
SAFETY_FACTOR = 0.15
SUPPRESS_RAW_NEED_BELOW = 25
DEFAULT_PACK_ROUND = 10
DEFAULT_TARGET_DAYS = 45

# --- Lead times (§6) -------------------------------------------------------
LEAD_RECENT_WINDOW_DAYS = 274          # ~9 months
LEAD_RECENT_MIN_LINES = 10
LEAD_ALL_MIN_LINES = 5
LEAD_RECENT_BLEND = (0.70, 0.30)
LEAD_ALL_BLEND = (0.50, 0.50)
LEAD_FALLBACK_DAYS = 14
LEAD_DIVERGENCE_FLAG_DAYS = 5

VENDOR_PURCHASE_TYPES = {"NON", "EDI"}
INTERNAL_TRANSFER_TYPES = {"ST", "GRDS"}
OPEN_PO_MAX_AGE_DAYS = 90

# --- Stockout alarm bands (§7.1), days-to-stockout cutoffs -----------------
BAND_ORANGE_DAYS = 7
BAND_YELLOW_DAYS = 14

# --- Pack rounding: physical wire spool lengths (§5.1, spec constants) ------
WIRE_SPOOL_FT = 500
WIRE_BARESD6SOL_REEL_FT = 315
SPOOL_VENDOR = "WIRE"  # vendor whose blank-pack default is a spool, not 10

# Manage levels (§3).
MANAGE = "MANAGE"
WATCH = "WATCH"
OFF = "OFF"
DO_NOT_BUY_FLAG = "DO NOT BUY"

# Price groups (§2.2), structural reference for the seasonal backdrop (§9).
PRICE_GROUPS = {
    "panel_cheap_nonfeoc": "4003",
    "panel_premium_feoc": "4006",
    "micro_enphase": "4002",
    "bos": ("4007", "4008"),
}
