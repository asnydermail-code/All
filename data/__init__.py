"""Data layer (§13.1): file discovery, ERP readers, editable config, audit,
staleness. The only layer that knows where data lives and how to read it.
Depends on the engine for the schema contract; never the reverse.
"""

from . import audit, config_loader, loaders, settings, staleness

__all__ = ["audit", "config_loader", "loaders", "settings", "staleness"]
