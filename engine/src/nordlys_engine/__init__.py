"""Nordlys engine.

Phase 0 skeleton: no analysis, playback, timeline, or DMX behaviour yet.
"""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("nordlys-engine")
except PackageNotFoundError:
    __version__ = "0.0.0"

__all__ = ["__version__"]
