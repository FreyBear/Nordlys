"""Nordlys engine.

Phase 1 analyses audio offline (``nordlys-analyze``). Phase 2 plays one deck
and publishes a ``timeline/0.1`` look-ahead from that SQLite analysis.
Phase 3 renders that look-ahead to DMX through a safety gate.
"""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("nordlys-engine")
except PackageNotFoundError:
    __version__ = "0.1.0"

__all__ = ["__version__"]
