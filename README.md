# Greentech Purchasing Engine

A disciplined purchasing engine + live dashboard for Greentech Renewables solar
equipment distribution. It automates the small/steady POs, flags the ambiguous
situations for human judgment, and produces two views: a **Stockout Alarm**
(what's at risk now, for stock-transfer triage) and a **Daily Buy List**
(an accumulating, PO-aware purchase queue).

Built from `PURCHASING_ENGINE_HANDOFF.md` (the validated specification) and
validated against `VENDOR_REFERENCE.md`. **Do not re-derive the rules** — they
were hand-checked against real data and Andrew's domain judgment. This README +
the handoff + the `tests/` harness are the mitigation against single-point-of-
failure risk (§13.4): anyone (or a fresh Claude Code session) can rebuild or
repair the tool from them.

> The engine reads data it is **fed**, in the ERP's native format. No dataset
> values (vendor lists, lead times, targets, SKUs, consolidations) are baked
> into code — they all come from the live files or editable config.

## Architecture (3 hard-separated layers, §13.1)

```
engine/   Pure validated logic (§4–8). Inputs = dataframes, output = computed
          tables. No file paths, no credentials, no UI. The portable IP.
data/     The ONLY layer that knows where files live and how to read the ERP
          exports. Editable config (consolidations, freight), audit log,
          staleness check, env/paths. Swappable: file-drop today, sanctioned
          ERP pull tomorrow, without touching the engine.
app/      The Streamlit dashboard. Presentation + access control only. Reads
          engine output; gates fields by role (§13.2). No business logic.
```

Dependency direction: `engine` (depends on nothing) ← `data` ← `app`.

## Quick start

```bash
pip install -r requirements.txt

# 1. Generate synthetic fixtures (so it runs before real data arrives)
python fixtures/generate_fixtures.py

# 2. Run the regression harness (the §12 sanity SKUs)
python -m pytest tests/ -q

# 3. Launch the dashboard
streamlit run app/streamlit_app.py
```

In the dashboard sidebar: pick a **Role** (field visibility), then point at the
**export folder** or **upload** the four files.

## Feeding real data

Drop the four exports into a folder (set `GT_DATA_DIR`, or use the sidebar /
upload). Files are matched by name pattern, newest wins:

| Input | Pattern | Role |
|---|---|---|
| LPF Snapshot | `*LPF_Snapshot*.xlsx` | demand magnitude (gospel) |
| POS Data | `*POS_Data*.xlsx` | reliability filter + billing day |
| Lead Times / Open PO | `*Lead_Times*.xlsx` | realized lead times + open POs |
| Vendor Terms Form | `Vendor_Terms_Input_Form*.xlsx` | hand-maintained terms + unit sheets |

The engine recomputes everything live from a fresh snapshot — there is no stored
running tally (a stateless snapshot is more robust than a tally that drifts).

## Editable config (data, not code)

- `data/config/consolidations.json` — FOLD / ZERO / DRAIN rules (§8). Andrew
  adds/edits here; the engine reads them at runtime.
- `data/config/freight.json` — which vendors gate freight on weight (lb) vs
  dollars, and per-foot wire weights for the build-vs-rip check (§7.2).

## Roles / field visibility (§13.2)

Default is least-privileged. Restricted fields (cost/margin) are gated to admin
automatically if ever added — the hook exists now.

- **viewer** — stockout alarm, days-on-hand, run rate, buy quantities.
- **buyer** — the above + vendor terms, lead times, freight thresholds.
- **admin** — everything, including any future cost/margin columns.

## Operational safeguards (§13.4)

- **Staleness banner** — warns loudly if the export's newest activity is behind
  the calendar (the observed stale-0700-snapshot problem). A shared tool must
  not silently present old data.
- **Audit log** — each run appends timestamp, files, and row counts to
  `data/logs/runs.jsonl` so a stale run is detectable after the fact.

## Deployment posture (§13.3)

- **Phase 1 (now):** run locally for Andrew. Prove stability against real data.
- **Phase 2 (sharing):** host one controlled internal instance behind a browser
  URL with basic auth + the role tiers above — not N laptops holding sensitive
  exports. Do not wire a live ERP connection without IT sign-off; the data layer
  supports it but it must be an explicitly sanctioned, credentialed connection.

This is built as a CED/Greentech company tool, not personal IP (§13.5).

## Where the rules live

| Spec | Module |
|---|---|
| §4.1 MTD formula | `engine/demand.py: compute_mtd` |
| §4.2 physical vs position net | `engine/demand.py` |
| §4.3 run-rate blend + decline guard | `engine/demand.py: blended_now, recency_base` |
| §4.4 POS reliability | `engine/demand.py: reliable_monthly` |
| §5 quantity, pack rounding, suppression | `engine/quantity.py` |
| §6 lead times + open POs | `engine/leadtime.py` |
| §7 outputs + build-vs-rip + callouts | `engine/outputs.py` |
| §8 consolidation logic | `engine/consolidation.py` (rules in `data/config/`) |
| orchestration | `engine/core.py` |
