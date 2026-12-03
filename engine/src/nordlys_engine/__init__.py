"""Nordlys engine.

Phase 2 plays one deck and publishes a ``timeline/0.1`` look-ahead from
analysis stored in SQLite. DMX and the Phase 1 detector are not here.
"""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("nordlys-engine")
except PackageNotFoundError:
    __version__ = "0.0.0"

__all__ = ["__version__"]
