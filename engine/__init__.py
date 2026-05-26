"""Purchasing engine core (§13.1) -- pure, UI- and file-system-independent.

Inputs are normalized dataframes; outputs are computed tables. This is the
validated IP (§4-8) and must stay portable: no file paths, no credentials,
no UI, no dataset values baked in.
"""

from . import config, consolidation, core, demand, leadtime, outputs, quantity

run_engine = core.run_engine

__all__ = [
    "config", "consolidation", "core", "demand",
    "leadtime", "outputs", "quantity", "run_engine",
]
